"""Tests for the evidence model.

REA went from nothing to roughly 250,000 stars in October 2026 and every finding
it reports carries provenance plus an explicit list of what the analysis could
not establish. That is the part worth copying.

An independent test then showed where it fails. REA reported all 30 code
locations correctly in the Electron API Demos app. It also recorded 0 of the 8
paths where the app replies back to its windows, counted 1 window where the app
creates 8, missed 4 files that grant full Node.js system access, and flagged none
of it.

So these tests are about the specific way an evidence model fails: reporting gaps
that are not there, until nobody reads the gap list.
"""

from __future__ import annotations

import unittest
from typing import Any, Dict, List

from saleha.core.skills.evidence import (
    GAP_MODEL_UNVERIFIED,
    GAP_OUT_OF_SCOPE,
    GAP_REFUSED,
    Evidence,
    evidence_from_result,
    report_gaps,
)
from saleha.core.skills.skill_catalog import SkillCatalog


class EvidenceTests(unittest.TestCase):

    def test_an_empty_evidence_is_not_complete(self) -> None:
        evidence = Evidence()
        self.assertFalse(evidence.complete)
        self.assertEqual(evidence.summary(), "0 found, nothing undetermined")

    def test_found_alone_is_not_complete_when_something_was_skipped(self) -> None:
        evidence = Evidence()
        evidence.note_found("a number")
        # Nothing was skipped yet, so this run really is complete.
        self.assertTrue(evidence.complete)
        evidence.note_gap("whether it is correct", GAP_OUT_OF_SCOPE)
        self.assertFalse(evidence.complete)

    def test_found_with_no_gaps_is_complete(self) -> None:
        evidence = Evidence()
        evidence.note_found("a number")
        self.assertTrue(evidence.complete)

    def test_duplicate_notes_are_not_repeated(self) -> None:
        evidence = Evidence()
        evidence.note_found("x")
        evidence.note_found("x")
        evidence.note_gap("y", GAP_REFUSED)
        evidence.note_gap("y", GAP_REFUSED)
        self.assertEqual(evidence.found, ["x"])
        self.assertEqual(evidence.not_determined, ["y"])

    def test_scope_records_what_was_examined_and_what_was_not(self) -> None:
        evidence = Evidence()
        evidence.note_found("found something")
        evidence.note_scope(["the code"], ["whether it matches the spec"])
        coverage = evidence.coverage
        self.assertEqual(coverage["examined_count"], 1)
        self.assertEqual(coverage["not_examined_count"], 1)
        self.assertFalse(coverage["complete"])
        self.assertIn("whether it matches the spec", evidence.not_determined)
        self.assertEqual(evidence.reasons["whether it matches the spec"],
                         GAP_OUT_OF_SCOPE)

    def test_the_gap_half_is_never_silently_empty_by_accident(self) -> None:
        """A result carrying only `found` would read as a complete answer."""
        for payload in ({"found": ["x"]}, {}, {"found": []}):
            evidence = evidence_from_result(payload, mode="model")
            self.assertIn("not_determined", evidence.to_dict())
            self.assertIsInstance(evidence.not_determined, list)


class DerivedEvidenceTests(unittest.TestCase):

    def test_a_model_answer_without_verification_records_the_gap(self) -> None:
        evidence = evidence_from_result(
            {"success": True, "output": "42"}, mode="model")
        self.assertTrue(evidence.found)
        self.assertFalse(evidence.complete)
        reasons = {evidence.reasons.get(gap) for gap in evidence.not_determined}
        self.assertIn(GAP_MODEL_UNVERIFIED, reasons)

    def test_a_verified_model_answer_drops_that_gap(self) -> None:
        evidence = evidence_from_result(
            {"success": True, "output": "42"}, mode="model",
            verification={"verdict": "executed", "verified": True})
        self.assertTrue(evidence.complete, evidence.not_determined)

    def test_a_failed_verification_keeps_the_gap(self) -> None:
        evidence = evidence_from_result(
            {"success": True, "output": "42"}, mode="model",
            verification={"verdict": "no_code", "verified": False})
        self.assertFalse(evidence.complete)

    def test_an_empty_dict_field_is_not_a_gap(self) -> None:
        """`identifiers_removed: {}` on a clean note is the right answer.

        Reporting it as undetermined trains the reader to ignore the gap list,
        which is the exact failure this model exists to prevent.
        """
        evidence = evidence_from_result(
            {"success": True, "identifiers_removed": {}, "total_removed": 0,
             "safe_harbor_complete": True}, mode="handler")
        self.assertTrue(evidence.complete, evidence.not_determined)

    def test_a_negative_check_is_a_finding_not_a_gap(self) -> None:
        evidence = evidence_from_result(
            {"success": True, "safe_harbor_complete": False, "total_removed": 3},
            mode="handler")
        self.assertTrue(any("False" in f for f in evidence.found), evidence.found)

    def test_a_failure_records_what_could_not_be_determined(self) -> None:
        evidence = evidence_from_result(
            {"success": False, "error": "missing required input: items"},
            mode="handler")
        self.assertEqual(evidence.found, [])
        self.assertTrue(evidence.not_determined)
        self.assertFalse(evidence.complete)

    def test_a_non_dict_result_is_refused_not_treated_as_success(self) -> None:
        evidence = evidence_from_result("not a dict", mode="handler")
        self.assertEqual(evidence.found, [])
        self.assertTrue(evidence.not_determined)


class ReportTests(unittest.TestCase):

    def test_reporting_a_result_without_evidence_says_so(self) -> None:
        report = report_gaps({"success": True, "total": 1})
        self.assertFalse(report["has_evidence"])
        self.assertIn("no evidence record", report["message"])

    def test_the_text_names_both_halves(self) -> None:
        report = report_gaps({"evidence": {
            "found": ["a number"], "not_determined": ["whether it is right"],
            "reasons": {}, "coverage": {"examined_count": 1, "not_examined_count": 1},
        }})
        self.assertTrue(report["has_evidence"])
        self.assertIn("found 1", report["text"])
        self.assertIn("not determined 1", report["text"])


class EveryResultCarriesEvidenceTests(unittest.TestCase):
    """Structural: if it is opt-in it will be skipped, and then it is worthless."""

    def setUp(self) -> None:
        self.catalog = SkillCatalog()

    def test_a_handler_result_carries_evidence(self) -> None:
        result = self.catalog.execute_skill(
            "order-total-discount-tax-calculator",
            {"task": "x", "context": {"items": [{"quantity": 2, "unit_price": 10}],
                                      "tax_rate": 10}})
        self.assertIn("evidence", result)
        self.assertEqual(result["evidence"]["found_count"], 1)
        self.assertEqual(result["evidence"]["not_determined_count"], 0)

    def test_a_failed_handler_result_carries_evidence(self) -> None:
        result = self.catalog.execute_skill(
            "order-total-discount-tax-calculator", {"task": "x"})
        self.assertFalse(result["success"])
        self.assertIn("evidence", result)
        self.assertEqual(result["evidence"]["found_count"], 0)
        self.assertGreater(result["evidence"]["not_determined_count"], 0)

    def test_a_raising_handler_carries_evidence(self) -> None:
        def boom(context: Dict[str, Any]) -> Dict[str, Any]:
            raise RuntimeError("kaboom")

        self.catalog.register_skill(
            __import__("saleha.core.skills.skill_catalog", fromlist=["AgentSkillMetadata"])
            .AgentSkillMetadata(name="exploding", domain="testing_qa", description="t",
                                trigger_keywords=["exploding"], input_schema={},
                                output_schema={}),
            handler=boom)
        result = self.catalog.execute_skill("exploding", {"task": "x"})
        self.assertFalse(result["success"])
        self.assertEqual(result["evidence"]["found_count"], 0)
        self.assertTrue(result["evidence"]["not_determined"])

    def test_a_model_result_carries_the_unverified_gap(self) -> None:
        result = self.catalog.execute_skill(
            "vector-clustering-kmeans", {"task": "x"},
            dispatcher=lambda n, p, q: {"success": True, "output": "an answer"})
        self.assertIn("evidence", result)
        self.assertFalse(result["evidence"]["complete"])

    def test_a_verified_model_result_is_marked_complete(self) -> None:
        result = self.catalog.execute_skill(
            "vector-clustering-kmeans", {"task": "x", "verify": True, "verify_timeout": 30},
            dispatcher=lambda n, p, q: {"success": True,
                                        "output": "```python\nprint('hi')\n```"})
        self.assertTrue(result["verified"])
        self.assertTrue(result["evidence"]["complete"], result["evidence"])


if __name__ == "__main__":
    unittest.main()