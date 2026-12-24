"""Agent Runtime v2: background tasks, context brain, native tools, safety."""

from __future__ import annotations

import importlib
import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pytest

from saleha.agents.base_agent import AgentResponse, BaseAgent
from saleha.core.harness.audit_trail import AuditTrail
from saleha.core.harness.policy_profiles import (
    READ_ONLY_TOOLS,
    apply_profile,
    get_profile,
)
from saleha.core.loop import context_brain as cb
from saleha.core.loop.agentic_loop import AgentLoop
from saleha.core.loop.background_tasks import BackgroundTaskManager, format_task
from saleha.core.loop.native_tools import (
    normalize_openai_tool_calls,
    openai_tools,
    to_prompt_block,
)
from saleha.core.loop.subagent_runtime import SubagentSpec

# The package __init__ re-exports instances under these names (approval_gate,
# model_provider), so resolve the actual modules through importlib.
approval_gate = importlib.import_module("saleha.core.harness.approval_gate")
mp = importlib.import_module("saleha.core.platform.model_provider")


@dataclass
class _FakeResult:
    success: bool = True
    final_message: str = "ok"
    error: str = ""
    steps: List[Any] = field(default_factory=list)
    tool_counts: Dict[str, int] = field(default_factory=dict)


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


def _workspace(tmp_path: Path) -> str:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text(
        "def charge(amount):\n    return amount * 2\n", encoding="utf-8")
    (root / "outside.py").write_text("x = 1\n", encoding="utf-8")
    return str(root)


def _wait_for(predicate: Any, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


# ---------------------------------------------------------------------------
# Background tasks
# ---------------------------------------------------------------------------

def test_background_submit_returns_before_child_finishes() -> None:
    release = threading.Event()
    started = threading.Event()

    class _Loop:
        def __init__(self, spec: SubagentSpec) -> None:
            self.spec = spec

        def run(self, goal: str) -> _FakeResult:
            started.set()
            release.wait(5)
            return _FakeResult(success=True, final_message=f"done {goal}",
                               steps=[1, 2], tool_counts={"read_file": 2})

    manager = BackgroundTaskManager(lambda spec: _Loop(spec), max_workers=2)
    snapshot = manager.submit(SubagentSpec(goal="scan", task_id="t1"))
    assert snapshot.status == "queued"
    assert started.wait(2)
    assert manager.get("t1").status == "running"
    assert manager.get("t1").terminal is False
    release.set()
    done = manager.wait("t1", timeout=3)
    assert done is not None
    assert done.status == "succeeded"
    assert done.summary == "done scan"
    assert done.steps == 2
    assert done.tool_counts == {"read_file": 2}
    assert "t1" in format_task(done)


def test_background_duplicate_task_id_rejected() -> None:
    release = threading.Event()

    class _Loop:
        def __init__(self, spec: SubagentSpec) -> None:
            pass

        def run(self, goal: str) -> _FakeResult:
            release.wait(2)
            return _FakeResult()

    manager = BackgroundTaskManager(lambda spec: _Loop(spec))
    manager.submit(SubagentSpec(goal="a", task_id="dup"))
    with pytest.raises(ValueError, match="duplicate background task_id"):
        manager.submit(SubagentSpec(goal="b", task_id="dup"))
    release.set()
    manager.wait("dup", timeout=3)


def test_background_queued_task_can_be_cancelled_before_start() -> None:
    release = threading.Event()
    started = threading.Event()
    called: List[str] = []

    class _Loop:
        def __init__(self, spec: SubagentSpec) -> None:
            self.spec = spec

        def run(self, goal: str) -> _FakeResult:
            called.append(self.spec.task_id)
            if self.spec.task_id == "first":
                started.set()
                release.wait(5)
            return _FakeResult(success=True, final_message="ok")

    manager = BackgroundTaskManager(lambda spec: _Loop(spec), max_workers=1)
    manager.submit(SubagentSpec(goal="a", task_id="first"))
    assert started.wait(2)
    manager.submit(SubagentSpec(goal="b", task_id="second"))
    assert manager.get("second").status == "queued"
    assert manager.cancel("second") is True
    assert manager.get("second").status == "cancelled"
    release.set()
    assert manager.wait("first", timeout=3).status == "succeeded"
    assert manager.wait("second", timeout=3).status == "cancelled"
    assert called == ["first"]
    # Terminal task cannot be cancelled again.
    assert manager.cancel("second") is False


def test_background_running_task_cancel_waits_for_child_loop() -> None:
    started = threading.Event()

    class _Loop:
        def __init__(self, spec: SubagentSpec) -> None:
            self.spec = spec

        def run(self, goal: str) -> _FakeResult:
            started.set()
            assert self.spec.cancel_event is not None
            self.spec.cancel_event.wait(5)
            return _FakeResult(success=False,
                               error="Agent cancelled by caller at step 2")

    manager = BackgroundTaskManager(lambda spec: _Loop(spec), max_workers=1)
    manager.submit(SubagentSpec(goal="hang", task_id="c1"))
    assert started.wait(2)
    assert manager.cancel("c1") is True
    # Still running until the child actually stops; the manager must not lie.
    assert manager.get("c1").status == "running"
    assert manager.get("c1").cancel_requested is True
    done = manager.wait("c1", timeout=3)
    assert done.status == "cancelled"
    assert "cancelled by caller" in done.error


def test_background_child_exception_is_failed_not_swallowed(caplog: Any) -> None:
    class _Boom:
        def __init__(self, spec: SubagentSpec) -> None:
            pass

        def run(self, goal: str) -> _FakeResult:
            raise RuntimeError("child exploded")

    manager = BackgroundTaskManager(lambda spec: _Boom(spec))
    with caplog.at_level("ERROR"):
        manager.submit(SubagentSpec(goal="x", task_id="boom"))
        done = manager.wait("boom", timeout=3)
    assert done.status == "failed"
    assert "RuntimeError: child exploded" in done.error
    assert "child exploded" in caplog.text


def test_background_recovery_marks_interrupted_and_keeps_finished(tmp_path: Path) -> None:
    from saleha.core.platform.atomic_io import atomic_write_json

    atomic_write_json(tmp_path / "running.json", {
        "task_id": "running", "goal": "was running", "status": "running",
        "created_at": 1.0, "started_at": 2.0,
    })
    atomic_write_json(tmp_path / "done.json", {
        "task_id": "done", "goal": "finished", "status": "succeeded",
        "summary": "ok", "created_at": 0.5,
    })
    manager = BackgroundTaskManager(lambda spec: None, persistence_dir=tmp_path)
    interrupted = manager.get("running")
    assert interrupted.status == "interrupted"
    assert "outcome is unknown" in interrupted.error
    persisted = json.loads((tmp_path / "running.json").read_text(encoding="utf-8"))
    assert persisted["status"] == "interrupted"
    assert manager.get("done").status == "succeeded"
    assert manager.get("done").summary == "ok"


def test_background_persistence_failure_is_logged(tmp_path: Path, caplog: Any) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")

    class _Loop:
        def __init__(self, spec: SubagentSpec) -> None:
            pass

        def run(self, goal: str) -> _FakeResult:
            return _FakeResult(success=True, final_message="ok")

    manager = BackgroundTaskManager(lambda spec: _Loop(spec),
                                    persistence_dir=blocker / "nested")
    with caplog.at_level("WARNING"):
        manager.submit(SubagentSpec(goal="g", task_id="p1"))
        done = manager.wait("p1", timeout=3)
    assert done.status == "succeeded"
    assert "could not write" in caplog.text


def test_agent_loop_parent_cancel_event_stops_run(tmp_path: Path) -> None:
    root = _workspace(tmp_path)
    event = threading.Event()
    event.set()
    loop = AgentLoop(agent=ScriptedAgent([_finish("never")]), root_dir=root,
                     cancel_event=event, enable_cognitive_substrate=False,
                     enable_test_time_compute=False)
    result = loop.run("do work")
    assert result.success is False
    assert "cancelled" in result.error.lower()


def test_agent_loop_background_tools_end_to_end(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    root = _workspace(tmp_path)

    def factory(spec: SubagentSpec) -> ScriptedAgent:
        return ScriptedAgent([
            _tool_call("read_file", path="src/app.py"),
            _finish(f"scanned {spec.task_id}"),
        ])

    loop = AgentLoop(
        agent=ScriptedAgent([]), root_dir=root,
        enable_subagents=True, enable_background_tasks=True,
        subagent_agent_factory=factory,
        subagent_session_dir=str(tmp_path / "sessions"),
        enable_cognitive_substrate=False, enable_test_time_compute=False,
    )
    out = loop._tool_spawn_background(tasks=[
        {"task_id": "bg1", "goal": "inspect src/app.py"},
        {"task_id": "bg2", "goal": "inspect outside.py"},
    ])
    assert "[bg1]" in out and "[bg2]" in out
    assert "check_task" in out

    manager = loop.background_manager
    assert manager is not None
    for task_id in ("bg1", "bg2"):
        done = manager.wait(task_id, timeout=5)
        assert done is not None and done.status == "succeeded", done
        stored = json.loads(
            (tmp_path / "sessions" / "background" / f"{task_id}.json")
            .read_text(encoding="utf-8"))
        assert stored["status"] == "succeeded"

    checked = loop._tool_check_task(task_id="bg1")
    assert "SUCCEEDED" in checked and "scanned bg1" in checked
    listed = loop._tool_list_tasks()
    assert "bg1" in listed and "bg2" in listed
    assert "nothing to cancel" in loop._tool_cancel_task(task_id="bg1")
    assert "unknown background task" in loop._tool_check_task(task_id="nope")


def test_agent_loop_background_tools_disabled_and_bad_args(tmp_path: Path) -> None:
    root = _workspace(tmp_path)
    loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root,
                     enable_cognitive_substrate=False,
                     enable_test_time_compute=False)
    assert "BLOCKED" in loop._tool_spawn_background(tasks=[{"goal": "x"}])
    assert "BLOCKED" in loop._tool_check_task(task_id="x")
    assert "BLOCKED" in loop._tool_cancel_task(task_id="x")
    assert "BLOCKED" in loop._tool_list_tasks()

    no_tasks = AgentLoop(
        agent=ScriptedAgent([]), root_dir=root,
        enable_subagents=True, enable_background_tasks=True,
        subagent_agent_factory=lambda spec: ScriptedAgent([_finish("ok")]),
        subagent_session_dir="",
        enable_cognitive_substrate=False, enable_test_time_compute=False,
    )
    assert no_tasks._tool_spawn_background(tasks=None).startswith("bad args")
    assert no_tasks._tool_cancel_task(task_id="").startswith("bad args")
    assert no_tasks._tool_list_tasks() == "no background tasks have been started"


# ---------------------------------------------------------------------------
# Context brain
# ---------------------------------------------------------------------------

def test_build_context_brain_sections_and_budget() -> None:
    calls: List[Dict[str, Any]] = []

    class _Packer:
        def pack(self, goal: str, budget_chars: int = 0, model: str = "") -> str:
            calls.append({"goal": goal, "budget": budget_chars, "model": model})
            return "PACKED-REPO " + ("r" * 500)

    class _Memory:
        def semantic_search(self, query: str, top_k: int = 5) -> List[Any]:
            return [(SimpleNamespace(goal="fixed charge bug", code="return amount * 3"), 0.9)]

    text = cb.build_context_brain("fix charge", "/repo", "m1", budget_chars=300,
                                  packer=_Packer(), memory=_Memory())
    assert calls and calls[0]["goal"] == "fix charge"
    assert calls[0]["budget"] == 210
    assert "Repository context" in text
    assert "Relevant memory" in text
    assert "fixed charge bug" in text
    assert len(text) <= 300


def test_build_context_brain_empty_and_failures_logged(caplog: Any) -> None:
    class _Empty:
        def pack(self, goal: str, budget_chars: int = 0, model: str = "") -> str:
            return ""

    class _EmptyMem:
        def semantic_search(self, query: str, top_k: int = 5) -> List[Any]:
            return []

        def search(self, query: str) -> List[Any]:
            return []

    assert cb.build_context_brain("g", "/repo", packer=_Empty(), memory=_EmptyMem()) == ""
    assert cb.build_context_brain("", "/repo", packer=_Empty(), memory=_EmptyMem()) == ""
    assert cb.build_context_brain("g", "/repo", budget_chars=0,
                                  packer=_Empty(), memory=_EmptyMem()) == ""

    class _Boom:
        def pack(self, goal: str, budget_chars: int = 0, model: str = "") -> str:
            raise RuntimeError("packer failed")

        def semantic_search(self, query: str, top_k: int = 5) -> List[Any]:
            raise RuntimeError("memory failed")

        def search(self, query: str) -> List[Any]:
            raise RuntimeError("memory keyword failed")

    with caplog.at_level("WARNING", logger=cb.__name__):
        assert cb.build_context_brain("g", "/repo", packer=_Boom(), memory=_Boom()) == ""
    assert "repo context packing failed" in caplog.text
    assert "memory semantic search failed" in caplog.text


def test_agent_loop_context_brain_opt_in_and_failure_tolerant(
        tmp_path: Path, monkeypatch: Any, caplog: Any) -> None:
    root = _workspace(tmp_path)
    monkeypatch.setattr(cb, "build_context_brain",
                        lambda *a, **k: "CONTEXT-BRAIN-MARKER")

    parent = ScriptedAgent([_tool_call("list_dir", path="."), _finish("done")])
    loop = AgentLoop(agent=parent, root_dir=root, enable_context_brain=True,
                     enable_cognitive_substrate=False, enable_test_time_compute=False)
    result = loop.run("look around")
    assert result.success, result.error
    assert "## Context Brain" in parent.prompts[0]
    assert "CONTEXT-BRAIN-MARKER" in parent.prompts[0]

    plain = ScriptedAgent([_tool_call("list_dir", path="."), _finish("done")])
    loop2 = AgentLoop(agent=plain, root_dir=root,
                      enable_cognitive_substrate=False, enable_test_time_compute=False)
    assert loop2.run("look around").success
    assert "Context Brain" not in plain.prompts[0]

    def _explode(*a: Any, **k: Any) -> str:
        raise RuntimeError("context engine down")

    monkeypatch.setattr(cb, "build_context_brain", _explode)
    resilient = ScriptedAgent([_tool_call("list_dir", path="."), _finish("done")])
    loop3 = AgentLoop(agent=resilient, root_dir=root, enable_context_brain=True,
                      enable_cognitive_substrate=False, enable_test_time_compute=False)
    from saleha.core.loop import agentic_loop as al
    with caplog.at_level("WARNING", logger=al.__name__):
        assert loop3.run("look around").success
    assert "context brain unavailable" in caplog.text


# ---------------------------------------------------------------------------
# Native tool calling gateway
# ---------------------------------------------------------------------------

def test_openai_tools_schema_and_filtering() -> None:
    tools = openai_tools(["read_file", "not_a_tool"])
    assert len(tools) == 1
    fn = tools[0]["function"]
    assert tools[0]["type"] == "function"
    assert fn["name"] == "read_file"
    assert "path" in fn["parameters"]["properties"]
    assert fn["parameters"]["required"] == ["path"]
    json.dumps(tools)
    assert len(openai_tools()) == len(openai_tools(None))
    assert len(openai_tools()) >= 5


def test_normalize_openai_tool_calls_reports_parse_errors(caplog: Any) -> None:
    message = {"tool_calls": [
        {"id": "c1", "function": {"name": "read_file",
                                  "arguments": '{"path": "a.py"}'}},
        {"id": "c2", "function": {"name": "read_file", "arguments": "{bad"}},
        {"id": "c3", "function": {"name": "list_dir", "arguments": ""}},
        {"id": "c4", "function": {"arguments": "{}"}},
        "garbage",
    ]}
    calls = normalize_openai_tool_calls(message)
    assert [c["id"] for c in calls] == ["c1", "c2", "c3"]
    assert calls[0]["arguments"] == {"path": "a.py"}
    assert calls[0]["parse_error"] == ""
    assert calls[1]["arguments"] == {}
    assert "invalid JSON tool arguments" in calls[1]["parse_error"]
    assert calls[2]["arguments"] == {}
    assert normalize_openai_tool_calls({"role": "assistant"}) == []
    assert normalize_openai_tool_calls("nope") == []


def test_to_prompt_block_is_valid_tool_call(monkeypatch: Any) -> None:
    block = to_prompt_block({"name": "read_file", "arguments": {"path": "a.py"}})
    assert block.startswith("```tool_call")
    payload = json.loads(block.split("```tool_call\n", 1)[1].split("\n```", 1)[0])
    assert payload == {"tool": "read_file", "args": {"path": "a.py"}}


def test_openai_provider_sends_tools_and_parses_reply(
        monkeypatch: Any) -> None:
    monkeypatch.delenv("SALEHA_LOCAL_ONLY", raising=False)
    posted: Dict[str, Any] = {}

    class _Resp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> Dict[str, Any]:
            return {
                "choices": [{"message": {
                    "content": None,
                    "tool_calls": [{
                        "id": "call_1", "type": "function",
                        "function": {"name": "read_file",
                                     "arguments": '{"path": "app.py"}'},
                    }],
                }}],
                "usage": {"total_tokens": 12},
            }

    def fake_post(url: str, json: Any = None, headers: Any = None,
                  timeout: Any = None, proxies: Any = None) -> _Resp:
        posted["url"] = url
        posted["payload"] = json
        return _Resp()

    monkeypatch.setattr(mp.requests, "post", fake_post)
    provider = mp.OpenAICompatibleProvider(
        base_url="https://example.test/v1", api_key="test-key",
        provider_name="test")
    tools = openai_tools(["read_file"])
    resp = provider.generate("gpt-4o-mini", "read app.py",
                             options={"tools": tools, "tool_choice": "auto"})
    assert resp.success is True
    assert resp.content == ""
    assert resp.tokens_used == 12
    assert posted["url"].endswith("/chat/completions")
    assert posted["payload"]["tools"] == tools
    assert posted["payload"]["tool_choice"] == "auto"
    assert resp.tool_calls == [{
        "id": "call_1", "name": "read_file",
        "arguments": {"path": "app.py"}, "parse_error": "",
    }]


def test_base_agent_passes_native_tools_and_returns_tool_calls() -> None:
    class _Provider(mp.ModelProvider):
        provider_name = "fake"

        def __init__(self) -> None:
            self.seen_options: Optional[Dict[str, Any]] = None

        def generate(self, model: str, prompt: str, options: Any = None,
                     response_format: Any = None,
                     disable_reasoning: bool = False) -> mp.ProviderResponse:
            self.seen_options = options
            return mp.ProviderResponse(
                success=True, content="", model_used=model,
                tool_calls=[{"id": "c1", "name": "read_file",
                             "arguments": {"path": "a.py"}, "parse_error": ""}])

        def is_available(self) -> bool:
            return True

    provider = _Provider()
    agent = BaseAgent(role="Agent", model="test-model", provider=provider)
    tools = openai_tools(["read_file"])
    response = agent.think("hi", tools=tools, tool_choice="auto")
    assert response.success is True
    assert response.tool_calls[0]["name"] == "read_file"
    assert provider.seen_options is not None
    assert provider.seen_options["tools"] == tools
    assert provider.seen_options["tool_choice"] == "auto"


# ---------------------------------------------------------------------------
# Safety v2: policy profiles, path scopes, audit trail, diff preview
# ---------------------------------------------------------------------------

def test_policy_profiles_narrow_tools_and_writes() -> None:
    with pytest.raises(ValueError):
        get_profile("nonexistent")

    tools, allow_write = apply_profile(get_profile("readonly"),
                                       requested_tools=["read_file", "write_file"],
                                       allow_write=True)
    assert allow_write is False
    assert tools == ["read_file"]

    tools, allow_write = apply_profile(get_profile("readonly"),
                                       requested_tools=["write_file"], allow_write=True)
    assert allow_write is False
    assert set(tools) == set(READ_ONLY_TOOLS)

    tools, allow_write = apply_profile(get_profile("standard"),
                                       requested_tools=["read_file", "patch_file"],
                                       allow_write=True)
    assert allow_write is True
    assert tools == ["read_file", "patch_file"]

    tools, allow_write = apply_profile(get_profile("trusted"),
                                       requested_tools=None, allow_write=False)
    assert allow_write is False
    assert tools is None


def test_agent_loop_policy_profile_readonly(tmp_path: Path) -> None:
    root = _workspace(tmp_path)
    loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True,
                     policy_profile="readonly",
                     enable_cognitive_substrate=False, enable_test_time_compute=False)
    assert loop.allow_write is False
    assert loop.allowed_tools == set(READ_ONLY_TOOLS)
    out = loop._tool_write_file(path="src/app.py", content="x")
    assert "BLOCKED" in out


def test_path_scopes_block_outside_read_and_write(
        tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    root = _workspace(tmp_path)
    loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True,
                     path_scopes=["src", "../escape"],
                     enable_cognitive_substrate=False, enable_test_time_compute=False)
    assert loop.path_scopes == [os.path.abspath(os.path.join(root, "src"))]
    assert loop._safe_path("src/app.py") is not None
    assert loop._safe_path("outside.py") is None

    inside = loop._tool_read_file(path="src/app.py")
    assert "amount * 2" in inside
    outside = loop._tool_read_file(path="outside.py")
    assert "no such file" in outside
    assert "x = 1" not in outside
    blocked = loop._tool_write_file(path="outside.py", content="hacked")
    assert "path traversal blocked" in blocked
    assert (Path(root) / "outside.py").read_text(encoding="utf-8") == "x = 1\n"
    allowed = loop._tool_write_file(path="src/new.py", content="y = 2\n")
    assert "written:" in allowed


def test_audit_trail_records_reports_corruption_and_failures(
        tmp_path: Path, caplog: Any) -> None:
    trail = AuditTrail(tmp_path / "audit.jsonl")
    assert trail.record("tool_call", step=1, tool="read_file") is True
    with open(trail.path, "a", encoding="utf-8") as fh:
        fh.write("not valid json\n")
    with caplog.at_level("WARNING", logger="saleha.core.harness.audit_trail"):
        entries = trail.read()
    assert len(entries) == 1
    assert entries[0]["tool"] == "read_file"
    assert "not valid JSON" in caplog.text

    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    bad = AuditTrail(blocker / "audit.jsonl")
    caplog.clear()
    with caplog.at_level("WARNING", logger="saleha.core.harness.audit_trail"):
        assert bad.record("x") is False
    assert "could not append audit event" in caplog.text


def test_agent_loop_writes_audit_log(tmp_path: Path) -> None:
    root = _workspace(tmp_path)
    audit_path = tmp_path / "logs" / "audit.jsonl"
    parent = ScriptedAgent([_tool_call("list_dir", path="."), _finish("done")])
    loop = AgentLoop(agent=parent, root_dir=root, audit_log_path=str(audit_path),
                     enable_cognitive_substrate=False, enable_test_time_compute=False)
    result = loop.run("list the repo")
    assert result.success, result.error
    events = AuditTrail(audit_path).read()
    kinds = [e["event"] for e in events]
    assert "tool_call" in kinds and "tool_result" in kinds
    call = next(e for e in events if e["event"] == "tool_call")
    assert call["tool"] == "list_dir"
    res = next(e for e in events if e["event"] == "tool_result")
    assert res["failed"] is False


def test_patch_file_approval_description_contains_diff_preview(
        tmp_path: Path, monkeypatch: Any) -> None:
    root = _workspace(tmp_path)
    descriptions: List[str] = []
    approve_result = {"value": False}

    def fake_approve(action: str, description: str) -> bool:
        assert action == "file_patch"
        descriptions.append(description)
        return approve_result["value"]

    monkeypatch.setattr(approval_gate, "approve", fake_approve)
    loop = AgentLoop(agent=ScriptedAgent([]), root_dir=root, allow_write=True,
                     enable_cognitive_substrate=False, enable_test_time_compute=False)
    target = Path(root) / "src" / "app.py"
    original = target.read_text(encoding="utf-8")

    denied = loop._tool_patch_file(path="src/app.py", search="amount * 2",
                                   replace="amount * 3")
    assert denied.startswith("BLOCKED")
    assert target.read_text(encoding="utf-8") == original
    assert descriptions and "--- a/src/app.py" in descriptions[0]
    assert "-    return amount * 2" in descriptions[0]
    assert "+    return amount * 3" in descriptions[0]

    descriptions.clear()
    approve_result["value"] = True
    ok = loop._tool_patch_file(path="src/app.py", search="amount * 2",
                               replace="amount * 3")
    assert ok == "successfully patched: src/app.py"
    assert "amount * 3" in target.read_text(encoding="utf-8")
