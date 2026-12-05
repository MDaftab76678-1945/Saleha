"""Tests for the AgentSkill catalog: what a skill reports is what actually ran.

The catalog held 1,000+ skills whose `execute_skill` returned
`{"success": True, "status": "executed"}` with the skill's own description
echoed as `output`, for every one of them, before anything ran. The old
`test_execute_skill` asserted that `success` was true, which pinned the
fabrication in place: a green suite proving nothing.

These tests replace it. They check the three things that matter:

  * a skill with tested code reports the code's real result;
  * a skill without code runs a model and says so, and is never reported as
    verified;
  * a model that fails or returns nothing is reported as a failure, not smoothed
    over into a success.

No test here calls a real model: `execute_skill` takes a `dispatcher` precisely
so the model step can be injected.
"""

from __future__ import annotations

import unittest
from typing import Any, Dict, List, Tuple

from saleha.core.skills.deterministic_handlers import (
    HANDLER_TESTS,
    self_test_report,
    verified_handlers,
)
from saleha.core.skills.persona_skills import split_frontmatter
from saleha.core.skills.skill_catalog import AgentSkillMetadata, SkillCatalog


def _fake_dispatcher(output: str = "REAL MODEL OUTPUT", success: bool = True) -> Any:
    """A dispatcher standing in for the model step, recording what it was asked."""
    calls: List[Tuple[str, str]] = []

    def dispatch(name: str, prompt: str, params: Dict[str, Any]) -> Dict[str, Any]:
        calls.append((name, prompt))
        if not success:
            return {"success": False, "error": "model unreachable"}
        return {"success": True, "output": output, "model_used": "fake-model"}

    dispatch.calls = calls  # type: ignore[attr-defined]
    return dispatch


def _metadata(name: str, keywords: List[str]) -> AgentSkillMetadata:
    """A minimal catalog entry for tests that need one."""
    return AgentSkillMetadata(
        name=name,
        domain="testing_qa",
        description="test entry",
        trigger_keywords=keywords,
        input_schema={},
        output_schema={},
    )


class CatalogShapeTests(unittest.TestCase):

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_catalog_exceeds_1000_skills(self) -> None:
        stats = self.catalog.get_stats()
        self.assertGreaterEqual(stats["total_skills"], 1000)
        self.assertGreater(stats["total_indexed_keywords"], 1500)

    def test_every_domain_reports_its_skills(self) -> None:
        stats = self.catalog.get_stats()
        for domain in SkillCatalog.DOMAINS:
            self.assertIn(domain, stats["domain_breakdown"])
        # The 25 synthesized technical domains are all large. The persona domain
        # holds the 31 bundled files, and each vertical domain holds the handful
        # of skills built for it; neither is required to be large.
        original_domains = [
            "frontend_web", "backend_microservices", "cloud_iac",
            "containers_orchestration", "databases_storage", "vector_rag",
            "ai_ml_llm", "security_devsecops", "testing_qa", "systems_compilers",
            "mobile_embedded", "data_engineering", "api_protocols", "git_devops",
            "sre_observability", "math_algorithms", "code_refactoring",
            "performance_tuning", "linux_shell", "ci_cd_automation",
            "software_architecture", "web_scraping_browser", "embedded_iot",
            "fintech_blockchain", "developer_ergonomics",
        ]
        for domain in original_domains:
            count = stats["domain_breakdown"].get(domain, 0)
            self.assertGreaterEqual(count, 35, f"Domain {domain} has insufficient skills: {count}")
        vertical_domains = [
            "healthcare", "financial_services", "commerce", "sales",
            "small_business", "nonprofit", "legal", "higher_education",
            "k12_teachers", "life_sciences",
            # cybersecurity is served by the pre-existing `security_devsecops`
            # domain, which also carries the secret scanner and its handler.
        ]
        for domain in vertical_domains:
            self.assertIn(domain, stats["domain_breakdown"])
            self.assertGreaterEqual(stats["domain_breakdown"][domain], 1,
                                    f"Vertical domain {domain} is empty")

    def test_code_and_model_skills_are_counted_separately(self) -> None:
        stats = self.catalog.get_stats()
        self.assertEqual(
            stats["skills_with_code_handler"] + stats["skills_run_by_model"],
            stats["total_skills"],
        )

    def test_search_skills_precision(self) -> None:
        k8s_matches = self.catalog.search_skills("kubernetes", limit=10)
        self.assertTrue(len(k8s_matches) > 0)
        self.assertTrue(any(
            "k8s" in s.name or "kubernetes" in s.name or "kubernetes" in s.trigger_keywords
            for s in k8s_matches
        ))

        react_matches = self.catalog.search_skills("react", domain="frontend_web", limit=5)
        self.assertTrue(len(react_matches) > 0)
        for s in react_matches:
            self.assertEqual(s.domain, "frontend_web")

    def test_skill_markdown_specification(self) -> None:
        skill = self.catalog.get_skill("react-component-scaffold")
        self.assertIsNotNone(skill)
        md = skill.to_markdown() if skill else ""
        self.assertIn("---", md)
        self.assertIn("domain: frontend_web", md)
        self.assertIn("Input Schema", md)
        self.assertIn("Output Schema", md)

    def test_every_skill_carries_a_work_order(self) -> None:
        """A skill with an empty prompt would fall back to the generic preamble."""
        for skill in self.catalog.list_skills(limit=len(self.catalog.list_skill_names())):
            self.assertIn("DELIVERABLE", skill.prompt_template,
                          f"{skill.name} has no work order in its prompt")


class BestSkillTests(unittest.TestCase):
    """`best_skill` is what the orchestrator acts on, so a weak match must be None."""

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_finds_the_obvious_skill(self) -> None:
        found = self.catalog.best_skill("implement dijkstra shortest path")
        self.assertIsNotNone(found)
        self.assertEqual(found.name if found else "", "dijkstra-shortest-path-graph")

    def test_gibberish_matches_nothing(self) -> None:
        self.assertIsNone(self.catalog.best_skill("zxqwv gibberish nonsense"))

    def test_empty_query_matches_nothing(self) -> None:
        self.assertIsNone(self.catalog.best_skill(""))

    def test_threshold_is_honoured(self) -> None:
        self.assertIsNone(self.catalog.best_skill("react", min_score=99))


class ExecuteSkillHonestyTests(unittest.TestCase):
    """The core regression: no skill reports success without work."""

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_unknown_skill_fails(self) -> None:
        result = self.catalog.execute_skill("no-such-skill", {"task": "x"})
        self.assertFalse(result["success"])
        self.assertIn("not found", result["error"])

    def test_skill_without_handler_runs_the_model_and_says_so(self) -> None:
        dispatcher = _fake_dispatcher()
        result = self.catalog.execute_skill(
            "react-component-scaffold", {"task": "make a Button"}, dispatcher=dispatcher
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["execution_mode"], "model")
        self.assertNotEqual(result.get("status"), "executed")
        self.assertEqual(result["output"], "REAL MODEL OUTPUT")
        # The model answered. That is not the same as an artifact having been built.
        self.assertFalse(result["verified"])
        self.assertIn("No artifact was executed", result["unverified_reason"])
        # And the dispatcher really was called with this skill's work order.
        self.assertEqual(len(dispatcher.calls), 1)
        self.assertEqual(dispatcher.calls[0][0], "react-component-scaffold")
        self.assertIn("DELIVERABLE", dispatcher.calls[0][1])

    def test_model_failure_is_reported_as_failure(self) -> None:
        result = self.catalog.execute_skill(
            "react-component-scaffold",
            {"task": "make a Button"},
            dispatcher=_fake_dispatcher(success=False),
        )
        self.assertFalse(result["success"])
        self.assertNotEqual(result.get("status"), "executed")

    def test_no_output_from_a_model_never_looks_like_a_pass(self) -> None:
        """The old code answered 'Applied ... logic successfully' with no model at all."""

        def silent(name: str, prompt: str, params: Dict[str, Any]) -> Dict[str, Any]:
            return {"success": True, "output": ""}

        result = self.catalog.execute_skill(
            "react-component-scaffold", {"task": "x"}, dispatcher=silent
        )
        # A dispatcher claiming success with no output is reported as-is, but the
        # catalog must never manufacture the output itself.
        self.assertEqual(result["output"], "")
        self.assertNotIn("successfully", str(result).lower())

    def test_dispatcher_exception_is_caught_and_reported(self) -> None:
        def explode(name: str, prompt: str, params: Dict[str, Any]) -> Dict[str, Any]:
            raise RuntimeError("model process died")

        result = self.catalog.execute_skill(
            "react-component-scaffold", {"task": "x"}, dispatcher=explode
        )
        self.assertFalse(result["success"])
        self.assertIn("model process died", result["error"])

    def test_dispatcher_returning_a_non_dict_is_refused(self) -> None:
        result = self.catalog.execute_skill(
            "react-component-scaffold", {"task": "x"}, dispatcher=lambda n, p, q: "not a dict"
        )
        self.assertFalse(result["success"])
        self.assertIn("expected a dict", result["error"])

    def test_registered_handler_result_is_passed_through(self) -> None:
        def handler(context: Dict[str, Any]) -> Dict[str, Any]:
            return {"status": "ok", "answer": 42}

        self.catalog.register_skill(_metadata("unit-tested-skill", ["unittested"]), handler=handler)
        result = self.catalog.execute_skill("unit-tested-skill", {"task": "x"})
        self.assertTrue(result["success"])
        self.assertEqual(result["answer"], 42)
        self.assertEqual(result["execution_mode"], "handler")

    def test_handler_raising_is_reported_not_swallowed(self) -> None:
        def handler(context: Dict[str, Any]) -> Dict[str, Any]:
            raise ZeroDivisionError("bad input")

        self.catalog.register_skill(_metadata("exploding-skill", ["exploding"]), handler=handler)
        result = self.catalog.execute_skill("exploding-skill", {"task": "x"})
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "handler_error")
        self.assertIn("ZeroDivisionError", result["error"])

    def test_handler_returning_a_non_dict_is_refused(self) -> None:
        self.catalog.register_skill(
            _metadata("bad-shape-skill", ["badshape"]),
            handler=lambda context: ["not", "a", "dict"],
        )
        result = self.catalog.execute_skill("bad-shape-skill", {"task": "x"})
        self.assertFalse(result["success"])
        self.assertIn("expected a dict", result["error"])

    def test_handler_reporting_an_error_status_is_not_a_success(self) -> None:
        self.catalog.register_skill(
            _metadata("soft-failing-skill", ["softfail"]),
            handler=lambda context: {"status": "error", "reason": "input out of range"},
        )
        result = self.catalog.execute_skill("soft-failing-skill", {"task": "x"})
        self.assertFalse(result["success"])


class DeterministicHandlerTests(unittest.TestCase):
    """A code handler is only trusted if it passed its own tests."""

    def test_registered_handlers_pass_their_tests(self) -> None:
        report = self_test_report()
        attached = set(verified_handlers())
        for skill_name, result in report.items():
            if skill_name in ("registered", "candidates"):
                continue
            if skill_name in attached:
                self.assertEqual(result, "passed",
                                 f"{skill_name} is attached to a skill but its tests did not pass")

    def test_a_passing_handler_with_no_matching_skill_is_not_attached(self) -> None:
        """`binary-search-lower-bound` has no skill; attaching it anyway would lie."""
        catalog = SkillCatalog()
        catalog._load_deterministic_handlers()
        self.assertNotIn("binary-search-lower-bound", catalog._handlers)
        # The catalog's BST skill is a different algorithm and must not get it.
        self.assertNotIn("binary-search-tree-avl-balance", catalog._handlers)

    def test_attached_handlers_compute_the_right_answers(self) -> None:
        catalog = SkillCatalog()
        result = catalog.execute_skill("levenshtein-distance-dp",
                                       {"a": "kitten", "b": "sitting"})
        self.assertTrue(result["success"])
        self.assertEqual(result["execution_mode"], "handler")
        self.assertEqual(result["distance"], 3)

    def test_mst_refuses_a_disconnected_graph(self) -> None:
        catalog = SkillCatalog()
        result = catalog.execute_skill(
            "kruskal-minimum-spanning-tree",
            {"nodes": ["A", "B", "C"], "edges": [{"u": "A", "v": "B", "weight": 1}]},
        )
        self.assertFalse(result["success"])
        self.assertIn("disconnected", result["error"])

    def test_every_handler_has_tests(self) -> None:
        self.assertTrue(HANDLER_TESTS)


class PersonaSkillTests(unittest.TestCase):

    def test_personas_load_into_the_catalog(self) -> None:
        catalog = SkillCatalog()
        added = catalog.load_personas()
        self.assertGreater(added, 0)
        self.assertEqual(catalog.load_personas(), 0, "loading twice must be a no-op")
        self.assertIn("persona", catalog.get_stats()["domain_breakdown"])

    def test_a_persona_carries_its_own_instructions(self) -> None:
        catalog = SkillCatalog()
        catalog.load_personas()
        skill = catalog.get_skill("agent_security_engineer")
        self.assertIsNotNone(skill)
        if skill is None:
            return
        self.assertEqual(skill.domain, "persona")
        # Its constraints and examples must survive into the prompt, otherwise the
        # persona is a name with nothing behind it.
        self.assertIn("CONSTRAINTS", skill.prompt_template)
        self.assertIn("WORKED EXAMPLES", skill.prompt_template)

    def test_personas_are_searchable(self) -> None:
        catalog = SkillCatalog()
        catalog.load_personas()
        found = catalog.best_skill("find a zero day exploit")
        self.assertIsNotNone(found)
        self.assertEqual(found.name if found else "", "agent_zero_day_hunter")

    def test_frontmatter_without_a_system_prompt_still_loads(self) -> None:
        """Only one bundled persona has a system_prompt; the rest are not empty."""
        catalog = SkillCatalog()
        catalog.load_personas()
        personas = catalog.list_skills(domain="persona")
        self.assertGreater(len(personas), 1)
        for skill in personas:
            self.assertNotIn("(this persona file carried no instruction content)",
                             skill.prompt_template,
                             f"{skill.name} produced an empty instruction block")

    def test_malformed_frontmatter_is_not_fatal(self) -> None:
        meta, body = split_frontmatter("no frontmatter here")
        self.assertEqual(meta, {})
        self.assertEqual(body, "no frontmatter here")


class DomainSkillTests(unittest.TestCase):
    """The vertical skills are in the catalog, attached, and compute rightly.

    Each handler already passed its own tests inside the self-test; these check
    the wiring -- that the catalog carries the skill, that a handler is attached
    to it, and that the attached handler answers through `execute_skill` -- with
    one concrete computation per vertical so a wiring break shows up as a wrong
    number rather than a missing test.
    """

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_declared_domain_skills_are_all_in_the_catalog(self) -> None:
        from saleha.core.skills import domains

        missing = domains.skills_missing_from(self.catalog)
        self.assertEqual(missing, [], f"declared but not catalogued: {missing}")

    def test_handlers_are_never_attached_without_a_skill(self) -> None:
        report = self_test_report(self.catalog)
        for skill_name, result in report.items():
            if skill_name in ("registered", "candidates") or result == "passed":
                continue
            self.assertNotIn(
                skill_name, self.catalog._handlers,
                f"{skill_name} did not pass but is attached: {result}")

    def test_binary_search_handler_stays_detached(self) -> None:
        catalog = SkillCatalog()
        catalog._load_deterministic_handlers()
        self.assertNotIn("binary-search-lower-bound", catalog._handlers)

    def test_hipaa_deidentification(self) -> None:
        result = self.catalog.execute_skill(
            "hipaa-safe-harbor-deidentify",
            {"text": "John Smith, SSN 123-45-6789, DOB 03/14/1975, "
                     "phone (555) 123-4567."})
        self.assertTrue(result["success"])
        self.assertEqual(result["execution_mode"], "handler")
        for secret in ("John Smith", "123-45-6789", "03/14/1975", "555) 123-4567"):
            self.assertNotIn(secret, result["redacted_text"], secret)

    def test_a_three_word_name_is_fully_removed(self) -> None:
        # A two-word match on "Patient John Smith" once left "Smith" standing.
        result = self.catalog.execute_skill(
            "hipaa-safe-harbor-deidentify",
            {"text": "Patient John Smith was seen."})
        self.assertNotIn("Smith", result["redacted_text"])

    def test_ledger_names_the_unbalanced_entry(self) -> None:
        result = self.catalog.execute_skill(
            "double-entry-accounting-ledger",
            {"entries": [{"id": "ok", "debit": 50, "credit": 50},
                          {"id": "off", "debit": 70, "credit": 30}]})
        self.assertTrue(result["success"])
        self.assertFalse(result["balanced"])
        self.assertEqual(result["unbalanced_entries"], ["off"])

    def test_order_total(self) -> None:
        result = self.catalog.execute_skill(
            "order-total-discount-tax-calculator",
            {"items": [{"quantity": 2, "unit_price": 10}], "tax_rate": 10,
             "discount_rate": 10})
        self.assertTrue(result["success"])
        self.assertEqual(result["total"], 19.8)

    def test_unused_imports(self) -> None:
        result = self.catalog.execute_skill(
            "unused-import-pruner-ast",
            {"source": "import os\n\nprint('hi')\n"})
        self.assertTrue(result["success"])
        self.assertEqual(result["unused_count"], 1)
        self.assertEqual(result["unused"][0]["name"], "os")

    def test_secret_scanner(self) -> None:
        result = self.catalog.execute_skill(
            "hardcoded-secret-scanner",
            {"text": "key = AKIAIOSFODNN7EXAMPLE"})
        self.assertTrue(result["success"])
        self.assertIn("aws_access_key_id", result["kinds_found"])
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", result["redacted_text"])

    def test_over_ceiling_dose_is_refused(self) -> None:
        result = self.catalog.execute_skill(
            "clinical-dosage-weight-calculator",
            {"weight_kg": 90, "dose_mg_per_kg": 15, "max_dose_mg": 1000})
        self.assertTrue(result["success"])
        self.assertTrue(result["refused"])


class SkillExportTests(unittest.TestCase):
    """A Saleha skill must leave this repository as a standard Agent Skill.

    Agent Skills is an open standard now, so `SKILL.md` here follows that spec:
    a kebab-case name matching the directory, a non-empty description of what
    and when, and the handler's proven code under `scripts/` when there is one.
    A skill that violates the spec is not written at all; the issues are
    reported so a directory that looks portable but is not never ships.
    """

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_a_handler_skill_exports_skillspec_shape(self) -> None:
        import tempfile
        from pathlib import Path

        from saleha.core.skills import skill_export as exporter

        skill = self.catalog.get_skill("order-total-discount-tax-calculator")
        self.assertIsNotNone(skill)
        if skill is None:
            return
        with tempfile.TemporaryDirectory() as tmp:
            result = exporter.export_skill(skill, "handler", Path(tmp),
                                           handler_source="# proof\nHANDLER = order_total\n")
            self.assertTrue(result["written"])
            self.assertIn("SKILL.md", result["files"])
            self.assertIn("scripts/handler.py", result["files"])
            body = (Path(result["directory"]) / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(body.startswith("---\nname: order-total-discount-tax-calculator\n"))
            self.assertIn("description:", body)
            self.assertIn("## When to use", body)
            self.assertIn("## Honesty rule", body)

    def test_a_model_skill_exports_instructions_not_scripts(self) -> None:
        import tempfile
        from pathlib import Path

        from saleha.core.skills import skill_export as exporter

        skill = self.catalog.get_skill("react-component-scaffold")
        self.assertIsNotNone(skill)
        if skill is None:
            return
        with tempfile.TemporaryDirectory() as tmp:
            result = exporter.export_skill(skill, "model", Path(tmp))
            self.assertTrue(result["written"])
            self.assertIn("SKILL.md", result["files"])
            self.assertNotIn("scripts/handler.py", result["files"])
            body = (Path(result["directory"]) / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("## Instructions", body)

    def test_a_spec_violating_name_is_not_exported(self) -> None:
        import tempfile
        from pathlib import Path

        from saleha.core.skills import skill_export as exporter

        self.catalog.load_personas()
        skill = self.catalog.get_skill("agent_sde")
        self.assertIsNotNone(skill)
        if skill is None:
            return
        with tempfile.TemporaryDirectory() as tmp:
            result = exporter.export_skill(skill, "model", Path(tmp))
            self.assertFalse(result["written"])
            self.assertTrue(result["issues"])
            self.assertFalse(list(Path(tmp).glob("agent_sde/SKILL.md")))

    def test_an_empty_description_is_not_exported(self) -> None:
        import tempfile
        from pathlib import Path

        from saleha.core.skills import skill_export as exporter

        skill = _metadata("fine-name", ["x"])
        skill.description = "   "
        with tempfile.TemporaryDirectory() as tmp:
            result = exporter.export_skill(skill, "model", Path(tmp))
            self.assertFalse(result["written"])
            self.assertTrue(any("description" in issue for issue in result["issues"]))

    def test_a_double_hyphen_name_is_not_exported(self) -> None:
        from saleha.core.skills import skill_export as exporter

        skill = _metadata("bad--name", ["x"])
        self.assertTrue(exporter.validate_for_export(skill))

    def test_exported_handler_runs_standalone(self) -> None:
        """The scripts/ bundle is importable and answers without the catalog."""
        import json

        from saleha.core.skills.domains.business import order_total

        request = {"items": [{"quantity": 2, "unit_price": 10}], "tax_rate": 10}
        result = order_total(request)
        self.assertEqual(result["total"], 22.0)
        # And it round-trips through JSON, which is the export contract.
        self.assertEqual(json.loads(json.dumps(result, default=str))["total"], 22.0)


if __name__ == "__main__":
    unittest.main()