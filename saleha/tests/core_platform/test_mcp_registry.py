"""Turning MCP Registry entries into configs Saleha can start (no network: the
entries below have the shape the registry returned on 2026-10-02)."""

from __future__ import annotations

import unittest
from unittest import mock

from saleha.core.platform import mcp_registry
from saleha.core.platform.mcp_runtime import MCPError

NPM_ENTRY = {"server": {
    "name": "io.github.example/files-server", "description": "Files", "version": "1.2.0",
    "packages": [{
        "registryType": "npm", "identifier": "@example/files-server", "version": "1.2.0",
        "transport": {"type": "stdio"},
        "runtimeArguments": [{"type": "positional", "value": "-y"}],
        "packageArguments": [{"type": "positional", "valueHint": "root_dir", "isRequired": True}],
        "environmentVariables": [
            {"name": "FILES_TOKEN", "isRequired": True, "isSecret": True, "description": "token"},
            {"name": "FILES_MODE", "default": "readonly"},
        ],
    }],
}}

REMOTE_ENTRY = {"server": {
    "name": "ai.smithery/thing", "version": "0.4.0",
    "remotes": [
        {"type": "streamable-http", "url": "https://server.example/mcp",
         "headers": [{"name": "Authorization", "value": "Bearer {smithery_api_key}", "isRequired": True, "isSecret": True}]},
        {"type": "sse", "url": "https://server.example/sse"},
    ],
}}

PYPI_ENTRY = {"server": {"name": "io.github.x/py-server", "version": "2.0",
                         "packages": [{"registryType": "pypi", "identifier": "py-server", "version": "2.0", "transport": {"type": "stdio"}}]}}


class RegistryTests(unittest.TestCase):
    def test_npm_package_becomes_an_npx_command_with_the_users_values(self) -> None:
        with mock.patch.object(mcp_registry.shutil, "which", return_value="npx"):
            entry = mcp_registry.normalize(NPM_ENTRY)
        opt = entry["options"][0]
        self.assertTrue(opt["available"])
        self.assertEqual(opt["command"], "npx")
        self.assertEqual(opt["args"], ["-y", "@example/files-server@1.2.0", "{root_dir}"])
        self.assertEqual({i["name"] for i in opt["inputs"]}, {"FILES_TOKEN", "FILES_MODE", "root_dir"})

        with self.assertRaises(MCPError) as missing:
            mcp_registry.build_config(entry, 0, "files", {"root_dir": "C:/code"})
        self.assertIn("FILES_TOKEN", str(missing.exception))

        cfg = mcp_registry.build_config(entry, 0, "files", {"root_dir": "C:/code", "FILES_TOKEN": "t0k"})
        self.assertEqual(cfg.args, ["-y", "@example/files-server@1.2.0", "C:/code"])
        self.assertEqual(cfg.env, {"FILES_TOKEN": "t0k", "FILES_MODE": "readonly"})
        self.assertEqual(cfg.source, "registry:io.github.example/files-server")

    def test_remote_asks_for_the_key_inside_the_header_template(self) -> None:
        entry = mcp_registry.normalize(REMOTE_ENTRY)
        http, sse = entry["options"]
        self.assertEqual([i["name"] for i in http["inputs"]], ["smithery_api_key"])
        self.assertFalse(sse["available"])
        cfg = mcp_registry.build_config(entry, 0, "thing", {"smithery_api_key": "abc"})
        self.assertEqual((cfg.transport, cfg.url), ("http", "https://server.example/mcp"))
        self.assertEqual(cfg.headers, {"Authorization": "Bearer abc"})
        with self.assertRaises(MCPError):
            mcp_registry.build_config(entry, 1, "thing", {})

    def test_an_option_whose_runner_is_missing_says_why(self) -> None:
        with mock.patch.object(mcp_registry.shutil, "which", return_value=None):
            opt = mcp_registry.normalize(PYPI_ENTRY)["options"][0]
        self.assertFalse(opt["available"])
        self.assertIn("uvx", opt["reason"])

    def test_local_names_are_valid(self) -> None:
        self.assertEqual(mcp_registry.local_name_for("io.github.Foo/Bar Server!"), "bar-server")

    def test_latest_finds_the_exact_server(self) -> None:
        page = {"servers": [mcp_registry.normalize(NPM_ENTRY),
                            mcp_registry.normalize(REMOTE_ENTRY)],
                "next_cursor": ""}
        with mock.patch.object(mcp_registry, "search", return_value=page):
            hit = mcp_registry.latest("io.github.example/files-server")
            self.assertEqual(hit["version"], "1.2.0")
            self.assertIsNone(mcp_registry.latest("io.github.example/other"))
        with mock.patch.object(mcp_registry, "search", side_effect=mcp_registry.MCPError("down")):
            self.assertIsNone(mcp_registry.latest("io.github.example/files-server"))

    def test_check_updates_compares_versions(self) -> None:
        installed = [
            {"name": "files", "source": "registry:io.github.example/files-server", "registry_version": "1.1.0"},
            {"name": "same", "source": "registry:io.github.example/files-server", "registry_version": "1.2.0"},
            {"name": "hand", "source": "custom", "registry_version": ""},
        ]
        page = {"servers": [mcp_registry.normalize(NPM_ENTRY)], "next_cursor": ""}
        with mock.patch.object(mcp_registry, "search", return_value=page):
            updates = mcp_registry.check_updates(installed)
        by_name = {u["name"]: u for u in updates}
        self.assertEqual(set(by_name), {"files", "same"})  # custom servers are not checked
        self.assertEqual((by_name["files"]["current"], by_name["files"]["latest"],
                          by_name["files"]["update_available"]), ("1.1.0", "1.2.0", True))
        self.assertFalse(by_name["same"]["update_available"])


if __name__ == "__main__":
    unittest.main()
