"""AgentLoop shell tool: gating, approval, policy denial, cwd confinement."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any, List, Optional

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop.agentic_loop import AgentLoop

approval_gate = importlib.import_module("saleha.core.harness.approval_gate")


class ScriptedAgent:
    def __init__(self, responses: List[str]) -> None:
        self.responses = list(responses)
        self.prompts: List[str] = []

    def think(self, prompt: str, previous_error_reflexion: Optional[str] = None,
              complexity_score: float = 0.0, disable_reasoning: bool = False,
              **kwargs: Any) -> AgentResponse:
        self.prompts.append(prompt)
        if not self.responses:
            raise RuntimeError("scripted agent ran out of replies")
        return AgentResponse(success=True, content=self.responses.pop(0))


def _tool_call(tool_name: str, **args: Any) -> str:
    return f'```tool_call\n{{"tool": "{tool_name}", "args": {json.dumps(args)}}}\n```'


def _finish(summary: str = "done") -> str:
    return f'```json\n{{"finish": "{summary}"}}\n```'


def _workspace(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    return root


def _loop(root: Path, *, allow_write: bool = False,
          enable_shell: bool = True, **kwargs: Any) -> AgentLoop:
    return AgentLoop(
        agent=ScriptedAgent([]), root_dir=str(root), allow_write=allow_write,
        enable_shell=enable_shell, enable_cognitive_substrate=False,
        enable_test_time_compute=False, min_actions_before_finish=0,
        **kwargs)


def test_shell_tool_disabled_by_default(tmp_path: Path) -> None:
    root = _workspace(tmp_path)
    loop = _loop(root, enable_shell=False)
    out = loop._tool_run_command(command="echo hello")
    assert "BLOCKED: shell tool disabled" in out


def test_shell_tool_safe_command_and_denials(
        tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    monkeypatch.delenv("SALEHA_LOCAL_ONLY", raising=False)
    root = _workspace(tmp_path)
    loop = _loop(root, allow_write=False)

    ok = loop._tool_run_command(command="echo shell-ok")
    assert ok.startswith("exit_code: 0\n")
    assert "shell-ok" in ok

    dangerous = loop._tool_run_command(command="rm -rf /")
    assert dangerous.startswith("BLOCKED: command rejected by policy")

    mutating = loop._tool_run_command(command="echo hi > generated.txt")
    assert mutating.startswith("BLOCKED: command risk 'mutating' requires allow_write=True")
    assert not (root / "generated.txt").exists()

    install = loop._tool_run_command(command="python -m pip install requests")
    assert install.startswith("BLOCKED: command risk 'install' requires allow_write=True")

    bad_timeout = loop._tool_run_command(command="echo hi", timeout_sec="nope")
    assert "invalid run_command args" in bad_timeout
    zero_timeout = loop._tool_run_command(command="echo hi", timeout_sec=0)
    assert "invalid run_command args" in zero_timeout
    non_string = loop._tool_run_command(command=123)  # type: ignore[arg-type]
    assert "invalid run_command args" in non_string

    # With writes enabled the same redirection is allowed through the gate.
    writer = _loop(root, allow_write=True)
    wrote = writer._tool_run_command(command="echo hi > generated.txt")
    assert wrote.startswith("exit_code: 0\n")
    assert (root / "generated.txt").read_text(encoding="utf-8").strip() == "hi"


def test_shell_tool_approval_gate_is_canonical_and_fail_closed(
        tmp_path: Path, monkeypatch: Any) -> None:
    root = _workspace(tmp_path)
    loop = _loop(root, allow_write=True)
    seen: List[tuple[str, str]] = []

    def deny(action: str, description: str) -> bool:
        seen.append((action, description))
        return False

    monkeypatch.setattr(approval_gate, "approve", deny)
    denied = loop._tool_run_command(command="echo hi > denied.txt")
    assert denied == "BLOCKED: human approval denied/required."
    assert seen and seen[0][0] == "shell_exec"
    assert "run_command (risk=mutating)" in seen[0][1]
    assert not (root / "denied.txt").exists()

    def allow(action: str, description: str) -> bool:
        seen.append((action, description))
        return True

    monkeypatch.setattr(approval_gate, "approve", allow)
    approved = loop._tool_run_command(command="echo hi > approved.txt")
    assert approved.startswith("exit_code: 0\n")
    assert (root / "approved.txt").read_text(encoding="utf-8").strip() == "hi"


def test_shell_tool_cwd_confinement_and_scopes(
        tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    root = _workspace(tmp_path)
    loop = _loop(root, allow_write=False, path_scopes=["src"])

    escaped = loop._tool_run_command(command="echo hi", cwd="..")
    assert escaped.startswith("cwd blocked: .. is outside the workspace")
    out_of_scope = loop._tool_run_command(command="echo hi", cwd=".")
    assert out_of_scope.startswith("cwd blocked: . is outside allowed scopes")
    inside = loop._tool_run_command(command="echo hi", cwd="src")
    assert inside.startswith("exit_code: 0\n")
    assert "hi" in inside


def test_shell_tool_end_to_end_run(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    root = _workspace(tmp_path)
    agent = ScriptedAgent([
        _tool_call("run_command", command="echo end-to-end"),
        _finish("ran echo"),
    ])
    loop = AgentLoop(
        agent=agent, root_dir=str(root), enable_shell=True,
        enable_cognitive_substrate=False, enable_test_time_compute=False,
    )
    result = loop.run("run a shell command")
    assert result.success, result.error
    assert result.tool_counts.get("run_command") == 1
    command_steps = [s for s in result.steps if s.action == "run_command"]
    assert command_steps
    assert "end-to-end" in command_steps[0].observation
    assert "run_command" in agent.prompts[0]


def test_shell_tool_removed_by_readonly_profile(tmp_path: Path) -> None:
    root = _workspace(tmp_path)
    loop = _loop(root, allow_write=True, policy_profile="readonly")
    assert loop.allow_write is False
    assert loop.allowed_tools is not None
    assert "run_command" not in loop.allowed_tools
