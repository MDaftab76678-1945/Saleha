"""Live agent runs: tokens stream, runs cancel, tool approvals pause and resume."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import HTTPServer
from typing import Any, Dict, List, Optional
from unittest import mock

from saleha.agents.base_agent import AgentResponse
from saleha.core.platform import agent_profile_loader
from saleha.core.platform.agent_profile_loader import AgentProfileRegistry
from saleha.core.skills.tool_calling import ToolDefinition, ToolParameter, global_tool_registry
from saleha.server import studio_api, web_server
from saleha.server.studio_api import AgentJobs
from saleha.server.web_server import SalehaAPIHandler

BUILTIN = """---
id: agent_builtin_helper
name: Builtin Helper
system_prompt: You help.
goals:
  - Help people
allowed_tools:
  - test_job_add
---
Body text.
"""


def make_registry(tmp: str) -> AgentProfileRegistry:
    builtin_dir = os.path.join(tmp, "skills")
    os.makedirs(builtin_dir)
    with open(os.path.join(builtin_dir, "agent_builtin_helper.md"), "w", encoding="utf-8") as fh:
        fh.write(BUILTIN)
    return AgentProfileRegistry(search_dir=builtin_dir, custom_dir=os.path.join(tmp, "custom"))


class _StreamingAgent:
    """Scripted ProfileAgent: streams each reply through on_token in pieces."""

    def __init__(self, replies: List[str], thinking: str = "") -> None:
        self.replies = list(replies)
        self.thinking = thinking
        self.prompts: List[str] = []

    def __call__(self, profile: Any, model: str = "auto") -> "_StreamingAgent":
        return self

    def think_stream(self, prompt: str, on_token=None, on_thinking=None) -> AgentResponse:
        self.prompts.append(prompt)
        if self.thinking and on_thinking is not None:
            on_thinking(self.thinking)
        text = self.replies.pop(0)
        if on_token is not None:
            for i in range(0, len(text), 3):
                on_token(text[i:i + 3])
        return AgentResponse(success=True, content=text, model_used="scripted")

    def think(self, prompt: str, **_: Any) -> AgentResponse:
        return self.think_stream(prompt)


def _terminal(jobs: AgentJobs, job_id: str, timeout: float = 20.0) -> Dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        snap = jobs.get(job_id)
        if snap is not None and snap["status"] not in ("running", "awaiting_approval"):
            return snap
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} never finished: {jobs.get(job_id)}")


class AgentJobTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.patch = mock.patch.object(agent_profile_loader, "profile_registry", make_registry(self.tmp.name))
        self.patch.start()
        self.jobs = AgentJobs()
        global_tool_registry.register(ToolDefinition(
            name="test_job_add", description="Add a and b",
            parameters=[ToolParameter("a", "integer", "a"), ToolParameter("b", "integer", "b")],
            handler=lambda a, b: a + b))

    def tearDown(self) -> None:
        global_tool_registry.unregister("test_job_add")
        self.patch.stop()
        self.tmp.cleanup()

    def test_plain_run_streams_tokens_then_done(self) -> None:
        job = self.jobs.start("agent_builtin_helper", "Say hi", agent_factory=_StreamingAgent(["hello world"]))
        snap = _terminal(self.jobs, job)
        self.assertEqual(snap["status"], "done")
        tokens = "".join(e["text"] for e in snap["events"] if e["type"] == "token")
        self.assertEqual(tokens, "hello world")
        self.assertEqual((snap["result"]["content"], snap["result"]["success"]), ("hello world", True))

    def test_thinking_arrives_separately_from_answer(self) -> None:
        job = self.jobs.start("agent_builtin_helper", "x", agent_factory=_StreamingAgent(["done"], thinking="hmm"))
        snap = _terminal(self.jobs, job)
        self.assertEqual([e["text"] for e in snap["events"] if e["type"] == "thinking"], ["hmm"])
        self.assertEqual(snap["result"]["thinking"], "hmm")
        self.assertNotIn("hmm", "".join(e["text"] for e in snap["events"] if e["type"] == "token"))

    def test_tool_run_approved_completes(self) -> None:
        call = '```tool_call\n{"tool": "test_job_add", "arguments": {"a": 2, "b": 3}}\n```'
        factory = _StreamingAgent([call, "The sum is 5."])
        job = self.jobs.start("agent_builtin_helper", "Add it", tools=["test_job_add"],
                              require_approval=True, agent_factory=factory)
        deadline = time.time() + 10.0
        while time.time() < deadline and self.jobs.get(job)["status"] != "awaiting_approval":
            time.sleep(0.05)
        self.assertEqual(self.jobs.get(job)["status"], "awaiting_approval")
        self.assertEqual(self.jobs.approve(job, True), "awaiting_approval")
        snap = _terminal(self.jobs, job)
        self.assertEqual(snap["status"], "done")
        self.assertEqual(snap["result"]["steps"],
                         [{"tool": "test_job_add", "arguments": {"a": 2, "b": 3}, "ok": True, "output": "5"}])
        self.assertEqual(snap["result"]["content"], "The sum is 5.")

    def test_tool_run_denied_records_refusal(self) -> None:
        call = '```tool_call\n{"tool": "test_job_add", "arguments": {"a": 1, "b": 1}}\n```'
        factory = _StreamingAgent([call, "No tools, fine."])
        job = self.jobs.start("agent_builtin_helper", "x", tools=["test_job_add"],
                              require_approval=True, agent_factory=factory)
        deadline = time.time() + 10.0
        while time.time() < deadline and self.jobs.get(job)["status"] != "awaiting_approval":
            time.sleep(0.05)
        self.jobs.approve(job, False)
        snap = _terminal(self.jobs, job)
        self.assertTrue(snap["result"]["success"])
        self.assertIn("said no", snap["result"]["steps"][0]["output"])

    def test_cancel_while_waiting_stops_the_run(self) -> None:
        call = '```tool_call\n{"tool": "test_job_add", "arguments": {"a": 1, "b": 1}}\n```'
        job = self.jobs.start("agent_builtin_helper", "x", tools=["test_job_add"],
                              require_approval=True, agent_factory=_StreamingAgent([call, "late"]))
        deadline = time.time() + 10.0
        while time.time() < deadline and self.jobs.get(job)["status"] != "awaiting_approval":
            time.sleep(0.05)
        self.assertTrue(self.jobs.cancel(job))
        snap = _terminal(self.jobs, job)
        self.assertEqual(snap["status"], "cancelled")
        self.assertFalse(self.jobs.cancel(job))  # already over: nothing to stop

    def test_goal_mode_wraps_up_instead_of_giving_up(self) -> None:
        call = '```tool_call\n{"tool": "test_job_add", "arguments": {"a": 1, "b": 1}}\n```'
        job = self.jobs.start("agent_builtin_helper", "x", tools=["test_job_add"], max_steps=1,
                              goal=True, agent_factory=_StreamingAgent([call, "wrapped up"]))
        snap = _terminal(self.jobs, job)
        self.assertEqual((snap["result"]["success"], snap["result"]["content"]), (True, "wrapped up"))

    def test_computer_mode_offers_desktop_tools(self) -> None:
        job = self.jobs.start("agent_builtin_helper", "x", computer=True,
                              agent_factory=_StreamingAgent(["ok"]))
        snap = _terminal(self.jobs, job)
        for name in ("computer_windows", "computer_click", "computer_type"):
            self.assertIn(name, snap["result"]["tools_offered"])
        job2 = self.jobs.start("agent_builtin_helper", "x", agent_factory=_StreamingAgent(["ok"]))
        snap2 = _terminal(self.jobs, job2)
        self.assertNotIn("computer_click", snap2["result"]["tools_offered"])

    def test_tool_search_trims_big_pools_by_task(self) -> None:
        from saleha.server import studio_api as api
        for i in range(25):
            global_tool_registry.register(ToolDefinition(
                name=f"test_noise_{i:02d}", description=f"unrelated filler tool {i}",
                parameters=[], handler=lambda: "x"))
        try:
            profile = agent_profile_loader.profile_registry.list_profiles()[0]
            many = api.available_tools_for(profile, None, task="add two numbers together")
            self.assertLessEqual(len(many), api.TOOL_SEARCH_LIMIT)
            self.assertIn("test_job_add", many)  # task words match its description
            named = api.available_tools_for(profile, ["test_noise_00", "test_noise_01"], task="x")
            self.assertEqual(named, ["test_noise_00", "test_noise_01"])  # named kept whole
        finally:
            for i in range(25):
                global_tool_registry.unregister(f"test_noise_{i:02d}")

    def test_long_runs_compact_old_tool_outputs(self) -> None:
        global_tool_registry.register(ToolDefinition(
            name="test_big", description="Returns a big blob",
            parameters=[], handler=lambda: "X" * 6000))
        try:
            call = '```tool_call\n{"tool": "test_big", "arguments": {}}\n```'
            factory = _StreamingAgent([call, call, call, call, "all done"])
            job = self.jobs.start("agent_builtin_helper", "x", tools=["test_big"],
                                  agent_factory=factory)
            snap = _terminal(self.jobs, job)
            self.assertEqual(snap["status"], "done")
            self.assertEqual(snap["result"]["content"], "all done")
            # The 4th model call already sees stubs instead of full blobs.
            self.assertLess(len(factory.prompts[3]), 12000)
            self.assertIn("compacted", factory.prompts[3])
            self.assertTrue(any(e["type"] == "compacted" and e["removed_chars"] > 3000
                                for e in snap["events"]))
            self.assertGreater(snap["result"]["compacted_chars"], 3000)
            # Full outputs are still in the recorded steps, only the prompt was cut.
            self.assertEqual(len(snap["result"]["steps"][0]["output"]), 4000)  # capped, not lost
        finally:
            global_tool_registry.unregister("test_big")

    def test_plan_mode_approves_before_running(self) -> None:
        factory = _StreamingAgent(["1. Read files\n2. Write code", "done it"])
        job = self.jobs.start("agent_builtin_helper", "build x", plan=True, agent_factory=factory)
        deadline = time.time() + 10.0
        while time.time() < deadline and self.jobs.get(job)["status"] != "awaiting_approval":
            time.sleep(0.05)
        snap = self.jobs.get(job)
        self.assertEqual(snap["status"], "awaiting_approval")
        kinds = [e["type"] for e in snap["events"]]
        self.assertIn("plan", kinds)
        self.assertIn("plan_token", kinds)
        # Nothing ran yet: no steps, no final answer.
        self.assertEqual(snap["result"], None)
        self.jobs.approve(job, True)
        done = _terminal(self.jobs, job)
        self.assertEqual(done["status"], "done")
        self.assertEqual(done["result"]["content"], "done it")
        # The approved plan steers the run.
        self.assertIn("Approved plan", factory.prompts[1])

    def test_plan_denied_stops(self) -> None:
        factory = _StreamingAgent(["1. Do things"])
        job = self.jobs.start("agent_builtin_helper", "x", plan=True, agent_factory=factory)
        deadline = time.time() + 10.0
        while time.time() < deadline and self.jobs.get(job)["status"] != "awaiting_approval":
            time.sleep(0.05)
        self.jobs.approve(job, False)
        snap = _terminal(self.jobs, job)
        self.assertEqual(snap["status"], "error")
        self.assertIn("not approved", snap["error"])

    def test_plain_chat_skips_the_tool_loop(self) -> None:
        # No tools offered (unknown profile tools are filtered out): the model
        # answers directly instead of misfiring tool calls.
        factory = _StreamingAgent(["hello!"])
        with mock.patch("saleha.server.studio_api.available_tools_for", return_value=[]):
            job = self.jobs.start("agent_builtin_helper", "hy", agent_factory=factory)
            snap = _terminal(self.jobs, job)
        self.assertEqual((snap["status"], snap["result"]["content"]), ("done", "hello!"))
        self.assertNotIn("Tools you can use", factory.prompts[0])
        self.assertEqual(snap["result"]["steps"], [])

    def test_thinking_only_in_thinking_mode(self) -> None:
        seen: list = []

        class _ThinkAware(_StreamingAgent):
            def think_stream(self, prompt: str, on_token=None, on_thinking=None, think: bool = False):  # type: ignore[override]
                seen.append(think)
                return super().think_stream(prompt, on_token, on_thinking)

        job = self.jobs.start("agent_builtin_helper", "x", agent_factory=_ThinkAware(["ok"]))
        _terminal(self.jobs, job)
        self.assertEqual(seen, [False])
        seen.clear()
        job = self.jobs.start("agent_builtin_helper", "x", effort="high", agent_factory=_ThinkAware(["ok"]))
        _terminal(self.jobs, job)
        self.assertEqual(seen, [True])

    def test_bad_requests_fail_fast(self) -> None:
        with self.assertRaises(ValueError):
            self.jobs.start("agent_builtin_helper", "   ")
        with self.assertRaises(LookupError):
            self.jobs.start("agent_nope", "x")
        with self.assertRaises(LookupError):
            self.jobs.approve("nope", True)
        self.assertIsNone(self.jobs.get("nope"))
        self.assertIsNone(self.jobs.wait_events("nope", -1, timeout=1.0))


class FakeJobs:
    """Stands in for AgentJobs to test only the HTTP routes, never a model."""

    def __init__(self) -> None:
        self.calls: List[Any] = []

    def start(self, *args: Any) -> str:
        self.calls.append(("start", args))
        if args[0] == "agent_nope":
            raise LookupError("no agent named 'agent_nope'")
        if not args[1].strip():
            raise ValueError("task is empty")
        return "job1"

    def cancel(self, job_id: str) -> bool:
        self.calls.append(("cancel", job_id))
        return job_id == "job1"

    def approve(self, job_id: str, approved: bool, for_all: bool = False) -> str:
        self.calls.append(("approve", job_id, approved, for_all))
        if job_id != "job1":
            raise LookupError("no job 'nope'")
        return "running"

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        if job_id != "job1":
            return None
        return {"id": "job1", "status": "done",
                "events": [{"i": 0, "t": 0.1, "type": "token", "text": "o"},
                           {"i": 1, "t": 0.2, "type": "done", "result": {"content": "ok"}}],
                "result": {"content": "ok"},
                "error": "", "started": 0, "finished": 1, "seconds": 1.0}

    def wait_events(self, job_id: str, after: int, timeout: float = 25.0) -> Optional[List[Dict[str, Any]]]:
        if job_id != "job1":
            return None
        return [{"i": 0, "t": 0.1, "type": "token", "text": "o"},
                {"i": 1, "t": 0.2, "type": "done", "result": {"content": "ok"}}][after + 1:]


class AgentJobHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token("jobs-token")
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        self.fake = FakeJobs()
        self.patch = mock.patch.object(studio_api, "agent_jobs", self.fake)
        self.patch.start()

    def tearDown(self) -> None:
        self.patch.stop()

    def _post(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Saleha-Token": "jobs-token"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode())

    def _code(self, path: str, body: Optional[Dict[str, Any]] = None) -> int:
        try:
            if body is None:
                urllib.request.urlopen(urllib.request.Request(
                    self.base + path, headers={"X-Saleha-Token": "jobs-token"}), timeout=20).read()
            else:
                self._post(path, body)
            return 200
        except Exception as err:  # HTTPError carries .code
            return int(getattr(err, "code", 0))

    def test_start_cancel_approve_routes(self) -> None:
        self.assertEqual(self._post("/api/agents/start", {"agent": "a", "task": "t"}), {"job": "job1"})
        self.assertEqual(self._code("/api/agents/start", {"agent": "agent_nope", "task": "t"}), 404)
        self.assertEqual(self._code("/api/agents/start", {"agent": "a", "task": "  "}), 400)
        self.assertEqual(self._post("/api/agents/cancel", {"job": "job1"}), {"cancelled": True})
        self.assertEqual(self._post("/api/agents/cancel", {"job": "nope"}), {"cancelled": False})
        self.assertEqual(self._post("/api/agents/approve", {"job": "job1", "approved": True}), {"status": "running"})
        self.assertEqual(self._code("/api/agents/approve", {"job": "nope", "approved": True}), 404)
        req = urllib.request.Request(self.base + "/api/agents/job/job1", headers={"X-Saleha-Token": "jobs-token"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            full = json.loads(resp.read().decode())
            self.assertEqual(full["id"], "job1")
            self.assertEqual(len(full["events"]), 2)
        req = urllib.request.Request(self.base + "/api/agents/job/job1?after=0", headers={"X-Saleha-Token": "jobs-token"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            self.assertEqual([e["type"] for e in json.loads(resp.read().decode())["events"]], ["done"])
        req = urllib.request.Request(self.base + "/api/agents/job/nope", headers={"X-Saleha-Token": "jobs-token"})
        try:
            urllib.request.urlopen(req, timeout=20)
            self.fail("expected 404")
        except Exception as err:
            self.assertEqual(getattr(err, "code", 0), 404)

    def test_stream_endpoint_sends_events(self) -> None:
        req = urllib.request.Request(self.base + "/api/agents/stream?id=job1",
                                     headers={"X-Saleha-Token": "jobs-token"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
            raw = resp.read().decode("utf-8")
        events = [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data:")]
        self.assertEqual([e["type"] for e in events], ["token", "done"])
        self.assertEqual(events[0]["text"], "o")


if __name__ == "__main__":
    unittest.main()
