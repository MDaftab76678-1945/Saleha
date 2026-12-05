"""Unit tests for Saleha's trending-repo capability upgrades."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from saleha.core.harness.agent_bench import _write, check_task
from saleha.core.harness.multi_file_bench import MULTI_FILE_HARD_TASKS, _parse_multi_file_edits
from saleha.core.platform.local_backends import discover_local_runtimes, generate_via_local_backend
from saleha.core.platform.mcp_server import SalehaMCPServer
from saleha.core.training.minimind_trainer import PRESETS, load_corpus_bytes, train_minimind
from saleha.tools import tool_registry
from saleha.tools.cli_bridge import CLIAnythingBridgeTool, parse_help_to_schema
from saleha.tools.openshell_gate import OpenShellSandboxTool
from saleha.tools.repo_mapper import RepoMapTool
from saleha.tools.spec_workflow import SpecGateTool
from saleha.tools.web_markdown import WebMarkdownIngestTool


class RegistryPresenceTests(unittest.TestCase):
    """Verify all six upgraded trending-repo tools are registered in tool_registry."""

    def test_all_new_tools_registered(self) -> None:
        expected = (
            "cli_anything_bridge",
            "web_markdown_ingest",
            "repo_map",
            "spec_gate",
            "openshell_sandbox",
            "local_inference_infra",
        )
        for name in expected:
            with self.subTest(tool=name):
                self.assertIsNotNone(tool_registry.get(name))


class CLIAnythingBridgeTests(unittest.TestCase):
    """Verify CLI-Anything help parsing, safe execution, and destructive blocklist."""

    def test_parse_help_to_mcp_schema(self) -> None:
        sample_help = (
            "Usage: mytool [OPTIONS] COMMAND\n"
            "  -v, --verbose       Enable verbose logging\n"
            "  --format <FMT>      Output format\n"
            "Commands:\n"
            "  status              Show status\n"
            "  scan                Run scan\n"
        )
        schema = parse_help_to_schema("mytool", sample_help)
        self.assertEqual(schema["name"], "cli_mytool")
        self.assertIn("verbose", schema["inputSchema"]["properties"])
        self.assertEqual(schema["inputSchema"]["properties"]["format"]["type"], "string")
        self.assertTrue(any(s["name"] == "status" for s in schema["subcommands"]))

    def test_refuses_destructive_flags_and_shell_meta(self) -> None:
        tool = CLIAnythingBridgeTool()
        bad_meta = tool.safe_execute(action="execute", cli="python", args=["-c", "print(1);whoami"])
        self.assertFalse(bad_meta.success)
        self.assertIn("metacharacter", bad_meta.error or "")

        bad_git = tool.safe_execute(action="execute", cli="git", args=["reset", "--hard"])
        self.assertFalse(bad_git.success)
        self.assertIn("destructive", (bad_git.error or "").lower())

    def test_executes_real_python_subprocess_safely(self) -> None:
        tool = CLIAnythingBridgeTool()
        res = tool.safe_execute(action="execute", cli="python", args=["--version"])
        self.assertTrue(res.success, res.error)
        combined = (res.data["stdout"] + res.data["stderr"]).lower()
        self.assertIn("python", combined)


class WebMarkdownIngestTests(unittest.TestCase):
    """Verify Firecrawl-style HTML->Markdown conversion and SALEHA_LOCAL_ONLY=1 enforcement."""

    def test_offline_html_to_markdown_and_chunks(self) -> None:
        html = (
            "<html><head><title>Saleha Docs</title>"
            "<meta name='description' content='Local AI guide'>"
            "<script>alert('ignore')</script></head>"
            "<body><h1>Architecture</h1><p>Use <a href='https://example.com/a'>Spec</a>.</p>"
            "<pre><code class='language-python'>def ok():\n    return 1\n</code></pre>"
            "<ul><li>Fast</li><li>Safe</li></ul></body></html>"
        )
        tool = WebMarkdownIngestTool()
        res = tool.safe_execute(source=html, chunk_size=120)
        self.assertTrue(res.success, res.error)
        self.assertEqual(res.data["title"], "Saleha Docs")
        self.assertEqual(res.data["description"], "Local AI guide")
        self.assertIn("# Architecture", res.data["markdown"])
        self.assertIn("```python", res.data["markdown"])
        self.assertIn("[Spec](https://example.com/a)", res.data["markdown"])
        self.assertNotIn("alert('ignore')", res.data["markdown"])
        self.assertGreaterEqual(res.data["chunk_count"], 1)

    def test_local_only_blocks_http_urls_and_file_uri(self) -> None:
        tool = WebMarkdownIngestTool()
        with patch.dict(os.environ, {"SALEHA_LOCAL_ONLY": "1"}):
            blocked = tool.safe_execute(source="https://example.com/docs")
        self.assertFalse(blocked.success)
        self.assertIn("SALEHA_LOCAL_ONLY=1", blocked.error or "")

        file_uri = tool.safe_execute(source="file:///etc/passwd")
        self.assertFalse(file_uri.success)


class RepoMapAndSpecGateTests(unittest.TestCase):
    """Verify RepoMap ranking, SpecGate blast-radius + SAST block, and SEARCH/REPLACE diffs."""

    def test_repo_map_and_spec_gate_in_workspace(self) -> None:
        ws = Path.cwd()
        with tempfile.TemporaryDirectory(dir=str(ws), ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            task = next(t for t in MULTI_FILE_HARD_TASKS if t.task_id == "ledger_atomic_rollback")
            _write(str(root), task.files)

            rm = RepoMapTool().safe_execute(root_dir=str(root), goal="ledger transfer atomic", max_chars=2000)
            self.assertTrue(rm.success, rm.error)
            self.assertIn("ledger/store.py", rm.data["rendered_map"])
            self.assertIn("tests/test_ledger.py", rm.data["reverse_importers"].get("ledger/store.py", []))

            # Spec gate passes on clean code with full spec
            sg_ok = SpecGateTool().safe_execute(
                root_dir=str(root),
                goal="Make transfer atomic across store and service",
                target_files=["ledger/store.py", "ledger/service.py"],
                acceptance_checks=["pytest -q"],
            )
            self.assertTrue(sg_ok.success, sg_ok.error)
            self.assertIn("tests/test_ledger.py", sg_ok.data["impacted_modules"])

            # Spec gate rejects high SAST vulnerability in target file
            unsafe = root / "ledger" / "unsafe_eval.py"
            unsafe.write_text("def run(x):\n    return eval(x)\n", encoding="utf-8")
            sg_bad = SpecGateTool().safe_execute(
                root_dir=str(root),
                goal="Inspect unsafe helper",
                target_files=["ledger/unsafe_eval.py"],
                acceptance_checks=["pytest -q"],
            )
            self.assertFalse(sg_bad.success)
            self.assertGreaterEqual(sg_bad.data["high_severity_count"], 1)

    def test_surgical_search_replace_multi_file_edit(self) -> None:
        task = MULTI_FILE_HARD_TASKS[0]
        reply = (
            "FILE: ledger/service.py\n"
            "```diff\n"
            "<<<<<<< SEARCH\n"
            "    store.debit(src, amount)\n"
            "    audit.record(src, dst, amount)\n"
            "    if fee < 0:\n"
            "        raise ValueError('negative fee')\n"
            "    store.credit(dst, amount - fee)\n"
            "=======\n"
            "    if fee < 0:\n"
            "        raise ValueError('negative fee')\n"
            "    store.debit(src, amount)\n"
            "    try:\n"
            "        store.credit(dst, amount - fee)\n"
            "    except Exception:\n"
            "        store.credit(src, amount)\n"
            "        raise\n"
            "    audit.record(src, dst, amount)\n"
            ">>>>>>> REPLACE\n"
            "```\n"
        )
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            _write(tmp, task.files)
            edits = _parse_multi_file_edits(reply, ["ledger/service.py", "ledger/store.py"], root=Path(tmp))
            self.assertIn("ledger/service.py", edits)
            self.assertIn("store.credit(src, amount)", edits["ledger/service.py"])
            self.assertEqual(check_task(task), "")


class OpenShellMCPAndMiniMindTests(unittest.TestCase):
    """Verify OpenShell/ECC sandbox, Octomind MCP bridge, llama/vLLM probe, and MiniMind."""

    def test_openshell_blocks_unsafe_eval_and_runs_clean_code(self) -> None:
        tool = OpenShellSandboxTool()
        blocked = tool.safe_execute(code="print(eval('1+1'))")
        self.assertFalse(blocked.success)
        self.assertIn("blocked", (blocked.error or "").lower())

        ok = tool.safe_execute(code="print(sum(range(5)))")
        self.assertTrue(ok.success, ok.error)
        self.assertEqual(ok.data["stdout"].strip(), "10")

    def test_octomind_mcp_exposes_and_calls_dynamic_tools(self) -> None:
        srv = SalehaMCPServer()
        names = {t["name"] for t in srv.list_tools()}
        for expected in ("cli_anything_bridge", "web_markdown_ingest", "repo_map", "spec_gate", "openshell_sandbox"):
            self.assertIn(expected, names)
        resp = srv.handle_jsonrpc_request({
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {"name": "openshell_sandbox", "arguments": {"code": "print(6 * 7)"}},
        })
        self.assertFalse(resp["result"]["isError"])
        self.assertIn("42", resp["result"]["content"][0]["text"])

    def test_local_backends_and_minimind_contract(self) -> None:
        info = discover_local_runtimes(timeout=0.5)
        self.assertIn("ollama", info)
        self.assertIn("llama_cpp", info)
        self.assertIn("vllm", info)
        bad_backend = generate_via_local_backend("unknown_rt", "m", "hi")
        self.assertFalse(bad_backend["ok"])
        self.assertIn("mini", PRESETS)
        corpus = load_corpus_bytes()
        self.assertGreater(len(corpus), 200)
        try:
            import torch  # noqa: F401
        except ImportError:
            with self.assertRaises(RuntimeError):
                train_minimind(arch="transformer", preset_name="nano", steps=2)


if __name__ == "__main__":
    unittest.main()
