"""Subagent runtime tests: parallel children, isolation, honest failures."""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pytest

from saleha.agents.base_agent import AgentResponse
from saleha.core.loop import subagent_runtime as sr
from saleha.core.loop.agentic_loop import AgentLoop
from saleha.core.loop.subagent_runtime import (
    READ_ONLY_TOOLS,
    SubagentOutcome,
    SubagentRuntime,
    SubagentSpec,
    build_specs,
    format_outcomes,
)


@dataclass
class _FakeResult:
    success: bool = True
    final_message: str = "ok"
    error: str = ""
    steps: List[Any] = field(default_factory=list)
    tool_counts: Dict[str, int] = field(default_factory=dict)


class _FakeLoop:
    def __init__(self, spec: SubagentSpec, fn: Any) -> None:
        self.spec = spec
        self._fn = fn

    def run(self, goal: str, on_event: Any = None) -> _FakeResult:
        return self._fn(self.spec, goal)


class ScriptedAgent:
    """Returns scripted replies, one per think() call."""

    def __init__(self, responses: List[str]) -> None:
        self.responses = list(responses)
        self.prompts: List[str] = []

    def think(self, prompt: str, previous_error_reflexion: Optional[str] = None,
              complexity_score: float = 0.0, disable_reasoning: bool = False,
              **kwargs: Any) -> AgentResponse:
        self.prompts.append(prompt)
        return AgentResponse(success=True, content=self.responses.pop(0))


def _tool_call(tool_name: str, **args: Any) -> str:
    return f'```tool_call\n{{"tool": "{tool_name}", "args": {json.dumps(args)}}}\n```'


def _finish(summary: str = "done") -> str:
    return f'```json\n{{"finish": "{summary}"}}\n```'


# ---------------------------------------------------------------------------
# Runtime unit tests
# ---------------------------------------------------------------------------

def test_run_one_maps_result_and_persists(tmp_path: Any) -> None:
    def fn(spec: SubagentSpec, goal: str) -> _FakeResult:
        assert goal == spec.goal
        return _FakeResult(success=True, final_message="found 3 callers",
                           steps=[1, 2], tool_counts={"search_repo": 2})

    runtime = SubagentRuntime(
        lambda spec: _FakeLoop(spec, fn),
        persistence_dir=tmp_path / "sessions",
    )
    outcome = runtime.run_one(SubagentSpec(goal="find callers", task_id="callers"))

    assert outcome.success is True
    assert outcome.task_id == "callers"
    assert outcome.summary == "found 3 callers"
    assert outcome.error == ""
    assert outcome.steps == 2
    assert outcome.tool_counts == {"search_repo": 2}

    saved = json.loads((tmp_path / "sessions" / "callers.json").read_text(encoding="utf-8"))
    assert saved["task_id"] == "callers"
    assert saved["success"] is True
    assert saved["summary"] == "found 3 callers"


def test_run_one_records_and_logs_child_exception(caplog: Any) -> None:
    def boom(spec: SubagentSpec, goal: str) -> Any:
        raise RuntimeError("child blew up")

    runtime = SubagentRuntime(lambda spec: _FakeLoop(spec, boom))
    with caplog.at_level("ERROR", logger=sr.__name__):
        outcome = runtime.run_one(SubagentSpec(goal="break", task_id="b"))

    assert outcome.success is False
    assert "RuntimeError: child blew up" in outcome.error
    assert "child blew up" in caplog.text


def test_factory_exception_becomes_failed_outcome(caplog: Any) -> None:
    def factory(spec: SubagentSpec) -> Any:
        raise ValueError("factory refused")

    runtime = SubagentRuntime(factory)
    with caplog.at_level("ERROR", logger=sr.__name__):
        outcome = runtime.run_one(SubagentSpec(goal="g", task_id="f"))

    assert outcome.success is False
    assert "ValueError: factory refused" in outcome.error
    assert caplog.records


def test_unsuccessful_result_without_error_still_reports_error() -> None:
    runtime = SubagentRuntime(
        lambda spec: _FakeLoop(spec, lambda s, g: _FakeResult(success=False, error="")))
    outcome = runtime.run_one(SubagentSpec(goal="g", task_id="t"))
    assert outcome.success is False
    assert outcome.error


def test_persistence_failure_is_logged_not_silent(tmp_path: Any, caplog: Any) -> None:
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("file", encoding="utf-8")
    runtime = SubagentRuntime(
        lambda spec: _FakeLoop(spec, lambda s, g: _FakeResult(success=True)),
        persistence_dir=blocker / "nested",
    )
    with caplog.at_level("WARNING", logger=sr.__name__):
        outcome = runtime.run_one(SubagentSpec(goal="g", task_id="p"))

    assert outcome.success is True  # persistence is observability, not the task
    assert "could not persist subagent outcome" in caplog.text


def test_run_parallel_is_really_concurrent_and_preserves_order() -> None:
    barrier = threading.Barrier(2, timeout=5)

    def fn(spec: SubagentSpec, goal: str) -> _FakeResult:
        barrier.wait()  # would raise BrokenBarrierError if run sequentially
        return _FakeResult(success=True, final_message=f"done:{spec.task_id}")

    runtime = SubagentRuntime(lambda spec: _FakeLoop(spec, fn), max_workers=2)
    specs = [SubagentSpec(goal="g1", task_id="first"),
             SubagentSpec(goal="g2", task_id="second")]
    outcomes = runtime.run_parallel(specs)

    assert [o.task_id for o in outcomes] == ["first", "second"]
    assert all(o.success for o in outcomes), [o.error for o in outcomes]
    assert [o.summary for o in outcomes] == ["done:first", "done:second"]


def test_run_parallel_enforces_limit_without_dropping_tasks() -> None:
    calls: List[str] = []

    def fn(spec: SubagentSpec, goal: str) -> _FakeResult:
        calls.append(spec.task_id)
        return _FakeResult(success=True, final_message="ok")

    runtime = SubagentRuntime(lambda spec: _FakeLoop(spec, fn), max_subagents=1)
    outcomes = runtime.run_parallel([
        SubagentSpec(goal="g1", task_id="one"),
        SubagentSpec(goal="g2", task_id="two"),
    ])

    assert calls == ["one"]
    assert len(outcomes) == 2
    assert outcomes[0].success is True
    assert outcomes[1].success is False
    assert "limit exceeded" in outcomes[1].error


def test_run_parallel_rejects_duplicate_task_ids() -> None:
    calls: List[str] = []

    def fn(spec: SubagentSpec, goal: str) -> _FakeResult:
        calls.append(spec.task_id)
        return _FakeResult(success=True, final_message="ok")

    runtime = SubagentRuntime(lambda spec: _FakeLoop(spec, fn))
    outcomes = runtime.run_parallel([
        SubagentSpec(goal="g1", task_id="dup"),
        SubagentSpec(goal="g2", task_id="dup"),
    ])

    assert calls == ["dup"]
    assert outcomes[0].success is True
    assert outcomes[1].success is False
    assert "duplicate task_id" in outcomes[1].error


def test_run_parallel_times_out_a_hung_child(monkeypatch: Any, caplog: Any) -> None:
    monkeypatch.setattr(sr, "_GRACE_SEC", 0.05)

    def hang(spec: SubagentSpec, goal: str) -> _FakeResult:
        time.sleep(1.0)
        return _FakeResult(success=True)

    runtime = SubagentRuntime(lambda spec: _FakeLoop(spec, hang))
    with caplog.at_level("ERROR", logger=sr.__name__):
        outcome = runtime.run_parallel(
            [SubagentSpec(goal="g", task_id="slow", timeout_sec=0.05)])[0]

    assert outcome.success is False
    assert "timed out" in outcome.error
    assert "exceeded its" in caplog.text


def test_run_parallel_empty_input() -> None:
    runtime = SubagentRuntime(lambda spec: _FakeLoop(spec, lambda s, g: _FakeResult()))
    assert runtime.run_parallel([]) == []


def test_format_outcomes_and_truncation() -> None:
    assert format_outcomes([]) == "no subagent outcomes"
    outcomes = [
        SubagentOutcome(task_id="a", goal="g", success=True, summary="found\nit", steps=2),
        SubagentOutcome(task_id="b", goal="g", success=False, error="boom", duration_sec=1.2),
    ]
    text = format_outcomes(outcomes)
    assert "[a] OK" in text and "found it" in text
    assert "[b] FAILED" in text and "boom" in text
    long_text = format_outcomes([SubagentOutcome(
        task_id="c", goal="g", success=True, summary="x" * 2000)], max_chars=200)
    assert len(long_text) <= 200
    assert long_text.endswith("... (truncated)")


# ---------------------------------------------------------------------------
# build_specs validation
# ---------------------------------------------------------------------------

def test_build_specs_valid_and_defaults() -> None:
    indexed, errors = build_specs(
        [{"task_id": "a", "goal": " find auth ", "allowed_tools": ["read_file", "search_repo"]},
         {"goal": "other"}],
        root_dir="/repo",
    )
    assert errors == []
    assert [i for i, _ in indexed] == [0, 1]
    spec_a = indexed[0][1]
    assert spec_a.goal == "find auth"
    assert spec_a.root_dir == "/repo"
    assert spec_a.allowed_tools == ["read_file", "search_repo"]
    assert spec_a.allow_write is False
    spec_b = indexed[1][1]
    assert spec_b.allowed_tools == list(READ_ONLY_TOOLS)
    assert "write_file" not in spec_b.allowed_tools
    assert "run_code" not in spec_b.allowed_tools


def test_build_specs_rejects_invalid_entries_individually() -> None:
    raw = [
        "not an object",
        {"task_id": "no-goal"},
        {"goal": "   "},
        {"goal": "w", "allow_write": True},
        {"goal": "w2", "allow_write": "false"},
        {"goal": "r", "allowed_tools": ["write_file"]},
        {"goal": "r2", "allowed_tools": ["made_up_tool"]},
        {"goal": "ok", "task_id": "dup"},
        {"goal": "dup again", "task_id": "dup"},
        {"goal": "steps", "max_steps": True},
        {"goal": "tools", "allowed_tools": []},
    ]
    indexed, errors = build_specs(raw, root_dir="/repo", parent_allow_write=False)
    error_by_index = dict(errors)
    for i in (0, 1, 2, 3, 4, 5, 6, 8, 9, 10):
        assert i in error_by_index, f"index {i} should be rejected"
    assert [i for i, _ in indexed] == [7]
    assert "read-only" in error_by_index[3]
    assert "duplicate task_id" in error_by_index[8]


def test_build_specs_parent_write_enables_write_tools_but_blocks_recursion() -> None:
    indexed, errors = build_specs(
        [{"goal": "edit", "allow_write": True},
         {"goal": "recurse", "allowed_tools": ["spawn_subagents"]}],
        root_dir="/repo",
        parent_allow_write=True,
    )
    assert len(indexed) == 1
    spec = indexed[0][1]
    assert spec.allow_write is True
    assert "patch_file" in spec.allowed_tools
    assert "write_file" in spec.allowed_tools
    assert "spawn_subagents" not in spec.allowed_tools
    assert dict(errors)[1].startswith("tools not permitted")


def test_build_specs_respects_parent_allowed_tools() -> None:
    indexed, errors = build_specs(
        [{"goal": "default"},
         {"goal": "narrow", "allowed_tools": ["read_file"]},
         {"goal": "outside", "allowed_tools": ["list_dir"]}],
        root_dir="/repo",
        parent_allowed_tools=["read_file", "search_repo"],
    )
    assert errors and errors[0][0] == 2
    assert [i for i, _ in indexed] == [0, 1]
    assert indexed[0][1].allowed_tools == ["read_file", "search_repo"]
    assert indexed[1][1].allowed_tools == ["read_file"]


def test_build_specs_non_list_and_clamps() -> None:
    indexed, errors = build_specs({"goal": "x"}, root_dir="/repo")
    assert indexed == []
    assert errors[0][1].startswith("tasks must be a JSON list")

    indexed, errors = build_specs(
        [{"goal": "big", "max_steps": 999, "timeout_sec": 9999}],
        root_dir="/repo", default_max_steps=6, default_timeout_sec=30.0,
    )
    assert errors == []
    spec = indexed[0][1]
    assert spec.max_steps == 6
    assert spec.timeout_sec == 30.0


# ---------------------------------------------------------------------------
# AgentLoop integration
# ---------------------------------------------------------------------------

def _make_workspace(tmp_path: Any) -> str:
    root = str(tmp_path / "repo")
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "app.py"), "w", encoding="utf-8") as fh:
        fh.write("def charge(amount):\n    return amount * 2\n")
    return root


def test_spawn_subagents_tool_runs_children_and_persists(
        tmp_path: Any, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    root = _make_workspace(tmp_path)
    seen_specs: List[SubagentSpec] = []
    child_agents: List[ScriptedAgent] = []

    def factory(spec: SubagentSpec) -> ScriptedAgent:
        seen_specs.append(spec)
        agent = ScriptedAgent([
            _tool_call("read_file", path="app.py"),
            _finish(f"scanned {spec.task_id}"),
        ])
        child_agents.append(agent)
        return agent

    parent = ScriptedAgent([
        _tool_call("spawn_subagents", tasks=[
            {"task_id": "first", "goal": "find charge"},
            {"task_id": "second", "goal": "find callers"},
        ]),
        _finish("used subagents"),
    ])
    sessions = tmp_path / "sessions"
    loop = AgentLoop(
        agent=parent, root_dir=root, max_steps=4,
        enable_subagents=True, subagent_agent_factory=factory,
        subagent_session_dir=str(sessions),
        enable_cognitive_substrate=False, enable_test_time_compute=False,
    )
    result = loop.run("survey the repo")

    assert result.success, result.error
    assert "spawn_subagents" in parent.prompts[0]
    spawn_step = result.steps[0]
    assert spawn_step.action == "spawn_subagents"
    assert "[first] OK" in spawn_step.observation
    assert "[second] OK" in spawn_step.observation
    assert "scanned first" in spawn_step.observation
    assert "scanned second" in spawn_step.observation

    assert [s.task_id for s in seen_specs] == ["first", "second"]
    for spec in seen_specs:
        assert spec.root_dir == root
        assert spec.allow_write is False
        assert "write_file" not in (spec.allowed_tools or [])
        assert "spawn_subagents" not in (spec.allowed_tools or [])
    for child in child_agents:
        assert "spawn_subagents" not in child.prompts[0]
        assert "write_file" not in child.prompts[0]

    saved = json.loads((sessions / "first.json").read_text(encoding="utf-8"))
    assert saved["success"] is True
    assert saved["summary"] == "scanned first"


def test_spawn_subagents_reports_invalid_task_without_blocking_valid(
        tmp_path: Any, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    root = _make_workspace(tmp_path)
    called: List[str] = []

    def factory(spec: SubagentSpec) -> ScriptedAgent:
        called.append(spec.task_id)
        return ScriptedAgent([_tool_call("list_dir", path="."), _finish("ok")])

    loop = AgentLoop(
        agent=ScriptedAgent([]), root_dir=root,
        enable_subagents=True, subagent_agent_factory=factory,
        subagent_session_dir="",
        enable_cognitive_substrate=False, enable_test_time_compute=False,
    )
    output = loop._tool_spawn_subagents(tasks=[
        {"task_id": "valid", "goal": "do a thing"},
        {"task_id": "broken"},
    ])

    assert called == ["valid"]
    assert "[valid] OK" in output
    assert "[invalid-2] FAILED" in output
    assert "goal" in output


def test_spawn_subagents_tool_disabled_by_default(tmp_path: Any) -> None:
    root = _make_workspace(tmp_path)
    parent = ScriptedAgent([_tool_call("list_dir", path="."), _finish("done")])
    loop = AgentLoop(agent=parent, root_dir=root,
                     enable_cognitive_substrate=False, enable_test_time_compute=False)

    assert "BLOCKED" in loop._tool_spawn_subagents(tasks=[{"goal": "x"}])
    res = loop.run("look around")
    assert res.success, res.error
    assert "spawn_subagents" not in parent.prompts[0]


def test_spawn_subagents_bad_args_and_limits(tmp_path: Any, monkeypatch: Any) -> None:
    monkeypatch.setenv("SALEHA_APPROVAL", "off")
    root = _make_workspace(tmp_path)
    loop = AgentLoop(
        agent=ScriptedAgent([]), root_dir=root,
        enable_subagents=True, subagent_max_tasks=1,
        subagent_agent_factory=lambda spec: ScriptedAgent(
            [_tool_call("list_dir", path="."), _finish("ok")]),
        subagent_session_dir="",
        enable_cognitive_substrate=False, enable_test_time_compute=False,
    )

    assert loop._tool_spawn_subagents(tasks=None).startswith("bad args")
    assert loop._tool_spawn_subagents(tasks=[]).startswith("bad args")
    assert loop._tool_spawn_subagents(tasks="{not json").startswith("bad args")
    too_many = loop._tool_spawn_subagents(tasks=[{"goal": "a"}, {"goal": "b"}])
    assert too_many.startswith("ERROR: too many tasks")

    # A single task passed as a bare object is accepted (no list wrapper).
    out = loop._tool_spawn_subagents(tasks={"task_id": "solo", "goal": "look"})
    assert "[solo] OK" in out


def test_spawn_subagents_refuses_write_task_for_read_only_parent(tmp_path: Any) -> None:
    root = _make_workspace(tmp_path)
    loop = AgentLoop(
        agent=ScriptedAgent([]), root_dir=root,
        enable_subagents=True, allow_write=False,
        subagent_agent_factory=lambda spec: ScriptedAgent([_finish("ok")]),
        subagent_session_dir="",
        enable_cognitive_substrate=False, enable_test_time_compute=False,
    )
    output = loop._tool_spawn_subagents(
        tasks=[{"task_id": "edit", "goal": "patch app.py", "allow_write": True}])
    assert "[invalid-1] FAILED" in output
    assert "parent agent is read-only" in output
