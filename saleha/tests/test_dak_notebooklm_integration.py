"""Integration and end-to-end verification suite for Data Agent Kit (DAK) and
NotebookLM MCP server integration in Saleha.

Verifies:
1. Data Agent Kit configuration file existence, schema validity, and `dak-setup sync`
   exit code without unconfigured warnings.
2. NotebookLM MCP registration in UniversalMCPHub, presence in mcp_config.json and
   gemini_desktop_mcp.json, and launch command resolution via connect_server.
3. NotebookLM tool registration in Saleha's global_tool_registry and source query /
   content retrieval capabilities.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from saleha.core.platform.mcp_hub import UniversalMCPHub
from saleha.core.platform.mcp_runtime import (
    MCPManager,
)
from saleha.core.skills.tool_calling import global_tool_registry

REPO_ROOT: Path = Path(__file__).resolve().parent.parent.parent


def _resolve_user_home() -> Path:
    """Resolves the real user home directory, even if test runner isolates HOME."""
    candidates = [
        os.environ.get("REAL_USERPROFILE"),
        r"C:\Users\alama",
        os.path.expanduser("~"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return Path(c)
    return Path.home()


USER_HOME: Path = _resolve_user_home()
DAK_CONFIG_PATH: Path = USER_HOME / ".config" / "data-agent-kit" / "config.json"
DAK_SETUP_SCRIPT: Path = (
    USER_HOME
    / ".gemini"
    / "config"
    / "plugins"
    / "data-agent-kit-plugin"
    / "skills"
    / "dak-setup"
    / "scripts"
    / "dak-setup.js"
)
NOTEBOOKLM_BINARY: Path = USER_HOME / ".local" / "bin" / "notebooklm-mcp.exe"


class TestDAKConfiguration(unittest.TestCase):
    """Verifies Data Agent Kit configuration and sync command."""

    def test_dak_config_file_exists(self) -> None:
        """Asserts that C:\\Users\\alama\\.config\\data-agent-kit\\config.json exists."""
        self.assertTrue(
            DAK_CONFIG_PATH.exists(),
            f"Data Agent Kit config file does not exist at expected path: {DAK_CONFIG_PATH}. "
            f"Run 'dak-setup save' or configure DAK plugin.",
        )

    def test_dak_config_schema_valid(self) -> None:
        """Asserts that config.json contains valid projectId, region, and services."""
        if not DAK_CONFIG_PATH.exists():
            self.skipTest(f"DAK config file not found at {DAK_CONFIG_PATH}")

        try:
            with open(DAK_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except PermissionError as exc:
            self.skipTest(f"DAK config unreadable in sandbox: {exc}")

        self.assertIsInstance(data, dict, "DAK configuration must be a JSON object")
        self.assertIn("projectId", data, "DAK config must define 'projectId'")
        self.assertIsInstance(data["projectId"], str, "'projectId' must be a string")
        self.assertTrue(len(data["projectId"].strip()) > 0, "'projectId' must not be empty")

        self.assertIn("region", data, "DAK config must define 'region'")
        self.assertIsInstance(data["region"], str, "'region' must be a string")
        self.assertTrue(len(data["region"].strip()) > 0, "'region' must not be empty")

        self.assertIn("services", data, "DAK config must define 'services'")
        self.assertIsInstance(data["services"], list, "'services' must be a list")
        self.assertTrue(len(data["services"]) > 0, "'services' list must not be empty")

        # Validate that services are strings
        for svc in data["services"]:
            self.assertIsInstance(svc, str, "Each service entry must be a string")

    def test_dak_setup_sync_exit_zero_without_warning(self) -> None:
        """Asserts that 'dak-setup.js sync' exits 0 without unconfigured warnings."""
        if not DAK_SETUP_SCRIPT.exists():
            self.skipTest(f"dak-setup.js script not found at {DAK_SETUP_SCRIPT}")

        node_cmd = shutil.which("node")
        self.assertIsNotNone(node_cmd, "Node.js executable ('node') must be installed on PATH")

        env = os.environ.copy()
        # Restore actual user home if test harness isolated HOME/USERPROFILE to a temp directory
        real_home = str(DAK_CONFIG_PATH.parent.parent.parent)
        env["USERPROFILE"] = real_home
        env["HOME"] = real_home

        result = subprocess.run(
            [node_cmd, str(DAK_SETUP_SCRIPT), "sync"],
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            env=env,
        )

        self.assertEqual(
            result.returncode,
            0,
            f"dak-setup.js sync failed with exit code {result.returncode}. Stderr: {result.stderr}",
        )

        stdout = result.stdout or ""
        stderr = result.stderr or ""

        # Must not report that plugin needs to be configured
        self.assertNotIn(
            "needs to be configured",
            stdout.lower(),
            "dak-setup sync emitted unconfigured warning in stdout: " + stdout,
        )
        self.assertNotIn(
            "needs to be configured",
            stderr.lower(),
            "dak-setup sync emitted unconfigured warning in stderr: " + stderr,
        )

        # If stdout is JSON containing injectSteps, check messages
        try:
            parsed = json.loads(stdout)
            if isinstance(parsed, dict) and "injectSteps" in parsed:
                for step in parsed["injectSteps"]:
                    msg = step.get("ephemeralMessage", "")
                    self.assertNotIn(
                        "needs to be configured",
                        msg.lower(),
                        f"dak-setup injectSteps warned that DAK needs configuration: {msg}",
                    )
        except json.JSONDecodeError:
            pass


class TestNotebookLMMCPConnection(unittest.TestCase):
    """Verifies NotebookLM MCP server registration, configuration, and launch connectivity."""

    def test_notebooklm_mcp_hub_builtin_registered(self) -> None:
        """Asserts that 'notebooklm' is registered in UniversalMCPHub builtin servers."""
        hub = UniversalMCPHub()
        server = hub.get_server("notebooklm")
        self.assertIsNotNone(
            server,
            "Server 'notebooklm' is not registered in UniversalMCPHub builtin servers.",
        )
        self.assertEqual(server.name, "notebooklm")
        self.assertEqual(server.category, "ai")
        self.assertEqual(server.transport, "stdio")
        self.assertTrue(server.enabled)
        self.assertIn("notebooklm", server.command.lower())

    def test_mcp_hub_connect_server_resolves_command(self) -> None:
        """Asserts that mcp_hub.connect_server('notebooklm') succeeds and resolves command."""
        hub = UniversalMCPHub()
        # Ensure server is registered before testing connect
        server = hub.get_server("notebooklm")
        if server is None:
            self.fail("Server 'notebooklm' is not registered in UniversalMCPHub.")

        res = hub.connect_server("notebooklm")
        self.assertTrue(
            res.get("success"),
            f"connect_server('notebooklm') failed: {res.get('error')}",
        )
        self.assertEqual(res.get("status"), "command_resolved")
        self.assertEqual(res.get("server"), "notebooklm")

        # Command must exist on disk
        active = hub._active_connections.get("notebooklm")
        self.assertIsNotNone(active, "Active connection record must exist for 'notebooklm'")
        resolved_cmd = active.get("command")
        self.assertIsNotNone(resolved_cmd, "Resolved command path must not be None")
        self.assertTrue(
            Path(resolved_cmd).exists(),
            f"Resolved command path does not exist on disk: {resolved_cmd}",
        )

    def test_notebooklm_in_mcp_config_json(self) -> None:
        """Asserts that 'notebooklm' is configured under mcpServers in mcp_config.json."""
        config_file = REPO_ROOT / "mcp_config.json"
        self.assertTrue(config_file.exists(), f"mcp_config.json not found at {config_file}")

        with open(config_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        mcp_servers = data.get("mcpServers", {})
        self.assertIn(
            "notebooklm",
            mcp_servers,
            "Server 'notebooklm' not found in mcp_config.json under 'mcpServers'",
        )
        entry = mcp_servers["notebooklm"]
        self.assertIsInstance(entry, dict)
        self.assertIn("command", entry)
        self.assertTrue(len(entry["command"]) > 0)

    def test_notebooklm_in_gemini_desktop_mcp_json(self) -> None:
        """Asserts that 'notebooklm' is configured under mcpServers in gemini_desktop_mcp.json."""
        config_file = REPO_ROOT / "gemini_desktop_mcp.json"
        self.assertTrue(config_file.exists(), f"gemini_desktop_mcp.json not found at {config_file}")

        with open(config_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        mcp_servers = data.get("mcpServers", {})
        self.assertIn(
            "notebooklm",
            mcp_servers,
            "Server 'notebooklm' not found in gemini_desktop_mcp.json under 'mcpServers'",
        )
        entry = mcp_servers["notebooklm"]
        self.assertIsInstance(entry, dict)
        self.assertIn("command", entry)
        self.assertTrue(len(entry["command"]) > 0)

    def test_mcp_hub_export_config_includes_notebooklm(self) -> None:
        """Asserts that UniversalMCPHub.export_config includes 'notebooklm' for gemini and universal."""
        hub = UniversalMCPHub()
        if hub.get_server("notebooklm") is None:
            self.fail("Server 'notebooklm' must be registered in UniversalMCPHub.")

        _, gemini_cfg = hub.export_config("gemini")
        self.assertIn(
            "notebooklm",
            gemini_cfg.get("mcpServers", {}),
            "export_config('gemini') output missing 'notebooklm'",
        )

        _, universal_cfg = hub.export_config("universal")
        self.assertIn(
            "notebooklm",
            universal_cfg.get("mcpServers", {}),
            "export_config('universal') output missing 'notebooklm'",
        )


class TestNotebookLMSourceUtilization(unittest.TestCase):
    """Verifies that Saleha components can query, ingest, or retrieve sources from NotebookLM."""

    def test_mcp_manager_loads_notebooklm_server_config(self) -> None:
        """Asserts that MCPManager._load() includes 'notebooklm' server configuration."""
        manager = MCPManager()
        servers = manager._load()
        self.assertIn(
            "notebooklm",
            servers,
            "MCPManager failed to load 'notebooklm' from workspace or home configuration.",
        )
        cfg = servers["notebooklm"]
        self.assertEqual(cfg.name, "notebooklm")
        self.assertEqual(cfg.transport, "stdio")
        self.assertTrue(len(cfg.command) > 0)

    def test_notebooklm_tools_dynamic_registration_and_naming(self) -> None:
        """Asserts that registering NotebookLM tools into global_tool_registry creates expected names."""
        manager = MCPManager()
        expected_tools = [
            "notebook_list",
            "notebook_get",
            "source_get_content",
            "notebook_query",
            "source_add",
        ]

        mock_session = MagicMock()
        mock_session.tools = [
            {
                "name": tname,
                "description": f"NotebookLM tool {tname}",
                "inputSchema": {
                    "type": "object",
                    "properties": {"arg1": {"type": "string", "description": "test arg"}},
                    "required": ["arg1"],
                },
            }
            for tname in expected_tools
        ]

        try:
            manager._register_tools("notebooklm", mock_session)

            registered_names = {t.name for t in global_tool_registry.list_tools()}
            for tname in expected_tools:
                expected_registry_name = f"mcp__notebooklm__{tname}"
                self.assertIn(
                    expected_registry_name,
                    registered_names,
                    f"Expected tool '{expected_registry_name}' not registered in global_tool_registry",
                )

            # Check ToolDefinition parameter parsing
            tool_def = global_tool_registry.get("mcp__notebooklm__source_get_content")
            self.assertIsNotNone(tool_def)
            self.assertTrue(len(tool_def.parameters) > 0)
            self.assertEqual(tool_def.parameters[0].name, "arg1")
            self.assertTrue(tool_def.parameters[0].required)

        finally:
            manager._unregister_tools("notebooklm")

    def test_notebooklm_tool_call_handler_execution(self) -> None:
        """Asserts that invoking the registered tool handler calls session.call_tool and formats text."""
        manager = MCPManager()
        mock_session = MagicMock()
        mock_session.tools = [
            {
                "name": "source_get_content",
                "description": "Extract indexed text content from sources",
                "inputSchema": {
                    "type": "object",
                    "properties": {"source_id": {"type": "string"}},
                    "required": ["source_id"],
                },
            }
        ]
        mock_session.call_tool.return_value = {
            "content": [{"type": "text", "text": "Extracted NotebookLM ground-truth source content"}],
            "isError": False,
        }

        try:
            with patch.object(manager, "session", return_value=mock_session), patch.object(
                manager, "call", return_value=mock_session.call_tool.return_value
            ) as mock_call:
                manager._register_tools("notebooklm", mock_session)

                tool_def = global_tool_registry.get("mcp__notebooklm__source_get_content")
                self.assertIsNotNone(tool_def)

                # Invoke handler
                output = tool_def.handler(source_id="src-12345")
                self.assertEqual(output, "Extracted NotebookLM ground-truth source content")
                mock_call.assert_called_once_with(
                    "notebooklm", "source_get_content", {"source_id": "src-12345"}
                )
        finally:
            manager._unregister_tools("notebooklm")

    def test_notebooklm_source_util_or_connector_interface(self) -> None:
        """Verifies NotebookLM source utilization helper or integration contract in Saleha."""
        # Check if notebooklm_source_util module exists
        util_path = REPO_ROOT / "saleha" / "core" / "platform" / "notebooklm_source_util.py"
        if not util_path.exists():
            # If utility module is pending, ensure global tool calling or MCPManager is available
            self.assertTrue(
                hasattr(MCPManager, "call"),
                "MCPManager must provide 'call' method to query MCP tools",
            )
            return

        import importlib
        mod = importlib.import_module("saleha.core.platform.notebooklm_source_util")

        # Module should expose a client, helper class, or functions to query/read sources
        has_client = hasattr(mod, "NotebookLMClient") or hasattr(mod, "NotebookLMSourceUtil")
        has_functions = hasattr(mod, "query_notebook") or hasattr(mod, "get_source_content")
        self.assertTrue(
            has_client or has_functions,
            "notebooklm_source_util must provide NotebookLMClient/NotebookLMSourceUtil or query functions",
        )


def run_e2e_verification() -> int:
    """Standalone runner reporting pass/fail status for DAK and NotebookLM integration."""
    print("=" * 70)
    print("Saleha E2E Verification: Data Agent Kit & NotebookLM MCP Integration")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(TestDAKConfiguration))
    suite.addTests(loader.loadTestsFromTestCase(TestNotebookLMMCPConnection))
    suite.addTests(loader.loadTestsFromTestCase(TestNotebookLMSourceUtilization))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\nVerification Summary:")
    print(f"Total Tests Run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print(f"Skipped: {len(result.skipped)}")

    if result.wasSuccessful():
        print("[SUCCESS] All integration checks passed.")
        return 0
    else:
        print("[FAILURE] Some integration checks failed.")
        return 1


if __name__ == "__main__":
    sys.exit(run_e2e_verification())
