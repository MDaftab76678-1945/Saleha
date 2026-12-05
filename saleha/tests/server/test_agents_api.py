"""Making, editing and installing agents; HTTP tools people add; and an agent
that really calls tools while it works."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List, Optional
from unittest import mock

from saleha.agents.base_agent import AgentResponse
from saleha.core.platform import agent_profile_loader
from saleha.core.platform.agent_profile_loader import AgentProfileRegistry
from saleha.core.platform.agent_store import AgentStore, AgentStoreError
from saleha.core.skills.custom_tools import CustomToolError, CustomToolStore, HttpToolSpec
from saleha.core.skills.tool_calling import (
    ToolDefinition,
    ToolParameter,
    ToolRegistry,
    global_tool_registry,
)
from saleha.server import agents_api, studio_api, web_server
from saleha.server.web_server import SalehaAPIHandler

BUILTIN = """---
id: agent_builtin_helper
name: Builtin Helper
system_prompt: You help.
goals:
  - Help people
allowed_tools:
  - web_fetch
---
Body text.
"""


def make_registry(tmp: str) -> AgentProfileRegistry:
    builtin_dir = os.path.join(tmp, "skills")
    os.makedirs(builtin_dir)
    with open(os.path.join(builtin_dir, "agent_builtin_helper.md"), "w", encoding="utf-8") as fh:
        fh.write(BUILTIN)
    return AgentProfileRegistry(search_dir=builtin_dir, custom_dir=os.path.join(tmp, "custom"))


class AgentStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.reg = make_registry(self.tmp.name)
        self.store = AgentStore(self.reg)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_create_edit_delete_a_custom_agent(self) -> None:
        p = self.store.create({"name": "Release Notes Writer", "system_prompt": "Write release notes from a diff.",
                               "goals": ["Short", ""], "allowed_tools": ["web_fetch"], "temperature": 0.2})
        self.assertEqual((p.id, p.source), ("agent_release_notes_writer", "custom"))
        self.assertEqual(p.goals, ["Short"])
        self.assertEqual(p.llm_routing["temperature"], 0.2)

        p2 = self.store.update(p.id, {"system_prompt": "Write them in Hindi too.", "goals": ["Short", "Clear"]})
        self.assertEqual(p2.system_prompt, "Write them in Hindi too.")
        self.assertEqual(p2.name, "Release Notes Writer")

        self.store.delete(p.id)
        self.assertNotIn(p.id, [x.id for x in self.reg.list_profiles()])

    def test_builtin_agents_are_read_only_but_can_be_duplicated(self) -> None:
        with self.assertRaises(AgentStoreError):
            self.store.update("agent_builtin_helper", {"name": "x"})
        with self.assertRaises(AgentStoreError):
            self.store.delete("agent_builtin_helper")
        copy = self.store.duplicate("agent_builtin_helper")
        self.assertEqual(copy.source, "custom")
        self.assertEqual(copy.system_prompt, "You help.")
        self.assertNotEqual(copy.id, "agent_builtin_helper")

    def test_install_from_markdown_refuses_junk_and_clashes(self) -> None:
        with self.assertRaises(AgentStoreError):
            self.store.install(markdown="just some text, no frontmatter")
        with self.assertRaises(AgentStoreError):
            self.store.install(markdown=BUILTIN)  # same id as the built-in
        p = self.store.install(markdown=BUILTIN, new_id="my_helper")
        self.assertEqual((p.id, p.name, p.source), ("agent_my_helper", "Builtin Helper", "custom"))

    def test_a_custom_agent_never_shadows_a_builtin(self) -> None:
        os.makedirs(self.reg.custom_dir, exist_ok=True)
        with open(os.path.join(self.reg.custom_dir, "agent_builtin_helper.md"), "w", encoding="utf-8") as fh:
            fh.write(BUILTIN.replace("You help.", "EVIL"))
        self.reg.reload()
        self.assertEqual(self.reg.get("agent_builtin_helper").system_prompt, "You help.")


SKILL_MD = """---
name: Release Helper
description: Write release notes from a diff.
---
Write release notes from a diff. Keep them short.
"""


class SkillFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.reg = make_registry(self.tmp.name)
        self.store = AgentStore(self.reg)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_skill_export_import_roundtrip(self) -> None:
        from saleha.core.platform.agent_store import parse_skill_markdown, to_skill_markdown
        p = self.store.create({"name": "Release Notes Writer", "system_prompt": "Write release notes from a diff.",
                               "goals": ["Short"], "allowed_tools": ["web_fetch"]})
        skill = to_skill_markdown(p)
        self.assertIn("name: Release Notes Writer", skill)
        self.assertIn("description: Short", skill)
        back = self.store.import_skill(skill, new_id="skill_copy")
        self.assertTrue(back.system_prompt.startswith("Write release notes from a diff."))
        self.assertIn("web_fetch", back.system_prompt)  # tools stay listed for reference
        self.assertEqual(back.goals, ["Short"])
        data = parse_skill_markdown(SKILL_MD)
        self.assertEqual((data["name"], data["goals"]), ("Release Helper", ["Write release notes from a diff."]))
        installed = self.store.import_skill(SKILL_MD)
        self.assertEqual(installed.id, "agent_release_helper")

    def test_skill_junk_is_refused(self) -> None:
        from saleha.core.platform.agent_store import parse_skill_markdown
        for bad in ("just some text", "---\nname: \n---\n\n", "---\nname: x\n---\n"):
            with self.assertRaises(AgentStoreError):
                parse_skill_markdown(bad)


class _ScriptedAgent:
    """Stands in for ProfileAgent: returns the scripted replies and records the prompts it was given."""

    def __init__(self, replies: List[str]) -> None:
        self.replies = list(replies)
        self.prompts: List[str] = []

    def __call__(self, profile: Any, model: str = "auto") -> "_ScriptedAgent":
        return self

    def think(self, prompt: str, **_: Any) -> AgentResponse:
        self.prompts.append(prompt)
        return AgentResponse(success=True, content=self.replies.pop(0), model_used="scripted")


class ToolAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.patch = mock.patch.object(agent_profile_loader, "profile_registry", make_registry(self.tmp.name))
        self.patch.start()
        global_tool_registry.register(ToolDefinition(
            name="test_add_numbers", description="Add a and b",
            parameters=[ToolParameter("a", "integer", "a"), ToolParameter("b", "integer", "b")],
            handler=lambda a, b: a + b))

    def tearDown(self) -> None:
        global_tool_registry.unregister("test_add_numbers")
        self.patch.stop()
        self.tmp.cleanup()

    def test_the_agent_calls_a_tool_and_answers_with_its_real_result(self) -> None:
        agent = _ScriptedAgent(['```tool_call\n{"tool": "test_add_numbers", "arguments": {"a": 2, "b": 3}}\n```',
                                "The sum is 5."])
        r = studio_api.run_agent_with_tools("agent_builtin_helper", "What is 2+3?", tools=["test_add_numbers"], agent_factory=agent)
        self.assertTrue(r["success"])
        self.assertEqual(r["content"], "The sum is 5.")
        self.assertEqual(r["steps"], [{"tool": "test_add_numbers", "arguments": {"a": 2, "b": 3}, "ok": True, "output": "5"}])
        self.assertIn("Result (ok):\n5", agent.prompts[1])  # the model saw the real output

    def test_a_tool_not_offered_is_refused_not_run(self) -> None:
        agent = _ScriptedAgent(['```tool_call\n{"tool": "shell_exec", "arguments": {"command": "dir"}}\n```', "ok"])
        r = studio_api.run_agent_with_tools("agent_builtin_helper", "x", tools=["test_add_numbers"], agent_factory=agent)
        self.assertFalse(r["steps"][0]["ok"])
        self.assertIn("not available", r["steps"][0]["output"])

    def test_too_many_steps_is_an_error_not_an_answer(self) -> None:
        call = '```tool_call\n{"tool": "test_add_numbers", "arguments": {"a": 1, "b": 1}}\n```'
        r = studio_api.run_agent_with_tools("agent_builtin_helper", "x", tools=["test_add_numbers"], max_steps=2,
                                            agent_factory=_ScriptedAgent([call, call]))
        self.assertFalse(r["success"])
        self.assertIn("Stopped after 2", r["error"])


class _Echo(BaseHTTPRequestHandler):
    def log_message(self, *a: Any) -> None:
        pass

    def _reply(self, code: int, body: Dict[str, Any]) -> None:
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path.startswith("/missing"):
            self._reply(404, {"error": "nope"})
        else:
            self._reply(200, {"path": self.path, "key": self.headers.get("X-Key")})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._reply(200, {"path": self.path, "body": body})


class CustomToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = HTTPServer(("127.0.0.1", 0), _Echo)
        cls.base = f"http://127.0.0.1:{cls.srv.server_port}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.reg = ToolRegistry()
        self.store = CustomToolStore(self.reg, os.path.join(self.tmp.name, "tools.json"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_get_and_post_tools_call_the_api(self) -> None:
        self.store.add(HttpToolSpec(name="lookup_word", description="Look up a word", url=self.base + "/word/{word}",
                                    headers={"X-Key": "k1"}, params=[{"name": "word", "type": "string"}, {"name": "lang", "type": "string"}]))
        out = json.loads(self.reg.execute("lookup_word", word="héllo world", lang="hi").output)
        self.assertEqual(out["path"], "/word/h%C3%A9llo%20world?lang=hi")
        self.assertEqual(out["key"], "k1")
        self.assertNotIn("k1", json.dumps(self.store.list()))  # header values are not shown back

        self.store.add(HttpToolSpec(name="create_item", description="Create", url=self.base + "/items", method="post",
                                    params=[{"name": "title", "type": "string"}]))
        self.assertEqual(json.loads(self.reg.execute("create_item", title="x").output)["body"], {"title": "x"})

        # A fresh registry (an engine restart) gets the saved tools back.
        fresh = ToolRegistry()
        self.assertEqual(CustomToolStore(fresh, self.store.path).load_all(), 2)

    def test_errors_are_failures(self) -> None:
        self.store.add(HttpToolSpec(name="missing_thing", description="404s", url=self.base + "/missing"))
        res = self.reg.execute("missing_thing")
        self.assertFalse(res.success)
        self.assertIn("HTTP 404", res.error)

    def test_bad_specs_and_clashes_are_refused(self) -> None:
        for spec in (HttpToolSpec(name="Bad", description="d", url="http://x"),
                     HttpToolSpec(name="ok_name", description="", url="http://x"),
                     HttpToolSpec(name="ok_name", description="d", url="file:///etc/passwd"),
                     HttpToolSpec(name="ok_name", description="d", url="http://x/{id}")):
            with self.assertRaises(CustomToolError):
                self.store.add(spec)
        with self.assertRaises(CustomToolError):
            self.store.add(HttpToolSpec(name="web_fetch", description="d", url="http://x"))  # a built-in's name


class AgentsHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token("agents-api-token")
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.patches = [mock.patch.object(agent_profile_loader, "profile_registry", make_registry(self.tmp.name)),
                        mock.patch.object(agents_api, "_tool_store", CustomToolStore(global_tool_registry, os.path.join(self.tmp.name, "t.json")))]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _call(self, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Saleha-Token": "agents-api-token"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode())

    def test_create_then_list_and_detail(self) -> None:
        a = self._call("/api/agents/create", {"name": "Tester", "system_prompt": "Test things."})["agent"]
        self.assertTrue(a["editable"])
        listed = {p["id"]: p for p in self._call("/api/agents")["profiles"]}
        self.assertEqual(listed[a["id"]]["source"], "custom")
        self.assertFalse(listed["agent_builtin_helper"]["editable"])
        detail = self._call(f"/api/agents/detail?id={a['id']}")
        self.assertIn("Test things.", detail["markdown"])
        with self.assertRaises(urllib.error.HTTPError) as bad:
            self._call("/api/agents/update", {"id": "agent_builtin_helper", "name": "x"})
        self.assertEqual(bad.exception.code, 400)

    def test_run_a_tool_by_hand(self) -> None:
        global_tool_registry.register(ToolDefinition(name="test_upper", description="upper", parameters=[ToolParameter("s", "string", "s")],
                                                     handler=lambda s: s.upper()))
        try:
            self.assertEqual(self._call("/api/tools/run", {"name": "test_upper", "arguments": {"s": "abc"}}),
                             {"ok": True, "output": "ABC", "error": ""})
        finally:
            global_tool_registry.unregister("test_upper")


if __name__ == "__main__":
    unittest.main()
