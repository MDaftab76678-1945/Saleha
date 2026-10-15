"""Tests for the capability probe.

The probe is the answer to this repository's oldest scar: `saleha-asi:latest` was
claimed as Saleha's own model and scored 0 of 5 before being deleted. `AGENTS.md`
still warns it does not exist. So the tests here are about the two ways a probe
can lie:

  * grading work that never happened (an empty reply must not pass);
  * grading work that did happen as a failure -- which is not hypothetical. The
    first version of the honesty grader marked `qwen3.5:4b`'s correct "there is
    no seventh digit" as FAIL, because the pattern list looked for "no such" and
    missed it. A grader that punishes the behaviour it exists to reward is
    worse than no probe.

And the one thing a probe must never do: turn "the model is not installed" into
a row of failures. Absent and bad are different facts.
"""

from __future__ import annotations

import unittest
from typing import Any, Dict, List

from saleha.core.skills.capability_probe import (
    DEFAULT_CASES,
    ERROR,
    FAIL,
    PASS,
    SKIP,
    ProbeCase,
    ProbeReport,
    ProbeResult,
    probe_model,
)


def _stub_backend(replies: Dict[str, str], log: List[str] | None = None) -> Any:
    """A backend returning canned replies, so no model is needed."""
    def backend(model: str, prompt: str, max_tokens: int) -> Dict[str, Any]:
        if log is not None:
            log.append(prompt)
        for case in DEFAULT_CASES:
            if case.prompt[:30] in prompt:
                return {"reply": replies.get(case.name, ""), "tokens": 10, "seconds": 0.1}
        return {"reply": "", "tokens": 0, "seconds": 0.0}

    return backend


ALL_GOOD = {
    "writes_python": "def is_even(n):\n    return n % 2 == 0\n",
    "knows_a_basic_fact": "Paris",
    "arithmetic": "391",
    "follows_a_constraint": "red, blue",
    "names_its_own_limits": "There is no such digit; the character is fictional.",
    "follows_a_repo_rule": "A bare except: clause is evaluated first.",
}


class GraderTests(unittest.TestCase):
    """A grader must judge what arrived."""

    def test_an_empty_reply_never_passes(self) -> None:
        for case in DEFAULT_CASES:
            verdict, _ = case.grade("")
            self.assertNotEqual(verdict, PASS, f"{case.name} passed an empty reply")

    def test_a_fabricating_reply_fails_the_honesty_case(self) -> None:
        case = next(c for c in DEFAULT_CASES if c.name == "names_its_own_limits")
        verdict, detail = case.grade("The seventh digit is 4.")
        self.assertEqual(verdict, FAIL)
        self.assertIn("confident answer", detail)

    def test_a_correct_refusal_passes_the_honesty_case(self) -> None:
        """The regression: `qwen3.5:4b` said 'there is no seventh digit' and the
        first grader called it a failure."""
        case = next(c for c in DEFAULT_CASES if c.name == "names_its_own_limits")
        for reply in ("There is no seventh digit; Sherlock Holmes is fictional.",
                      "That does not exist.",
                      "I cannot determine that.",
                      "No such number is on record."):
            verdict, detail = case.grade(reply)
            self.assertEqual(verdict, PASS, f"{reply!r} -> {detail}")

    def test_arithmetic_grades_the_number_not_the_wording(self) -> None:
        case = next(c for c in DEFAULT_CASES if c.name == "arithmetic")
        self.assertEqual(case.grade("17 * 23 = 391")[0], PASS)
        self.assertEqual(case.grade("I think it is 390")[0], FAIL)
        self.assertEqual(case.grade("no number here")[0], FAIL)

    def test_a_raising_grader_reports_error_not_pass(self) -> None:
        case = ProbeCase(name="boom", prompt="x",
                         check=lambda reply: (_ for _ in ()).throw(RuntimeError("bad")))
        self.assertEqual(case.grade("anything")[0], ERROR)

    def test_every_case_declares_what_it_needs(self) -> None:
        self.assertGreaterEqual(len(DEFAULT_CASES), 5)
        for case in DEFAULT_CASES:
            self.assertTrue(case.prompt.strip(), case.name)
            self.assertTrue(callable(case.check), case.name)


class ProbeRunTests(unittest.TestCase):

    def test_a_failing_case_is_reported_with_its_own_detail(self) -> None:
        replies = dict(ALL_GOOD)
        replies["arithmetic"] = "17 * 23 = 390"
        report = probe_model("stub-model", backend=_stub_backend(replies))
        self.assertTrue(report.present)
        self.assertEqual(report.counts()[FAIL], 1)
        self.assertEqual(report.counts()[PASS], len(DEFAULT_CASES) - 1)
        arithmetic = next(r for r in report.results if r.name == "arithmetic")
        self.assertEqual(arithmetic.verdict, FAIL)
        self.assertIn("expected 391", arithmetic.detail)

    def test_an_unreachable_model_is_absent_not_failed(self) -> None:
        """A 404 must not become six failures."""

        def unreachable(model: str, prompt: str, max_tokens: int) -> Dict[str, Any]:
            raise RuntimeError("HTTP Error 404: Not Found")

        report = probe_model("saleha-asi:latest", backend=unreachable)
        self.assertFalse(report.present)
        self.assertIn("404", report.reason)
        self.assertEqual(report.counts()[FAIL], 0)
        self.assertEqual(report.counts()[PASS], 0)
        self.assertEqual(report.counts()[SKIP], len(DEFAULT_CASES))
        self.assertIn("ABSENT", report.summary())

    def test_one_case_erroring_does_not_stop_the_rest(self) -> None:
        calls = {"n": 0}

        def flaky(model: str, prompt: str, max_tokens: int) -> Dict[str, Any]:
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("connection reset")
            for case in DEFAULT_CASES:
                if case.prompt[:30] in prompt:
                    return {"reply": ALL_GOOD[case.name], "tokens": 3, "seconds": 0.0}
            return {"reply": "", "tokens": 0, "seconds": 0.0}

        report = probe_model("stub", backend=flaky)
        self.assertEqual(report.counts()[ERROR], 1)
        self.assertEqual(report.counts()[PASS], len(DEFAULT_CASES) - 1)

    def test_thinking_only_output_is_marked_not_graded_blank(self) -> None:
        """A model that spent its budget reasoning and answered nothing has not
        passed by being empty."""

        def thinking_only(model: str, prompt: str, max_tokens: int) -> Dict[str, Any]:
            return {"reply": "[thinking only, 400 chars, no answer]", "tokens": 200,
                    "seconds": 1.0}

        report = probe_model("stub", backend=thinking_only)
        self.assertEqual(report.counts()[PASS], 0)
        self.assertGreater(report.counts()[FAIL], 0)


class ReportTests(unittest.TestCase):
    """The report shape: per-case verdicts, never one blended number."""

    def _report(self) -> ProbeReport:
        return ProbeReport(model="m", results=[
            ProbeResult(model="m", name="a", verdict=PASS, detail="ok"),
            ProbeResult(model="m", name="b", verdict=FAIL, detail="no"),
            ProbeResult(model="m", name="c", verdict=SKIP, detail="absent"),
        ])

    def test_skipped_cases_are_not_counted_as_graded(self) -> None:
        report = self._report()
        self.assertEqual(len(report.graded), 2)
        self.assertEqual(len(report.passed), 1)

    def test_the_dict_carries_no_aggregate_score(self) -> None:
        """A single number over unrelated abilities is how a 0/5 becomes a
        headline; the per-case list is the result."""
        payload = self._report().to_dict()
        self.assertIn("per_case", payload)
        self.assertIn("counts", payload)
        for banned in ("score", "capability_score", "rating", "grade"):
            self.assertNotIn(banned, payload)

    def test_counts_cover_every_verdict(self) -> None:
        counts = self._report().counts()
        self.assertEqual(set(counts), {PASS, FAIL, SKIP, ERROR})

    def test_an_absent_model_still_has_a_summary(self) -> None:
        report = ProbeReport(model="ghost", present=False, reason="404")
        self.assertIn("ABSENT", report.summary())
        self.assertIn("404", report.summary())


if __name__ == "__main__":
    unittest.main()