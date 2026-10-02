"""MCP over HTTP: an admin adds and starts a real (fixture) MCP server, anyone
signed in can call its tools, and a member cannot change servers."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from typing import Any, Dict, Optional
from unittest import mock

from saleha.core.platform import user_store as user_store_module
from saleha.core.platform.mcp_runtime import MCPManager
from saleha.core.platform.user_store import UserStore
from saleha.server import mcp_api, web_server
from saleha.server.web_server import SalehaAPIHandler

FIXTURE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "mini_mcp_server.py")
LAUNCH = "mcp-api-test-token"
PASSWORD = "correct-horse-battery"


class McpApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token(LAUNCH)
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.mgr = MCPManager(os.path.join(self.tmp.name, "mcp.json"))
        store = UserStore(os.path.join(self.tmp.name, "u.json"), os.path.join(self.tmp.name, "s.json"))
        store.create_user("member", PASSWORD)
        self.patches = [mock.patch.object(mcp_api, "mcp_manager", self.mgr), mock.patch.object(user_store_module, "user_store", store)]
        for p in self.patches:
            p.start()
        self.member = store.authenticate("member", PASSWORD).token

    def tearDown(self) -> None:
        self.mgr.stop_all()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _call(self, path: str, body: Optional[Dict[str, Any]] = None, token: str = LAUNCH) -> Dict[str, Any]:
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Saleha-Token": token})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _code(self, path: str, body: Optional[Dict[str, Any]] = None, token: str = LAUNCH) -> int:
        try:
            self._call(path, body, token)
            return 200
        except urllib.error.HTTPError as err:
            return err.code

    def test_add_start_call_stop_remove(self) -> None:
        added = self._call("/api/mcp/add", {"name": "mini", "transport": "stdio", "command": sys.executable,
                                            "args": ["-u", FIXTURE], "start": True})["server"]
        self.assertTrue(added["running"])
        self.assertEqual([t["name"] for t in added["tools"]], ["add", "echo", "boom"])

        called = self._call("/api/mcp/call", {"name": "mini", "tool": "add", "arguments": {"a": 40, "b": 2}}, token=self.member)
        self.assertEqual((called["text"], called["is_error"]), ("42", False))
        boom = self._call("/api/mcp/call", {"name": "mini", "tool": "boom", "arguments": {}})
        self.assertTrue(boom["is_error"])

        # The engine's tool list now has the server's tools.
        names = [t["name"] for t in self._call("/api/tools")["tools"]]
        self.assertIn("mcp__mini__add", names)

        self.assertEqual(self._code("/api/mcp/stop", {"name": "mini"}, token=self.member), 403)
        self.assertTrue(self._call("/api/mcp/stop", {"name": "mini"})["stopped"])
        self.assertEqual(self._code("/api/mcp/call", {"name": "mini", "tool": "add", "arguments": {"a": 1, "b": 1}}), 400)
        self._call("/api/mcp/remove", {"name": "mini"})
        self.assertEqual(self._call("/api/mcp/installed")["servers"], [])

    def test_a_member_cannot_add_servers(self) -> None:
        self.assertEqual(self._code("/api/mcp/add", {"name": "x", "command": "calc.exe"}, token=self.member), 403)

    def test_a_server_that_fails_to_start_reports_why(self) -> None:
        body = {"name": "broken", "command": sys.executable, "args": ["-c", "import sys; sys.stderr.write('bad config\\n'); sys.exit(2)"], "start": True}
        req = urllib.request.Request(self.base + "/api/mcp/add", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Saleha-Token": LAUNCH})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=30)
        data = json.loads(ctx.exception.read().decode())
        self.assertFalse(data["server"]["running"])
        self.assertIn("exited", data["error"])


if __name__ == "__main__":
    unittest.main()
