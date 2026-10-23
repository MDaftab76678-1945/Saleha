"""The MCP client talks to real servers: a stdio child process and a
Streamable-HTTP endpoint (JSON and event-stream replies)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from saleha.core.platform.mcp_runtime import (
    MCPError,
    MCPManager,
    MCPSession,
    ServerConfig,
    result_text,
)
from saleha.core.skills.tool_calling import global_tool_registry

FIXTURE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "mini_mcp_server.py")


def stdio_cfg(name: str = "mini") -> ServerConfig:
    return ServerConfig(name=name, transport="stdio", command=sys.executable, args=["-u", FIXTURE])


class StdioSessionTests(unittest.TestCase):
    def test_handshake_tools_and_calls(self) -> None:
        s = MCPSession(stdio_cfg())
        try:
            self.assertEqual(s.server_info["name"], "mini")
            self.assertEqual([t["name"] for t in s.tools], ["add", "echo", "boom"])
            self.assertEqual(result_text(s.call_tool("add", {"a": 2, "b": 40})), "42")
            self.assertEqual(result_text(s.call_tool("echo", {"text": "héllo"})), "héllo")
            boom = s.call_tool("boom", {})
            self.assertTrue(boom["isError"])
            with self.assertRaises(MCPError) as unknown:
                s.call_tool("nope", {})
            self.assertIn("unknown tool", str(unknown.exception))
        finally:
            s.close()
        self.assertFalse(s.conn.alive())

    def test_a_command_that_is_not_mcp_fails_with_its_output(self) -> None:
        cfg = ServerConfig(name="bad", transport="stdio", command=sys.executable, args=["-c", "import sys; sys.stderr.write('boom at start\\n'); sys.exit(3)"])
        with self.assertRaises(MCPError) as ctx:
            MCPSession(cfg)
        self.assertIn("exited", str(ctx.exception))

    def test_missing_command_is_reported(self) -> None:
        with self.assertRaises(MCPError):
            MCPSession(ServerConfig(name="x", transport="stdio", command="definitely-not-a-real-command-xyz"))


class _HttpMcp(BaseHTTPRequestHandler):
    use_sse = False

    def log_message(self, *args) -> None:  # keep test output clean
        pass

    def do_POST(self) -> None:
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "id" not in msg:
            self.send_response(202)
            self.end_headers()
            return
        if msg["method"] == "initialize":
            result = {"protocolVersion": msg["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "http-mini"}}
        elif msg["method"] == "tools/list":
            assert self.headers.get("Mcp-Session-Id") == "sess-1", "session id not sent back"
            result = {"tools": [{"name": "ping", "description": "pong", "inputSchema": {"type": "object", "properties": {}}}]}
        else:
            result = {"content": [{"type": "text", "text": "pong"}]}
        body = json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result})
        if self.use_sse:
            payload = f"event: message\ndata: {body}\n\n".encode()
            ctype = "text/event-stream"
        else:
            payload = body.encode()
            ctype = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        if msg["method"] == "initialize":
            self.send_header("Mcp-Session-Id", "sess-1")
        self.end_headers()
        self.wfile.write(payload)

    def do_DELETE(self) -> None:
        self.send_response(204)
        self.end_headers()


class _SseMcp(_HttpMcp):
    use_sse = True


class HttpSessionTests(unittest.TestCase):
    def _run(self, handler: type) -> None:
        server = HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            s = MCPSession(ServerConfig(name="h", transport="http", url=f"http://127.0.0.1:{server.server_port}/mcp"))
            self.assertEqual(s.server_info["name"], "http-mini")
            self.assertEqual([t["name"] for t in s.tools], ["ping"])
            self.assertEqual(result_text(s.call_tool("ping", {})), "pong")
            s.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_json_replies(self) -> None:
        self._run(_HttpMcp)

    def test_event_stream_replies(self) -> None:
        self._run(_SseMcp)


class ManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.mgr = MCPManager(os.path.join(self.tmp.name, "mcp.json"))

    def tearDown(self) -> None:
        self.mgr.stop_all()
        self.tmp.cleanup()

    def test_add_start_registers_tools_and_stop_removes_them(self) -> None:
        self.mgr.add(stdio_cfg("mini"))
        with self.assertRaises(MCPError):
            self.mgr.add(stdio_cfg("mini"))  # duplicate name
        self.mgr.start("mini")
        status = self.mgr.status()[0]
        self.assertTrue(status["running"])
        self.assertEqual(len(status["tools"]), 3)

        res = global_tool_registry.execute("mcp__mini__add", a=1, b=2)
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.output, "3")
        failed = global_tool_registry.execute("mcp__mini__boom")
        self.assertFalse(failed.success)
        self.assertIn("it broke", failed.error)

        self.assertTrue(self.mgr.stop("mini"))
        self.assertIsNone(global_tool_registry.get("mcp__mini__add"))
        self.assertFalse(self.mgr.status()[0]["running"])

    def test_a_failed_start_is_reported_not_shown_as_running(self) -> None:
        self.mgr.add(ServerConfig(name="broken", transport="stdio", command=sys.executable, args=["-c", "pass"]))
        with self.assertRaises(MCPError):
            self.mgr.start("broken")
        st = self.mgr.status()[0]
        self.assertFalse(st["running"])
        self.assertTrue(st["error"])

    def test_bad_configs_are_refused(self) -> None:
        for cfg in (ServerConfig(name="Bad Name", command="x"), ServerConfig(name="ok", transport="stdio"),
                    ServerConfig(name="ok", transport="http", url="ftp://x"), ServerConfig(name="ok", transport="carrier-pigeon", command="x")):
            with self.assertRaises(MCPError):
                self.mgr.add(cfg)

    def test_secrets_are_masked_in_status(self) -> None:
        cfg = stdio_cfg("mini")
        cfg.env = {"API_TOKEN": "s3cret-value"}
        self.mgr.add(cfg)
        self.assertNotIn("s3cret-value", json.dumps(self.mgr.status()))

    def test_remove_forgets_the_server(self) -> None:
        self.mgr.add(stdio_cfg("mini"))
        self.mgr.remove("mini")
        self.assertEqual(self.mgr.status(), [])

    def test_update_reinstalls_a_registry_server_at_latest(self) -> None:
        from unittest import mock
        cfg = stdio_cfg("mini")
        cfg.source = "registry:io.github.example/files-server"
        cfg.registry_version = "1.0.0"
        cfg.registry_option = 0
        cfg.registry_values = {"FILES_TOKEN": "t0k"}
        self.mgr.add(cfg)
        with self.assertRaises(MCPError):
            self.mgr.update("mini-custom")  # unknown name
        hand = stdio_cfg("hand")
        self.mgr.add(hand)
        with self.assertRaises(MCPError):
            self.mgr.update("hand")  # custom servers update by hand
        entry = {"name": "io.github.example/files-server", "version": "1.2.0", "description": "Files"}
        new_cfg = stdio_cfg("mini")
        with mock.patch("saleha.core.platform.mcp_registry.latest", return_value=None), \
                self.assertRaises(MCPError):
            self.mgr.update("mini")  # registry unreachable
        with mock.patch("saleha.core.platform.mcp_registry.latest", return_value=entry), \
                mock.patch("saleha.core.platform.mcp_registry.build_config", return_value=new_cfg) as build:
            self.mgr.update("mini")
        build.assert_called_once_with(entry, 0, "mini", {"FILES_TOKEN": "t0k"})
        stored = next(s for s in self.mgr.status() if s["name"] == "mini")
        self.assertEqual((stored["registry_version"], stored["source"]),
                         ("1.2.0", "registry:io.github.example/files-server"))
        self.assertNotIn("t0k", json.dumps(self.mgr.status()))  # answers stay masked


class AutoStartTests(unittest.TestCase):
    """SALEHA_MCP_AUTOSTART: opt-in, once per process, honest about failures."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.mgr = MCPManager(os.path.join(self.tmp.name, "mcp.json"))
        self._old_env = os.environ.pop("SALEHA_MCP_AUTOSTART", None)

    def tearDown(self) -> None:
        self.mgr.stop_all()
        if self._old_env is None:
            os.environ.pop("SALEHA_MCP_AUTOSTART", None)
        else:
            os.environ["SALEHA_MCP_AUTOSTART"] = self._old_env
        self.tmp.cleanup()

    def test_unset_variable_starts_nothing(self) -> None:
        self.mgr.add(stdio_cfg("mini"))
        self.assertEqual(self.mgr.start_auto(), [])
        rows = {s["name"]: s for s in self.mgr.status()}
        self.assertFalse(rows["mini"]["running"])
        self.assertIsNone(self.mgr._sessions.get("mini"))

    def test_named_server_starts_and_registers_tools(self) -> None:
        self.mgr.add(stdio_cfg("mini"))
        os.environ["SALEHA_MCP_AUTOSTART"] = "mini"
        self.assertEqual(self.mgr.start_auto(), ["mini"])
        rows = {s["name"]: s for s in self.mgr.status()}
        self.assertTrue(rows["mini"]["running"])
        self.assertIsNotNone(global_tool_registry.get("mcp__mini__add"))
        # A second call must not restart the process; it reports the truth.
        sess = self.mgr.session("mini")
        self.assertEqual(self.mgr.start_auto(), ["mini"])
        self.assertIs(self.mgr.session("mini"), sess)

    def test_unknown_name_is_a_visible_error_not_a_silent_noop(self) -> None:
        self.mgr.add(stdio_cfg("mini"))
        os.environ["SALEHA_MCP_AUTOSTART"] = "ghost"
        self.assertEqual(self.mgr.start_auto(), [])
        rows = {s["name"]: s for s in self.mgr.status()}
        self.assertIn("ghost", rows)
        self.assertFalse(rows["ghost"]["running"])
        self.assertIn("not in the config", rows["ghost"]["error"])

    def test_failed_start_keeps_its_error_and_does_not_raise(self) -> None:
        self.mgr.add(ServerConfig(name="broken", transport="stdio",
                                  command=sys.executable, args=["-c", "pass"]))
        os.environ["SALEHA_MCP_AUTOSTART"] = "broken"
        self.assertEqual(self.mgr.start_auto(), [])
        rows = {s["name"]: s for s in self.mgr.status()}
        self.assertFalse(rows["broken"]["running"])
        self.assertTrue(rows["broken"]["error"])

    def test_agent_loop_construction_calls_start_auto(self) -> None:
        from unittest import mock

        from saleha.core.loop.agentic_loop import AgentLoop

        with mock.patch("saleha.core.platform.mcp_runtime.mcp_manager") as mgr:
            AgentLoop(agent=mock.Mock(), root_dir=self.tmp.name,
                      enable_cognitive_substrate=False, enable_snn_encoding=False)
        mgr.start_auto.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
