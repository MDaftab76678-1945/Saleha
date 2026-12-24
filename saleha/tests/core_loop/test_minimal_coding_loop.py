"""Ground-truth tests for MinimalCodingLoop, OMNI_TOOLS gating, and empty-file lint."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.agentic_loop import AgentLoop
from saleha.core.loop.minimal_coding_loop import MinimalCodingLoop
from saleha.core.skills.omni_tools import OMNI_TOOLS

REPO_ROOT = Path(__file__).resolve().parents[3]


def _reply(content: str) -> AgentResponse:
    return AgentResponse(content=content, success=True)


class _ScriptedModel:
    """Returns scripted tool calls in sequence."""

    def __init__(self, replies: List[Any]) -> None:
        self.replies = list(replies)
        self.prompts: List[str] = []

    def think(
        self,
        prompt: str,
        previous_error_reflexion: Any = None,
        complexity_score: float = 0.0,
        disable_reasoning: bool = False,
        **kwargs: Any,
    ) -> Any:
        self.prompts.append(prompt)
        if not self.replies:
            return _reply('```tool_call\n{"tool": "finish", "args": {"summary": "done"}}\n```')
        return self.replies.pop(0)


def _make_buggy_repo(tmp_path: Path) -> None:
    (tmp_path / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a - b\n",
        encoding="utf-8",
    )
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )


def test_minimal_loop_fixes_real_bug_and_verifies_exit_zero(tmp_path: Path) -> None:
    _make_buggy_repo(tmp_path)
    py = Path(sys.executable).as_posix()
    verify_cmd = f"{py} -m pytest test_calc.py -q"

    agent = _ScriptedModel([
        _reply('```tool_call\n{"tool": "read_file", "args": {"path": "calc.py"}}\n```'),
        _reply(
            '```tool_call\n'
            '{"tool": "patch_file", "args": {"path": "calc.py", '
            '"search": "return a - b", "replace": "return a + b"}}\n'
            '```'
        ),
        _reply('```tool_call\n{"tool": "finish", "args": {"summary": "Fixed addition bug"}}\n```'),
    ])

    loop = MinimalCodingLoop(agent, tmp_path, verify_command=verify_cmd, max_steps=6)
    res = loop.run("Fix add() in calc.py")

    assert res.finished is True
    assert res.verified is True
    assert res.verify_exit_code == 0
    assert res.files_changed == ["calc.py"]
    assert "return a + b" in (tmp_path / "calc.py").read_text(encoding="utf-8")


def test_minimal_loop_rejects_premature_finish_when_tests_fail(tmp_path: Path) -> None:
    _make_buggy_repo(tmp_path)
    py = Path(sys.executable).as_posix()
    verify_cmd = f"{py} -m pytest test_calc.py -q"

    agent = _ScriptedModel([
        _reply('```tool_call\n{"tool": "read_file", "args": {"path": "calc.py"}}\n```'),
        _reply('```tool_call\n{"tool": "finish", "args": {"summary": "looks fixed"}}\n```'),
    ])

    loop = MinimalCodingLoop(agent, tmp_path, verify_command=verify_cmd, max_steps=3)
    res = loop.run("Fix add()")

    assert res.verified is False
    assert res.finished is False
    assert res.verify_exit_code != 0
    assert any("REJECTED: verification failed" in s.observation for s in res.steps)


def test_minimal_loop_blocks_syntax_error_and_path_traversal(tmp_path: Path) -> None:
    _make_buggy_repo(tmp_path)
    original = (tmp_path / "calc.py").read_text(encoding="utf-8")

    agent = _ScriptedModel([
        _reply(
            '```tool_call\n'
            '{"tool": "patch_file", "args": {"path": "calc.py", '
            '"search": "return a - b", "replace": "return a + ("}}\n'
            '```'
        ),
        _reply('```tool_call\n{"tool": "read_file", "args": {"path": "../../secret.txt"}}\n```'),
    ])

    loop = MinimalCodingLoop(agent, tmp_path, max_steps=2)
    res = loop.run("Attempt bad patch and traversal")

    assert (tmp_path / "calc.py").read_text(encoding="utf-8") == original
    assert "SyntaxError" in res.steps[0].observation
    assert "escapes workspace root" in res.steps[1].observation
    assert res.files_changed == []


def test_minimal_loop_rejects_duplicate_reads_and_supports_native_tool_calls(tmp_path: Path) -> None:
    _make_buggy_repo(tmp_path)
    native_read = SimpleNamespace(
        content="",
        tool_calls=[{"name": "read_file", "arguments": {"path": "calc.py"}}],
    )
    agent = _ScriptedModel([
        native_read,
        native_read,
    ])

    loop = MinimalCodingLoop(agent, tmp_path, max_steps=2)
    res = loop.run("Read calc.py")

    assert res.steps[0].failed is False
    assert "def add" in res.steps[0].observation
    assert res.steps[1].failed is True
    assert "SKIPPED: duplicate call" in res.steps[1].observation


def test_minimal_loop_denies_dangerous_shell_command(tmp_path: Path) -> None:
    _make_buggy_repo(tmp_path)
    agent = _ScriptedModel([
        _reply('```tool_call\n{"tool": "run_command", "args": {"command": "rm -rf /"}}\n```'),
    ])

    loop = MinimalCodingLoop(agent, tmp_path, max_steps=1)
    res = loop.run("Run command")

    assert res.steps[0].failed is True
    assert "command denied" in res.steps[0].observation


def test_agent_loop_excludes_omni_tools_by_default(tmp_path: Path) -> None:
    agent_default = _ScriptedModel([
        _reply('```json\n{"finish": "done"}\n```'),
    ])
    loop_default = AgentLoop(agent_default, str(tmp_path), max_steps=1, min_actions_before_finish=0)
    loop_default.run("check tools")

    assert agent_default.prompts, "expected at least one prompt"
    default_prompt = agent_default.prompts[0]
    for noise_tool in ("planetary_orbit", "planetary_route", "generate_image", "silicon_synthesize"):
        assert noise_tool in OMNI_TOOLS
        assert noise_tool not in default_prompt

    agent_opt_in = _ScriptedModel([
        _reply('```json\n{"finish": "done"}\n```'),
    ])
    loop_opt_in = AgentLoop(
        agent_opt_in,
        str(tmp_path),
        max_steps=1,
        min_actions_before_finish=0,
        enable_omni_tools=True,
    )
    loop_opt_in.run("check omni tools")
    assert "planetary_orbit" in agent_opt_in.prompts[0]


def test_preflight_lint_rejects_empty_python_file(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "preflight_lint_mod", REPO_ROOT / ".agents" / "scripts" / "preflight_lint.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    empty_file = tmp_path / "empty_mod.py"
    empty_file.write_text("", encoding="utf-8")
    init_file = tmp_path / "__init__.py"
    init_file.write_text("", encoding="utf-8")

    from saleha.core.verification.quality_guard import QualityGuard

    guard = QualityGuard()
    assert mod._scan_and_report([str(empty_file)], guard) is True
    assert mod._scan_and_report([str(init_file)], guard) is False


def test_minimal_loop_preserves_crlf_and_gives_close_match_hint(tmp_path: Path) -> None:
    target = tmp_path / "win_mod.py"
    target.write_bytes(b"def greet(name: str) -> str:\r\n    return 'hi ' + name\r\n")

    agent = _ScriptedModel([
        _reply(
            '```tool_call\n'
            '{"tool": "patch_file", "args": {"path": "win_mod.py", '
            '"search": "return \'hello \' + name", "replace": "return \'yo \' + name"}}\n'
            '```'
        ),
        _reply(
            '```tool_call\n'
            '{"tool": "patch_file", "args": {"path": "win_mod.py", '
            '"search": "def greet(name: str) -> str:\\n    return \'hi \' + name", '
            '"replace": "def greet(name: str) -> str:\\n    return \'yo \' + name"}}\n'
            '```'
        ),
    ])

    loop = MinimalCodingLoop(agent, tmp_path, max_steps=2)
    res = loop.run("Update greeting")

    assert res.steps[0].failed is True
    assert "Closest lines in file" in res.steps[0].observation
    assert res.steps[1].failed is False
    raw = target.read_bytes()
    assert b"\r\n" in raw
    assert b"return 'yo ' + name" in raw


def test_openai_compat_local_is_available_probes_real_socket() -> None:
    import importlib

    mp = importlib.import_module("saleha.core.platform.model_provider")
    dead_local = mp.OpenAICompatibleProvider(base_url="http://127.0.0.1:1/v1", api_key="local")
    assert dead_local.is_available() is False


def test_cli_agent_lean_and_octopus_flags(tmp_path: Path) -> None:
    from click.testing import CliRunner
    from unittest.mock import patch

    from saleha.cli.commands import cli

    (tmp_path / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a - b\n", encoding="utf-8"
    )
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    verify_cmd = f"{Path(sys.executable).as_posix()} -m pytest test_calc.py -q"

    class _FakeProv:
        def generate(self, model: str, prompt: str, **kwargs: Any) -> Any:
            return SimpleNamespace(
                content=(
                    '```tool_call\n'
                    '{"tool": "patch_file", "args": {"path": "calc.py", '
                    '"search": "return a - b", "replace": "return a + b"}}\n'
                    '```'
                    if "calc.py" not in prompt or "OK: patched" not in prompt
                    else '```tool_call\n{"tool": "finish", "args": {"summary": "fixed"}}\n```'
                ),
                success=True,
                error_message="",
                tool_calls=[],
            )

    runner = CliRunner()
    with patch(
        "saleha.core.platform.runtime_bootstrap.build_resilient_provider",
        return_value=_FakeProv(),
    ):
        res = runner.invoke(
            cli,
            [
                "agent",
                "Fix add()",
                "--dir", str(tmp_path),
                "--write",
                "--octopus-arms", "2",
                "--verify-cmd", verify_cmd,
                "--json",
            ],
        )
    assert res.exit_code == 0, res.output
    import json
    payload = json.loads(res.output.strip().splitlines()[-1])
    assert payload["success"] is True
    assert payload["applied_files"] == ["calc.py"]


def test_minimal_loop_reports_model_error_instead_of_parse_error(tmp_path: Path) -> None:
    agent = _ScriptedModel([
        AgentResponse(
            content="",
            success=False,
            error_message="Ollama server unreachable",
        ),
    ])

    loop = MinimalCodingLoop(agent, tmp_path, max_steps=5)
    res = loop.run("Fix bug")

    assert res.verified is False
    assert res.stop_reason == "model_error"
    assert len(res.steps) == 1
    assert res.steps[0].tool == "model_error"
    assert "Ollama server unreachable" in res.steps[0].observation


def test_minimal_loop_indentation_forgiving_patch_preserves_indent(tmp_path: Path) -> None:
    target = tmp_path / "svc.py"
    target.write_text(
        "class Calc:\n"
        "    def add(self, a: int, b: int) -> int:\n"
        "        return a - b\n",
        encoding="utf-8",
    )
    (tmp_path / "test_svc.py").write_text(
        "from svc import Calc\n\ndef test_add() -> None:\n    assert Calc().add(2, 3) == 5\n",
        encoding="utf-8",
    )
    verify_cmd = f"{Path(sys.executable).as_posix()} -m pytest test_svc.py -q"

    # Intentionally strip leading indentation (0 spaces instead of 8 spaces).
    agent = _ScriptedModel([
        _reply(
            '{"tool": "patch_file", "args": {"path": "svc.py", '
            '"search": "return a - b", "replace": "return a + b"}}'
        ),
        _reply('{"tool": "finish", "args": {"summary": "fixed"}}'),
    ])

    loop = MinimalCodingLoop(agent, tmp_path, verify_command=verify_cmd, max_steps=4)
    res = loop.run("Fix Calc.add")

    assert res.verified is True
    assert res.verify_exit_code == 0
    assert "        return a + b\n" in target.read_text(encoding="utf-8")


def test_minimal_loop_auto_localizes_failing_source_and_passes_json_schema(
    tmp_path: Path,
) -> None:
    _make_buggy_repo(tmp_path)
    verify_cmd = f"{Path(sys.executable).as_posix()} -m pytest test_calc.py -q"
    captured_kwargs: List[dict[str, Any]] = []

    class _CapturingModel:
        def __init__(self) -> None:
            self.prompts: List[str] = []

        def think(self, prompt: str, **kwargs: Any) -> AgentResponse:
            self.prompts.append(prompt)
            captured_kwargs.append(dict(kwargs))
            return _reply('{"tool": "finish", "args": {"summary": "stop"}}')

    model = _CapturingModel()
    loop = MinimalCodingLoop(model, tmp_path, verify_command=verify_cmd, max_steps=1)
    loop.run("Fix add()")

    assert model.prompts
    step1_prompt = model.prompts[0]
    assert "Initial failing verification" in step1_prompt
    assert "Localized code:" in step1_prompt
    assert "return a - b" in step1_prompt
    assert "response_format" in captured_kwargs[0]
    assert captured_kwargs[0]["response_format"]["required"] == ["tool", "args"]


def test_minimal_loop_auto_localizes_two_hop_import(tmp_path: Path) -> None:
    pkg = tmp_path / "billing"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "discount.py").write_text(
        "def apply_discount(total: float, pct: float) -> float:\n"
        "    return total - pct\n",
        encoding="utf-8",
    )
    (pkg / "cart.py").write_text(
        "from billing.discount import apply_discount\n"
        "def cart_total(prices, pct=0):\n"
        "    return apply_discount(sum(prices), pct)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_cart.py").write_text(
        "from billing.cart import cart_total\n"
        "def test_disc() -> None:\n"
        "    assert cart_total([150.0, 50.0], 10) == 180.0\n",
        encoding="utf-8",
    )
    verify_cmd = f"{Path(sys.executable).as_posix()} -m pytest test_cart.py -q"
    captured: List[str] = []

    class _Cap:
        def think(self, prompt: str, **kwargs: Any) -> AgentResponse:
            captured.append(prompt)
            return _reply('{"tool": "finish", "args": {"summary": "stop"}}')

    MinimalCodingLoop(_Cap(), tmp_path, verify_command=verify_cmd, max_steps=1).run("Fix discount")
    assert captured
    assert "billing/discount.py" in captured[0]
    assert "return total - pct" in captured[0]
