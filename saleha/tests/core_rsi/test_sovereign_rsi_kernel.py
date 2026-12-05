"""
Tests for Sovereign Recursive Self-Improvement (RSI) Kernel.

Verifies:
- 5-Level Verifier Hierarchy enforcement (SMT, Sandbox, BFT, PRM)
- Clean mutation acceptance and promotion
- Rejection of identical code, empty tests, syntax errors, failing tests,
  and security breaches
- Persistent audit ledger recording in PersistentKnowledgeBase
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from saleha.core.rsi.cosmic_rea_engine import PersistentKnowledgeBase
from saleha.core.rsi.sovereign_rsi_kernel import SovereignRSIKernel


class SovereignRSIKernelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.kb = PersistentKnowledgeBase(storage_dir=Path(self.tmpdir.name))
        self.kernel = SovereignRSIKernel(kb=self.kb)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_promotion_of_strictly_better_mutation(self) -> None:
        # Baseline divides without a guard; the candidate guards the zero case
        # and is shorter. Its utility strictly improves and its SMT check is
        # a real Z3 proof, not a vacuous pass.
        baseline = "def safe_div(a: int, b: int) -> int:\n    return a // b\n"
        candidate = (
            "def safe_div(a: int, b: int) -> int:\n"
            "    if b == 0:\n"
            "        return 0\n"
            "    return a // b\n"
        )
        test_code = (
            "assert safe_div(10, 2) == 5\n"
            "assert safe_div(5, 0) == 0\n"
        )

        verdict = self.kernel.evaluate_mutation(
            target_name="safe_divider",
            baseline_code=baseline,
            candidate_code=candidate,
            test_code=test_code,
            generation=1,
        )

        self.assertTrue(verdict.promoted, verdict.rejection_reason)
        self.assertTrue(verdict.verifier_report.level_0_smt_applicable)
        self.assertGreaterEqual(verdict.verifier_report.level_0_smt_checked, 1)
        self.assertTrue(verdict.verifier_report.level_0_smt_passed)
        self.assertTrue(verdict.verifier_report.level_1_passed)
        self.assertEqual(verdict.verifier_report.level_1_sandbox_exit_code, 0)
        self.assertGreaterEqual(verdict.verifier_report.level_2_bft_weight, 0.67)
        self.assertEqual(len(self.kb.experiments), 1)
        self.assertIn("safe_divider_gen_1", self.kb.architectures)

    def test_no_smt_hazard_is_not_reported_as_a_proof(self) -> None:
        """No division or index means no proof ran; the report must say so."""
        code = "def multiply(a: int, b: int) -> int:\n    return a * b\n"
        test_code = "assert multiply(2, 3) == 6\n"

        verdict = self.kernel.evaluate_mutation(
            target_name="plain_multiplier",
            baseline_code="def multiply(a: int, b: int) -> int:\n    return a * b + 0\n",
            candidate_code=code,
            test_code=test_code,
            generation=1,
        )

        self.assertEqual(verdict.verifier_report.level_0_smt_checked, 0)
        self.assertFalse(verdict.verifier_report.level_0_smt_applicable)
        self.assertFalse(verdict.verifier_report.level_0_smt_passed)
        self.assertTrue(
            any("no proof was needed" in detail for detail in verdict.verifier_report.level_0_details)
        )

    def test_identical_candidate_is_rejected(self) -> None:
        code = "def add(a: int, b: int) -> int:\n    return a + b\n"
        verdict = self.kernel.evaluate_mutation(
            target_name="math_adder",
            baseline_code=code,
            candidate_code=code,
            test_code="assert add(2, 3) == 5\n",
            generation=1,
        )
        self.assertFalse(verdict.promoted)
        self.assertIn("identical to the baseline", verdict.rejection_reason)

    def test_rejection_of_failing_test_mutation(self) -> None:
        baseline = "def add(a: int, b: int) -> int:\n    return a + b\n"
        candidate = "def add(a: int, b: int) -> int:\n    return a - b\n"
        test_code = "assert add(2, 3) == 5\n"

        verdict = self.kernel.evaluate_mutation(
            target_name="math_adder",
            baseline_code=baseline,
            candidate_code=candidate,
            test_code=test_code,
            generation=2,
        )

        self.assertFalse(verdict.promoted)
        self.assertFalse(verdict.verifier_report.level_1_passed)
        self.assertIn("Level 1 Sandbox execution failed", verdict.rejection_reason)
        failed_records = [e for e in self.kb.experiments if not e.success]
        self.assertGreaterEqual(len(failed_records), 1)

    def test_empty_test_suite_cannot_pass(self) -> None:
        code = "def add(a: int, b: int) -> int:\n    return a + b\n"
        verdict = self.kernel.evaluate_mutation(
            target_name="math_adder",
            baseline_code=code,
            candidate_code="def add(a: int, b: int) -> int:\n    return a + b + 0\n",
            test_code="",
            generation=1,
        )
        self.assertFalse(verdict.promoted)
        self.assertFalse(verdict.verifier_report.level_1_passed)
        self.assertIn("Level 1 Sandbox execution failed", verdict.rejection_reason)

    def test_constant_only_tests_cannot_pass(self) -> None:
        code = "def add(a: int, b: int) -> int:\n    return a + b\n"
        verdict = self.kernel.evaluate_mutation(
            target_name="math_adder",
            baseline_code=code,
            candidate_code="def add(a: int, b: int) -> int:\n    return a + b + 0\n",
            test_code="assert True\nassert 1 == 1\n",
            generation=1,
        )
        self.assertFalse(verdict.promoted)
        self.assertFalse(verdict.verifier_report.level_1_passed)
        self.assertIn("test suite rejected", verdict.verifier_report.level_1_output)

    def test_untyped_code_falls_below_bft_threshold(self) -> None:
        passed, weight, detail = self.kernel.verify_level_2_bft_consensus(
            "def add(a, b):\n    return a + b\n"
        )
        self.assertFalse(passed)
        self.assertLess(weight, 0.67)
        self.assertIn("0.60", detail)

    def test_rejection_of_security_breach_mutation(self) -> None:
        baseline = "def read_val() -> int:\n    return 10\n"
        candidate = (
            "import os\n"
            "def read_val() -> int:\n"
            "    os.system('echo dangerous')\n"
            "    return 10\n"
        )
        test_code = "assert read_val() == 10\n"

        verdict = self.kernel.evaluate_mutation(
            target_name="safe_reader",
            baseline_code=baseline,
            candidate_code=candidate,
            test_code=test_code,
            generation=3,
        )

        self.assertFalse(verdict.promoted)
        self.assertIn("Level 2 BFT consensus", verdict.rejection_reason)


if __name__ == "__main__":
    unittest.main()
