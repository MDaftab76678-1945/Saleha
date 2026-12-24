"""CLI coverage for session store v2, background task inspection, eval flags."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.memory.session_registry import SessionRegistry
from saleha.core.memory.session_store import session_store
from saleha.core.platform.atomic_io import atomic_write_json


def _env(monkeypatch: Any, home: Path) -> None:
    monkeypatch.setenv("SALEHA_HOME", str(home))


def test_sessions_cli_list_show_delete_and_migrate(
        tmp_path: Path, monkeypatch: Any) -> None:
    home = tmp_path / "home"
    _env(monkeypatch, home)
    registry = SessionRegistry(home)
    state = registry.create("fix the parser\nmore detail", model="m1")

    listed = CliRunner().invoke(cli, ["sessions", "list"])
    assert listed.exit_code == 0, listed.output
    assert state.session_id in listed.output
    assert "fix the parser" in listed.output

    listed_json = CliRunner().invoke(cli, ["sessions", "list", "--json"])
    assert listed_json.exit_code == 0, listed_json.output
    items = json.loads(listed_json.output)
    assert items[0]["session_id"] == state.session_id

    shown = CliRunner().invoke(cli, ["sessions", "show", state.session_id])
    assert shown.exit_code == 0, shown.output
    assert "fix the parser" in shown.output
    missing = CliRunner().invoke(cli, ["sessions", "show", "nope"])
    assert missing.exit_code == 1

    legacy = home / "session.json"
    legacy.write_text(json.dumps({
        "goal": "legacy interrupted", "status": "in_progress", "attempts": 2,
    }), encoding="utf-8")
    migrated = CliRunner().invoke(cli, ["sessions", "migrate"])
    assert migrated.exit_code == 0, migrated.output
    assert "migrated legacy session as legacy-" in migrated.output
    again = CliRunner().invoke(cli, ["sessions", "migrate"])
    assert again.exit_code == 0, again.output
    assert "nothing to migrate" in again.output

    deleted = CliRunner().invoke(cli, ["sessions", "delete", state.session_id])
    assert deleted.exit_code == 0, deleted.output
    assert registry.get(state.session_id) is None
    deleted_again = CliRunner().invoke(cli, ["sessions", "delete", state.session_id])
    assert deleted_again.exit_code == 1


def test_sessions_resume_roundtrip_with_fake_orchestrator(
        tmp_path: Path, monkeypatch: Any) -> None:
    home = tmp_path / "home"
    _env(monkeypatch, home)
    registry = SessionRegistry(home)
    state = registry.create("resume me", model="old-model")
    state.status = "in_progress"
    registry.save(state)

    calls: list[dict[str, Any]] = []
    original_path = session_store.storage_path

    class FakeOrchestrator:
        def __init__(self, model: str = "auto") -> None:
            self.model = model

        def execute_task(self, task: str, resume_session: bool = False) -> Any:
            calls.append({"task": task, "resume": resume_session, "model": self.model})
            loaded = session_store.load()
            assert loaded is not None
            loaded.attempts += 1
            loaded.status = "in_progress"
            session_store.save(loaded)
            return SimpleNamespace(success=True, attempts=loaded.attempts)

    with patch("saleha.orchestrator.SalehaOrchestrator", FakeOrchestrator):
        try:
            res = CliRunner().invoke(
                cli, ["sessions", "resume", state.session_id, "--model", "new-model", "--json"])
        finally:
            session_store.storage_path = original_path
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output.strip().splitlines()[-1])
    assert payload["session_id"] == state.session_id
    assert payload["success"] is True
    assert payload["attempts"] == 2
    assert calls == [{"task": "", "resume": True, "model": "new-model"}]

    reloaded = SessionRegistry(home).get(state.session_id)
    assert reloaded is not None
    assert reloaded.model == "new-model"
    assert reloaded.attempts == 2
    assert reloaded.status == "completed"
    assert reloaded.title == "resume me"


def test_sessions_resume_missing_and_failure(
        tmp_path: Path, monkeypatch: Any) -> None:
    home = tmp_path / "home"
    _env(monkeypatch, home)
    res = CliRunner().invoke(cli, ["sessions", "resume", "missing"])
    assert res.exit_code == 1

    registry = SessionRegistry(home)
    state = registry.create("will fail")

    class FailingOrchestrator:
        def __init__(self, model: str = "auto") -> None:
            pass

        def execute_task(self, task: str, resume_session: bool = False) -> Any:
            return SimpleNamespace(success=False, attempts=1, error="boom")

    original_path = session_store.storage_path
    with patch("saleha.orchestrator.SalehaOrchestrator", FailingOrchestrator):
        try:
            res = CliRunner().invoke(cli, ["sessions", "resume", state.session_id])
        finally:
            session_store.storage_path = original_path
    assert res.exit_code == 1
    updated = registry.get(state.session_id)
    assert updated is not None
    assert updated.status == "failed"


def test_tasks_cli_lists_and_shows_persisted_tasks(tmp_path: Path) -> None:
    tasks_dir = tmp_path / "background" / "run-1"
    atomic_write_json(tasks_dir / "b1.json", {
        "task_id": "b1", "goal": "scan src", "status": "succeeded",
        "summary": "found 3 files", "created_at": 10.0, "steps": 2,
    })
    atomic_write_json(tasks_dir / "b2.json", {
        "task_id": "b2", "goal": "inspect tests", "status": "interrupted",
        "error": "process ended while task was running", "created_at": 20.0,
    })
    (tasks_dir / "broken.json").write_text("{bad", encoding="utf-8")

    listed = CliRunner().invoke(cli, ["tasks", "list", "--dir", str(tmp_path)])
    assert listed.exit_code == 0, listed.output
    assert "b1" in listed.output and "succeeded" in listed.output
    assert "b2" in listed.output and "interrupted" in listed.output
    assert "broken" not in listed.output

    payload = json.loads(CliRunner().invoke(
        cli, ["tasks", "list", "--dir", str(tmp_path), "--json"]).output)
    assert [t["task_id"] for t in payload] == ["b1", "b2"]

    shown = CliRunner().invoke(
        cli, ["tasks", "show", "b1", "--dir", str(tmp_path)])
    assert shown.exit_code == 0, shown.output
    assert "found 3 files" in shown.output
    assert "steps: 2" in shown.output

    missing = CliRunner().invoke(
        cli, ["tasks", "show", "nope", "--dir", str(tmp_path)])
    assert missing.exit_code == 1

    empty = CliRunner().invoke(cli, ["tasks", "list", "--dir", str(tmp_path / "none")])
    assert empty.exit_code == 0
    assert "no background tasks" in empty.output


def _invoke_agent(tmp_path: Path, *extra: str) -> Any:
    return CliRunner().invoke(
        cli, ["agent", "inspect", "--dir", str(tmp_path), "--json", *extra])


def test_agent_cli_runtime_v2_flags_reach_loop(tmp_path: Path) -> None:
    fake = MagicMock()
    fake.run.return_value = MagicMock(
        success=True, verification="", final_message="ok", error="", steps=[])

    with patch("saleha.cli.commands.core_agentic._cmds.AgentLoop", return_value=fake) as loop:
        res = _invoke_agent(
            tmp_path, "--background-subagents", "--context-brain",
            "--policy", "standard", "--audit-log", str(tmp_path / "a.jsonl"),
            "--scope", "src", "--scope", "tests")
    assert res.exit_code == 0, res.output
    kwargs = loop.call_args.kwargs
    assert kwargs["enable_subagents"] is True
    assert kwargs["enable_background_tasks"] is True
    assert kwargs["enable_context_brain"] is True
    assert kwargs["policy_profile"] == "standard"
    assert kwargs["audit_log_path"] == str(tmp_path / "a.jsonl")
    assert kwargs["path_scopes"] == ["src", "tests"]

    with patch("saleha.cli.commands.core_agentic._cmds.AgentLoop", return_value=fake) as loop:
        res = _invoke_agent(tmp_path)
    assert res.exit_code == 0, res.output
    kwargs = loop.call_args.kwargs
    assert kwargs["enable_subagents"] is False
    assert kwargs["enable_background_tasks"] is False
    assert kwargs["enable_context_brain"] is False
    assert kwargs["policy_profile"] is None
    assert kwargs["audit_log_path"] is None
    assert kwargs["path_scopes"] is None
