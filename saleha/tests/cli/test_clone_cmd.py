"""Tests for `saleha clone`: honest stage reporting, no fabricated inventory."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, NoReturn, Optional, Tuple
from unittest.mock import patch

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.clone import clone_pipeline
from saleha.core.clone.clone_pipeline import run_clone
from saleha.core.platform.mcp_runtime import MCPError
from saleha.core.platform.model_provider import ProviderResponse

_JS_TOOLS = [
    "analyze_javascript_application",
    "inspect_pe_resources",
    "inspect_android_package",
]

_EVIDENCE = (
    "REA application graph: routes /commit /subagents /plan-mode; "
    "capabilities: isolated worktree parallel execution, plan mode checkpoint approval"
)

_FEATURES = [
    {
        "name": "isolated worktree parallel execution",
        "area": "agents",
        "description": "run agents in isolated worktrees concurrently",
    },
    {
        "name": "plan mode checkpoint approval",
        "area": "safety",
        "description": "require approval before applying a plan",
    },
]


def _mcp_result(text: str) -> Dict[str, Any]:
    return {"content": [{"type": "text", "text": text}]}


class FakeSession:
    def __init__(self, tool_names: List[str]) -> None:
        self._names = list(tool_names)

    def list_tools(self) -> List[Dict[str, str]]:
        return [{"name": name} for name in self._names]


class FakeMCP:
    """Stands in for mcp_manager: session present, broken, or erroring on call."""

    def __init__(
        self,
        tools: Optional[List[str]] = None,
        break_start: bool = False,
        call_result: Optional[Dict[str, Any]] = None,
        call_error: Optional[str] = None,
        call_results: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        self._tools = list(_JS_TOOLS if tools is None else tools)
        self._break_start = break_start
        self._call_result = call_result
        self._call_error = call_error
        self._call_results = list(call_results or [])
        self.calls: List[Tuple[str, Dict[str, Any]]] = []

    def session(self, name: str) -> FakeSession:
        if self._break_start:
            raise MCPError(f"'{name}' is not running")
        return FakeSession(self._tools)

    def start(self, name: str) -> NoReturn:
        raise MCPError(f"'{name}' start failed: simulated")

    def call(
        self, name: str, tool: str, args: Dict[str, Any], timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        self.calls.append((tool, dict(args)))
        if self._call_error is not None:
            raise MCPError(self._call_error)
        if self._call_results:
            return self._call_results.pop(0)
        if self._call_result is not None:
            return self._call_result
        return _mcp_result(_EVIDENCE)


class FakeProvider:
    def __init__(
        self,
        available: bool = True,
        content: str = "",
        error: str = "",
        reason: str = "simulated outage",
    ) -> None:
        self._available = available
        self._content = content
        self._error = error
        self._reason = reason
        self.last_options: Optional[Dict[str, Any]] = None
        self.last_kwargs: Dict[str, Any] = {}

    def is_available(self) -> bool:
        return self._available

    def unavailable_reason(self) -> str:
        return self._reason

    def generate(
        self, model: str, prompt: str, options: Optional[Dict[str, Any]] = None, **kwargs: Any
    ) -> ProviderResponse:
        self.last_options = options
        self.last_kwargs = dict(kwargs)
        if self._error:
            return ProviderResponse(success=False, content="", error_message=self._error)
        return ProviderResponse(success=True, content=self._content, model_used=model)


def _features_json() -> str:
    return json.dumps({"features": _FEATURES})


def _temp_target(suffix: str = ".js") -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    path = Path(tmp.name) / f"bundle{suffix}"
    path.write_text("console.log('x');", encoding="utf-8")
    return tmp


def _stage(report: Dict[str, Any], name: str) -> Dict[str, Any]:
    return next(s for s in report["stages"] if s["name"] == name)


class RunCloneStageTests(unittest.TestCase):
    def test_missing_target_fails_and_downstream_skips(self) -> None:
        report = run_clone("definitely-missing-target-xyz")
        self.assertFalse(report["success"])
        evidence = _stage(report, "evidence")
        self.assertEqual(evidence["status"], "failed")
        self.assertIn("not found", evidence["detail"])
        for name in ("spec", "diff", "build"):
            self.assertEqual(_stage(report, name)["status"], "skipped")
        self.assertIsNone(report["features"])
        self.assertIsNone(report["gaps"])

    def test_rea_unavailable_is_not_success(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP(break_start=True)):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertFalse(report["success"])
        evidence = _stage(report, "evidence")
        self.assertEqual(evidence["status"], "unavailable")
        self.assertIn("start failed", evidence["detail"])
        self.assertEqual(_stage(report, "spec")["status"], "skipped")

    def test_unsupported_target_type_is_unavailable_with_reason(self) -> None:
        tmp = _temp_target(suffix=".txt")
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()):
            report = run_clone(str(Path(tmp.name) / "bundle.txt"), model="fake-model")
        self.assertFalse(report["success"])
        evidence = _stage(report, "evidence")
        self.assertEqual(evidence["status"], "unavailable")
        self.assertIn("no REA analyzer", evidence["detail"])

    def test_missing_rea_tool_is_unavailable(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP(tools=["something_else"])):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertEqual(_stage(report, "evidence")["status"], "unavailable")
        self.assertIn("does not offer", _stage(report, "evidence")["detail"])

    def test_tool_error_is_failed_with_the_real_text(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        fake = FakeMCP(
            call_result={
                "content": [{"type": "text", "text": "boom: corrupt bundle"}],
                "isError": True,
            }
        )
        with patch.object(clone_pipeline, "mcp_manager", fake):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        evidence = _stage(report, "evidence")
        self.assertEqual(evidence["status"], "failed")
        self.assertIn("boom: corrupt bundle", evidence["detail"])

    def test_js_file_is_repackaged_copied_unchanged_and_cleaned_up(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name) / "bundle.js"
        fake = FakeMCP()
        with patch.object(clone_pipeline, "mcp_manager", fake), patch.object(
            clone_pipeline, "default_provider", FakeProvider(content=_features_json())
        ):
            report = run_clone(str(target), model="fake-model")
        evidence = _stage(report, "evidence")
        self.assertEqual(evidence["status"], "done")
        self.assertTrue(evidence["data"]["repackaged"])
        self.assertEqual(evidence["data"]["original_path"], str(target))
        self.assertEqual(
            evidence["data"]["original_sha256"],
            hashlib.sha256(target.read_bytes()).hexdigest(),
        )
        args = evidence["data"]["arguments"]
        self.assertTrue(Path(args["input_path"]).name.startswith("saleha_clone_"))
        self.assertNotEqual(args["input_path"], str(target))
        self.assertEqual(args["detail"], "summary")
        self.assertEqual(fake.calls[0][0], "analyze_javascript_application")
        self.assertFalse(Path(args["input_path"]).exists(), "temp repack dir must be deleted")
        json.dumps(report)

    def test_budget_overflow_falls_back_to_same_session_summary(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        overflow = _mcp_result(
            '{"error":{"code":"resource_constraint","message":"response exceeds budget"}}'
        )
        overflow["isError"] = True
        summary = _mcp_result(
            json.dumps(
                {
                    "result": {
                        "kind": "evidence-bundle-summary",
                        "total_retained_records": 2,
                        "records": [{"kind": "analysis-view"}],
                    }
                }
            )
        )
        fake = FakeMCP(call_results=[overflow, summary])
        with patch.object(clone_pipeline, "mcp_manager", fake), patch.object(
            clone_pipeline, "default_provider", FakeProvider(content=_features_json())
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        evidence = _stage(report, "evidence")
        self.assertEqual(evidence["status"], "done")
        self.assertIn("exceeded REA's MCP budget", evidence["detail"])
        self.assertEqual(evidence["data"]["fallback"], "get_evidence_bundle")
        self.assertIn("total_retained_records", evidence["data"]["evidence_excerpt"])
        self.assertEqual(fake.calls[1][0], "get_evidence_bundle")
        json.dumps(report)

    def test_budget_overflow_without_retained_records_fails(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        overflow = _mcp_result('{"error":{"code":"resource_constraint"}}')
        overflow["isError"] = True
        empty = _mcp_result(
            json.dumps({"result": {"total_retained_records": 0, "records": []}})
        )
        fake = FakeMCP(call_results=[overflow, empty])
        with patch.object(clone_pipeline, "mcp_manager", fake), patch.object(
            clone_pipeline, "default_provider", FakeProvider(content=_features_json())
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        evidence = _stage(report, "evidence")
        self.assertEqual(evidence["status"], "failed")
        self.assertIn("resource_constraint", evidence["detail"])
        self.assertFalse(report["success"])

    def test_happy_path_reports_done_stages_and_real_gaps(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()), patch.object(
            clone_pipeline, "default_provider", FakeProvider(content=_features_json())
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertTrue(report["success"], report["stages"])
        for name in ("evidence", "spec", "diff"):
            self.assertEqual(_stage(report, name)["status"], "done")
        self.assertEqual(_stage(report, "build")["status"], "skipped")
        self.assertEqual(len(report["features"]), 2)
        self.assertIsInstance(report["gaps"], list)
        self.assertGreater(len(report["gaps"]), 0)
        json.dumps(report)

    def test_feature_matching_saleha_command_is_not_a_gap(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        payload = json.dumps(
            {"features": [{"name": "clone", "area": "cli", "description": ""}]}
        )
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()), patch.object(
            clone_pipeline, "default_provider", FakeProvider(content=payload)
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertTrue(report["success"])
        self.assertEqual(report["gaps"], [])

    def test_unparseable_model_output_is_refused_not_invented(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()), patch.object(
            clone_pipeline, "default_provider", FakeProvider(content="The evidence is inconclusive.")
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertFalse(report["success"])
        spec = _stage(report, "spec")
        self.assertEqual(spec["status"], "failed")
        self.assertIn("refusing to invent", spec["detail"])
        self.assertIsNone(report["features"])
        self.assertEqual(_stage(report, "diff")["status"], "skipped")

    def test_empty_feature_list_is_a_failure_not_a_pass(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()), patch.object(
            clone_pipeline, "default_provider", FakeProvider(content='{"features": []}')
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertFalse(report["success"])
        spec = _stage(report, "spec")
        self.assertEqual(spec["status"], "failed")
        self.assertIn("empty feature list", spec["detail"])
        self.assertEqual(report["features"], [])

    def test_provider_down_reports_the_provider_reason(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()), patch.object(
            clone_pipeline, "default_provider", FakeProvider(available=False, reason="ollama refused")
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertFalse(report["success"])
        spec = _stage(report, "spec")
        self.assertEqual(spec["status"], "failed")
        self.assertIn("ollama refused", spec["detail"])

    def test_model_error_is_failed_with_its_message(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()), patch.object(
            clone_pipeline, "default_provider", FakeProvider(error="context length exceeded")
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertFalse(report["success"])
        spec = _stage(report, "spec")
        self.assertEqual(spec["status"], "failed")
        self.assertIn("context length exceeded", spec["detail"])

    def test_build_not_requested_is_labelled_not_requested(self) -> None:
        report = run_clone("missing", build=False)
        build = _stage(report, "build")
        self.assertEqual(build["status"], "skipped")
        self.assertIn("not requested", build["detail"])

    def test_spec_stage_disables_model_thinking(self) -> None:
        tmp = _temp_target()
        self.addCleanup(tmp.cleanup)
        provider = FakeProvider(content=_features_json())
        with patch.object(clone_pipeline, "mcp_manager", FakeMCP()), patch.object(
            clone_pipeline, "default_provider", provider
        ):
            report = run_clone(str(Path(tmp.name) / "bundle.js"), model="fake-model")
        self.assertTrue(report["success"], report["stages"])
        self.assertTrue(provider.last_kwargs.get("disable_reasoning"))


class PickModelTests(unittest.TestCase):
    def test_prefers_qwen35_4b_over_the_3b_coder(self) -> None:
        installed = {"qwen2.5-coder:3b", "qwen3.5:4b", "hermes3:8b"}
        with patch(
            "saleha.core.platform.smart_router.get_installed_ollama_models",
            return_value=installed,
        ):
            self.assertEqual(clone_pipeline._pick_model(), "qwen3.5:4b")

    def test_falls_back_to_the_3b_coder_when_4b_absent(self) -> None:
        installed = {"qwen2.5-coder:3b", "hermes3:8b"}
        with patch(
            "saleha.core.platform.smart_router.get_installed_ollama_models",
            return_value=installed,
        ):
            self.assertEqual(clone_pipeline._pick_model(), "qwen2.5-coder:3b")

    def test_no_preferred_model_uses_sorted_first_and_none_when_empty(self) -> None:
        with patch(
            "saleha.core.platform.smart_router.get_installed_ollama_models",
            return_value={"hermes3:8b"},
        ):
            self.assertEqual(clone_pipeline._pick_model(), "hermes3:8b")
        with patch(
            "saleha.core.platform.smart_router.get_installed_ollama_models",
            return_value=set(),
        ):
            self.assertIsNone(clone_pipeline._pick_model())


class ParseFeaturesTests(unittest.TestCase):
    def test_fenced_json_is_accepted(self) -> None:
        parsed = clone_pipeline._parse_features('Sure.\n```json\n{"features": [{"name": "a"}]}\n```')
        assert parsed is not None
        self.assertEqual(parsed, [{"name": "a", "area": "", "description": ""}])

    def test_prose_is_rejected(self) -> None:
        self.assertIsNone(clone_pipeline._parse_features("I could not parse the evidence."))

    def test_bare_list_of_strings(self) -> None:
        parsed = clone_pipeline._parse_features('["one", "two"]')
        assert parsed is not None
        self.assertEqual([f["name"] for f in parsed], ["one", "two"])


class CloneCommandTests(unittest.TestCase):
    @staticmethod
    def _canned(success: bool = True) -> Dict[str, Any]:
        status = "done" if success else "failed"
        return {
            "target": "bundle.js",
            "success": success,
            "stages": [{"name": "evidence", "status": status, "detail": "because", "data": {}}],
            "features": [{"name": "x", "area": "", "description": ""}],
            "gaps": [{"name": "x", "area": "", "description": "does [brackets] fine"}],
        }

    def test_success_renders_stage_lines_and_exits_zero(self) -> None:
        with patch("saleha.cli.commands.clone_cmd.run_clone", return_value=self._canned()):
            result = CliRunner().invoke(cli, ["clone", "bundle.js"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("evidence", result.output)
        self.assertIn("done", result.output)

    def test_failure_exits_nonzero(self) -> None:
        with patch("saleha.cli.commands.clone_cmd.run_clone", return_value=self._canned(success=False)):
            result = CliRunner().invoke(cli, ["clone", "bundle.js"])
        self.assertNotEqual(result.exit_code, 0)

    def test_json_flag_emits_parseable_report(self) -> None:
        with patch("saleha.cli.commands.clone_cmd.run_clone", return_value=self._canned()) as fake:
            result = CliRunner().invoke(cli, ["clone", "bundle.js", "--json", "--build"])
        self.assertEqual(result.exit_code, 0, result.output)
        payload = json.loads(result.output)
        self.assertTrue(payload["success"])
        self.assertTrue(fake.call_args.kwargs["build"])


if __name__ == "__main__":
    unittest.main()
