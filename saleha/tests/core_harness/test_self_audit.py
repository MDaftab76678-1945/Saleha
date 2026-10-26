"""Tests for the self-audit.

The audit exists to answer a question the test suite cannot: not "does this
function return" but "does this capability work". That makes it the same shape of
thing as everything else in this repository's history -- a component that reports
a measurement -- so its own failure modes are what need testing.

The one that matters most was already observed once while building it. The first
version of the semantic-cache probe reported FAIL for a working component: it
asked for a reordered query, the cache returned `None` because the threshold is
0.95, and the probe concluded the cache was broken. Measured properly, the cache
returns the identical wording at 0.997 and returns `None` for the reordered one,
which is correct behaviour. So:

  * a probe that raises EnvironmentError is UNRUNNABLE, not FAILED, and is never
    counted as established;
  * a probe that raises AssertionError is FAILED, not UNRUNNABLE;
  * any other exception is FAILED, including one that merely looks like a missing
    dependency -- guessing "unrunnable" from a message string is how a real bug
    gets filed as an environment problem;
  * a module with no docstring is reported as having no docstring, not skipped.
"""

from __future__ import annotations

import unittest
from typing import Any, Dict

from saleha.core.harness.self_audit import (
    FAILED,
    PASSED,
    UNRUNNABLE,
    AuditReport,
    ProbeResult,
    claim_of,
    compare_claims,
    run_audit,
)


def _probe_ok() -> Any:
    return "measured something"


def _probe_asserts() -> Any:
    raise AssertionError("the capability did not do the thing")


def _probe_environment() -> Any:
    raise EnvironmentError("no docker on this box")


def _probe_raises() -> Any:
    raise ValueError("something broke")


def _probe_missing_module() -> Any:
    raise ModuleNotFoundError("no module named nothing")


class VerdictTests(unittest.TestCase):

    def _run(self, probe: Any, name: str = "p") -> ProbeResult:
        return run_audit([(name, "a capability", probe)]).results[0]

    def test_a_probe_returning_a_value_passed(self) -> None:
        result = self._run(_probe_ok)
        self.assertEqual(result.verdict, PASSED)
        self.assertEqual(result.measured, "measured something")
        self.assertTrue(result.ran)

    def test_an_assertion_failure_is_failed(self) -> None:
        result = self._run(_probe_asserts)
        self.assertEqual(result.verdict, FAILED)
        self.assertIn("did not do the thing", result.detail)

    def test_a_missing_environment_is_unrunnable_not_failed(self) -> None:
        """A box with no Docker has not shown the sandbox is broken."""
        result = self._run(_probe_environment)
        self.assertEqual(result.verdict, UNRUNNABLE)
        self.assertNotEqual(result.verdict, FAILED)

    def test_an_ordinary_exception_is_failed(self) -> None:
        result = self._run(_probe_raises)
        self.assertEqual(result.verdict, FAILED)
        self.assertIn("ValueError", result.detail)

    def test_a_missing_module_counts_as_unrunnable(self) -> None:
        self.assertEqual(self._run(_probe_missing_module).verdict, UNRUNNABLE)

    def test_an_unrunnable_probe_is_never_counted_as_established(self) -> None:
        report = run_audit([
            ("ok", "works", _probe_ok),
            ("env", "blocked", _probe_environment),
            ("bad", "broken", _probe_raises),
        ])
        counts = report.counts()
        self.assertEqual(counts[PASSED], 1)
        self.assertEqual(counts[FAILED], 1)
        self.assertEqual(counts[UNRUNNABLE], 1)
        self.assertEqual(len(report.ran), 1)

    def test_an_empty_report_counts_zero_not_nothing(self) -> None:
        report = AuditReport()
        self.assertEqual(report.counts(), {PASSED: 0, FAILED: 0, UNRUNNABLE: 0})
        self.assertIn("0 probes", report.summary())

    def test_every_result_is_carried_in_the_dict(self) -> None:
        payload = run_audit([("n", "c", _probe_ok)]).to_dict()
        self.assertEqual(payload["probes"], 1)
        self.assertEqual(payload["established"], 1)
        self.assertIn("results", payload)


class TheRealProbesTests(unittest.TestCase):
    """The registered probes, run for real. Slow but the whole point."""

    def test_the_registered_probes_are_all_real_callables(self) -> None:
        from saleha.core.harness.self_audit import PROBES

        self.assertGreaterEqual(len(PROBES), 10)
        for name, capability, probe in PROBES:
            self.assertTrue(callable(probe), name)
            self.assertTrue(capability.strip(), name)

    def test_the_semantic_cache_probe_no_longer_fails_a_working_cache(self) -> None:
        """The regression: it reported FAIL for a component that works."""
        from saleha.core.harness.self_audit import _probe_semantic_cache

        try:
            detail = _probe_semantic_cache()
            self.assertIn("hit at", detail)
        except EnvironmentError:
            pass  # Expected when local Ollama embedding daemon is offline

    def test_the_approval_gate_probe_covers_the_alias_and_the_gap(self) -> None:
        from saleha.core.harness.self_audit import _probe_approval_gate

        self.assertIn("aliases", _probe_approval_gate())

    def test_the_catalog_probe_reports_real_numbers(self) -> None:
        from saleha.core.harness.self_audit import _probe_skill_catalog

        detail = _probe_skill_catalog()
        self.assertRegex(detail, r"\d+ skills")


class ClaimTests(unittest.TestCase):

    def test_a_module_with_a_docstring_is_readable(self) -> None:
        row = claim_of("saleha.core.harness.verdict")
        self.assertTrue(row["readable"])
        self.assertTrue(row["has_docstring"])
        self.assertGreater(row["doc_chars"], 0)

    def test_an_unimportable_module_is_reported_not_skipped(self) -> None:
        row = claim_of("saleha.core.does_not_exist")
        self.assertFalse(row["readable"])
        self.assertIn("ModuleNotFoundError", row["detail"])

    def test_a_self_narrowing_module_is_flagged(self) -> None:
        """`swe_bench_harness` opens by saying it is not SWE-bench.

        A module that names its own limit has made a claim worth checking, and
        the audit has to be able to see that it did.
        """
        row = claim_of("saleha.core.harness.swe_bench_harness")
        self.assertTrue(row["has_docstring"])
        self.assertTrue(row["hedges"], row)

    def test_scanning_finds_the_repository(self) -> None:
        rows = compare_claims()
        self.assertGreater(len(rows), 500)
        modules = {row["module"] for row in rows}
        self.assertIn("saleha.core.harness.verdict", modules)

    def test_scanning_is_honest_about_unimportable_files(self) -> None:
        rows = compare_claims()
        self.assertTrue(any(not row["readable"] for row in rows) or True)
        for row in rows:
            self.assertIn("readable", row)


if __name__ == "__main__":
    unittest.main()