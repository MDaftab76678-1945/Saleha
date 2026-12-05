"""Unit tests for SalehaMCPServer omni-tools and JSON-RPC dispatch."""

import json
import os
import tempfile
import unittest

from saleha.core.platform.mcp_runtime import MCPManager
from saleha.core.platform.mcp_server import SalehaMCPServer
from saleha.core.skills.tool_calling import global_tool_registry


class TestSalehaMCPServerOmniTools(unittest.TestCase):
    def setUp(self) -> None:
        self.server = SalehaMCPServer()

    def test_list_tools_includes_omni_tools(self) -> None:
        tools = self.server.list_tools()
        names = {t["name"] for t in tools}
        expected = {
            "validate_ast_code",
            "run_container_sandbox",
            "score_code_rlif",
            "synthesize_notebook",
            "execute_swarm_dag",
            "generate_image",
            "silicon_synthesize",
            "planetary_orbit",
            "planetary_route",
            "harness_evolve",
        }
        for exp in expected:
            self.assertIn(exp, names)

    def test_call_tool_generate_image(self) -> None:
        res = self.server.call_tool("generate_image", {"prompt": "Neural network graph", "width": 128, "height": 128})
        self.assertFalse(res.get("isError"))
        text = res["content"][0]["text"]
        self.assertIn("Image generated successfully", text)

    def test_call_tool_silicon_synthesize(self) -> None:
        res = self.server.call_tool("silicon_synthesize", {"spec": "8-bit adder", "target_freq_mhz": 200.0, "bit_width": 8})
        self.assertFalse(res.get("isError"))
        text = res["content"][0]["text"]
        self.assertIn("synthesized successfully", text)

    def test_call_tool_planetary_orbit(self) -> None:
        res = self.server.call_tool("planetary_orbit", {"body": "earth", "altitude_km": 400.0})
        self.assertFalse(res.get("isError"))
        text = res["content"][0]["text"]
        self.assertIn("orbital velocity", text)

    def test_call_tool_planetary_route(self) -> None:
        res = self.server.call_tool(
            "planetary_route",
            {"lat1": 28.6139, "lon1": 77.2090, "lat2": 19.0760, "lon2": 72.8777, "body": "earth"},
        )
        self.assertFalse(res.get("isError"))
        text = res["content"][0]["text"]
        self.assertIn("surface distance", text)

    def test_call_tool_harness_evolve(self) -> None:
        res = self.server.call_tool("harness_evolve", {"cycles": 1})
        self.assertFalse(res.get("isError"))
        text = res["content"][0]["text"]
        self.assertIn("Cycle 1:", text)

    def test_jsonrpc_tools_call(self) -> None:
        req = {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {"name": "planetary_orbit", "arguments": {"body": "mars", "altitude_km": 250.0}},
        }
        resp = self.server.handle_jsonrpc_request(req)
        self.assertEqual(resp["id"], 99)
        self.assertFalse(resp["result"]["isError"])
        self.assertIn("mars", resp["result"]["content"][0]["text"].lower())


class TestMCPManagerWorkspaceLoading(unittest.TestCase):
    def test_load_from_mcp_config_dict(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = os.path.join(td, "mcp_servers.json")
            mgr = MCPManager(config_path=cfg_path)
            # Create a workspace mcp_config.json in the current working directory or mock
            curr_dir = os.getcwd()
            ws_cfg_path = os.path.join(td, "mcp_config.json")
            with open(ws_cfg_path, "w", encoding="utf-8") as f:
                json.dump({
                    "mcpServers": {
                        "community_tool": {
                            "command": "python",
                            "args": ["-c", "print(1)"],
                            "env": {"TEST_VAR": "1"}
                        }
                    }
                }, f)
            # Temporarily point candidate check to test dir
            orig_isfile = os.path.isfile
            def mock_isfile(p: str) -> bool:
                if p == "mcp_config.json":
                    return True
                return orig_isfile(p)

            orig_open = open
            def mock_open(file, *args, **kwargs):
                if file == "mcp_config.json":
                    return orig_open(ws_cfg_path, *args, **kwargs)
                return orig_open(file, *args, **kwargs)

            import unittest.mock as mock
            with mock.patch("os.path.isfile", side_effect=mock_isfile), mock.patch("builtins.open", side_effect=mock_open), mock.patch("saleha.core.platform.mcp_runtime.DEFAULT_CONFIG_PATH", cfg_path):
                servers = mgr._load()
                self.assertIn("community_tool", servers)
                self.assertEqual(servers["community_tool"].command, "python")
                self.assertEqual(servers["community_tool"].args, ["-c", "print(1)"])

    def test_mount_omni_tools(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = os.path.join(td, "mcp_servers.json")
            mgr = MCPManager(config_path=cfg_path)
            mgr.mount_omni_tools()
            tool_names = [t.name for t in global_tool_registry.list_tools()]
            self.assertIn("generate_image", tool_names)
            self.assertIn("silicon_synthesize", tool_names)
            self.assertIn("planetary_orbit", tool_names)


if __name__ == "__main__":
    unittest.main()
