"""Native AIEP runtime bridge: real HTTP lifecycle, honesty, AgentLoop and CLI wiring."""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
from typing import Any, List, Optional
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from saleha.agents.base_agent import AgentResponse
from saleha.cli.commands import cli
from saleha.core.aiep.native_runtime import (
    AIEPNativeRuntimeClient,
    AIEPNativeRuntimeRunner,
    run_native_task,
)
from saleha.core.loop.agentic_loop import AgentLoop

approval_gate = importlib.import_module("saleha.core.harness.approval_gate")

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SERVER_BIN = next(
    (
        _REPO_ROOT / "aiep" / "target" / profile / ("aiep-server.exe" if os.name == "nt" else "aiep-server")
        for profile in ("release", "debug")
        if (_REPO_ROOT / "aiep" / "target" / profile / ("aiep-server.exe" if os.name == "nt" else "aiep-server")).is_file()
    ),
    None,
)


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


def _loop(root: Path, *, enable_aiep_native: bool = True, allow_write: bool = True,
          **kwargs: Any) -> AgentLoop:
    return AgentLoop(
        agent=ScriptedAgent([]), root_dir=str(root), allow_write=allow_write,
        enable_aiep_native=enable_aiep_native, enable_cognitive_substrate=False,
        enable_test_time_compute=False, min_actions_before_finish=0,
        **kwargs)


@pytest.mark.skipif(_SERVER_BIN is None, reason="aiep-server binary not built (cd aiep && cargo build -p aiep-server)")
def test_real_native_runtime_lifecycle_over_http() -> None:
    result = run_native_task(
        objective="Verify the native AIEP runtime end to end from Python",
        title="python bridge probe",
        timeout_s=30.0,
    )
    assert result["available"] is True, result
    assert result["ok"] is True, result
    assert result["status"] == "COMPLETED"
    assert result["verified"] is True
    assert len(result["artifact_sha256"]) == 64
    assert result["task_id"] and result["agent_id"]
    assert result["audit_count"] >= 1
    event_types = [event.get("event_type") for event in result["events"]]
    assert "task.completed" in event_types
    assert "verification.passed" in event_types
    stage_names = [entry["stage"] for entry in result["stages"]]
    assert stage_names == [
        "register_agent", "create_task", "formalize", "plan", "authorize",
        "schedule", "execute", "verify", "get_task", "events", "audit",
    ]
    assert all(entry["ok"] for entry in result["stages"])


def test_missing_server_binary_is_reported_honestly(tmp_path: Path) -> None:
    runner = AIEPNativeRuntimeRunner(server_bin=tmp_path / "missing-aiep-server.exe")
    result = runner.run_task(objective="must not fake success", timeout_s=5.0).to_dict()
    assert result["available"] is False
    assert result["ok"] is False
    assert "not found" in result["error"]
    assert result["stages"] == []


def test_invalid_objective_is_rejected() -> None:
    result = run_native_task(objective="   ")
    assert result["available"] is False
    assert result["ok"] is False
    assert "objective" in result["error"]


def test_unreachable_external_server_is_reported_honestly(tmp_path: Path) -> None:
    runner = AIEPNativeRuntimeRunner(base_url="http://127.0.0.1:1", server_bin=tmp_path / "x")
    result = runner.run_task(objective="connect to nothing", timeout_s=2.0).to_dict()
    assert result["available"] is False
    assert result["ok"] is False
    assert "failed" in result["error"] or "health" in result["error"]


def test_native_client_rejects_malformed_base_url() -> None:
    response = AIEPNativeRuntimeClient("ftp://127.0.0.1:1").health()
    assert response.ok is False
    assert response.status == 0
    assert "unsupported base URL" in response.error


def test_aiep_native_tool_disabled_by_default(tmp_path: Path) -> None:
    loop = _loop(tmp_path, enable_aiep_native=False)
    out = loop._tool_run_aiep_native_task(objective="anything")
    assert "BLOCKED: aiep_native tool disabled" in out


def test_aiep_native_tool_validates_args(tmp_path: Path) -> None:
    loop = _loop(tmp_path)
    assert "objective must be a non-empty string" in loop._tool_run_aiep_native_task(objective=" ")
    assert "title must be a string" in loop._tool_run_aiep_native_task(objective="x", title=123)  # type: ignore[arg-type]
    assert "timeout_sec" in loop._tool_run_aiep_native_task(objective="x", timeout_sec="nope")
    assert "timeout_sec" in loop._tool_run_aiep_native_task(objective="x", timeout_sec=0)
    assert "timeout_sec" in loop._tool_run_aiep_native_task(objective="x", timeout_sec=float("nan"))
    assert "timeout_sec" in loop._tool_run_aiep_native_task(objective="x", timeout_sec=float("inf"))


def test_aiep_native_tool_approval_gate_fails_closed(tmp_path: Path, monkeypatch: Any) -> None:
    loop = _loop(tmp_path)
    seen: List[tuple[str, str]] = []

    def deny(action: str, description: str) -> bool:
        seen.append((action, description))
        return False

    monkeypatch.setattr(approval_gate, "approve", deny)
    out = loop._tool_run_aiep_native_task(objective="denied native task")
    assert out == "BLOCKED: human approval denied/required."
    assert seen and seen[0][0] == "aiep_exec"
    assert "run_aiep_native_task: denied native task" in seen[0][1]


@pytest.mark.skipif(_SERVER_BIN is None, reason="aiep-server binary not built")
def test_aiep_native_tool_end_to_end_agent_loop(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    monkeypatch.delenv("AIEP_NATIVE_URL", raising=False)
    agent = ScriptedAgent([
        _tool_call("run_aiep_native_task", objective="prove agent loop can call native AIEP"),
        _finish("native runtime task completed"),
    ])
    loop = AgentLoop(
        agent=agent, root_dir=str(tmp_path), allow_write=True,
        enable_aiep_native=True, enable_cognitive_substrate=False,
        enable_test_time_compute=False,
    )
    result = loop.run("run a native aiep task")
    assert result.success, result.error
    assert result.tool_counts.get("run_aiep_native_task") == 1
    steps = [step for step in result.steps if step.action == "run_aiep_native_task"]
    assert steps and "aiep_native completed:" in steps[0].observation
    assert "verified=True" in steps[0].observation
    assert "run_aiep_native_task" in agent.prompts[0]


def test_aiep_native_tool_removed_by_readonly_profile(tmp_path: Path) -> None:
    loop = _loop(tmp_path, allow_write=True, policy_profile="readonly")
    assert "run_aiep_native_task" not in (loop.allowed_tools or [])


def test_agent_cli_aiep_native_flag_wiring(tmp_path: Path) -> None:
    from unittest.mock import MagicMock

    with patch("saleha.cli.commands.core_agentic._cmds.AgentLoop") as loop:
        loop.return_value.run.return_value = MagicMock(
            success=True, verification="", final_message="ok", error="", steps=[])
        res = CliRunner().invoke(
            cli, ["agent", "list files", "--dir", str(tmp_path), "--json", "--aiep-native"])
    assert res.exit_code == 0, res.output
    kwargs = loop.call_args.kwargs
    assert kwargs["enable_aiep_native"] is True


def test_rsi_aiep_native_cli_reports_missing_binary(tmp_path: Path) -> None:
    env = {"AIEP_SERVER_BIN": str(tmp_path / "nope.exe"), "AIEP_NATIVE_URL": ""}
    with patch.dict(os.environ, env):
        res = CliRunner().invoke(cli, ["rsi", "aiep-native", "--objective", "x", "--json"])
    assert res.exit_code == 1
    payload = json.loads(res.output)
    assert payload["ok"] is False
    assert "not found" in payload["error"]


@pytest.mark.skipif(_SERVER_BIN is None, reason="aiep-server binary not built")
def test_rsi_aiep_native_cli_runs_real_lifecycle() -> None:
    res = CliRunner().invoke(
        cli, ["rsi", "aiep-native", "--objective", "CLI native lifecycle", "--json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["ok"] is True
    assert payload["status"] == "COMPLETED"
    assert payload["verified"] is True
    assert "task.completed" in [event.get("event_type") for event in payload["events"]]
