"""
Tests for BenchLM.ai Unified Evaluation Suite.

The suite must grade the model's own generated code against hidden tests.
These tests use a deterministic fake model callable so the harness can be
exercised without Ollama; that fake is test data, not a benchmark score.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from saleha.core.harness.benchlm_suite import BenchLMSuite

CORRECT_REPLIES = {
    "coin_change": (
        "```python\n"
        "def coin_change(coins, amount):\n"
        "    dp = [amount + 1] * (amount + 1)\n"
        "    dp[0] = 0\n"
        "    for value in range(1, amount + 1):\n"
        "        for coin in coins:\n"
        "            if coin <= value:\n"
        "                dp[value] = min(dp[value], dp[value - coin] + 1)\n"
        "    return -1 if dp[amount] > amount else dp[amount]\n"
        "```\n"
    ),
    "merge_intervals": (
        "```python\n"
        "def merge_intervals(intervals):\n"
        "    ordered = sorted(intervals)\n"
        "    merged = []\n"
        "    for start, end in ordered:\n"
        "        if merged and start <= merged[-1][1]:\n"
        "            merged[-1][1] = max(merged[-1][1], end)\n"
        "        else:\n"
        "            merged.append([start, end])\n"
        "    return merged\n"
        "```\n"
    ),
    "calculate_mean": (
        "```python\n"
        "def calculate_mean(items: list[float]) -> float:\n"
        "    if not items:\n"
        "        return 0.0\n"
        "    return sum(items) / len(items)\n"
        "```\n"
    ),
    "safe_modular_inverse": (
        "```python\n"
        "def safe_modular_inverse(a: int, m: int) -> int:\n"
        "    assert m > 0\n"
        "    return a % m\n"
        "```\n"
    ),
}


def correct_model(prompt: str) -> str:
    for marker, reply in CORRECT_REPLIES.items():
        if marker in prompt:
            return reply
    return ""


def wrong_model(prompt: str) -> str:
    if "coin_change" in prompt:
        return "```python\ndef coin_change(coins, amount):\n    return 0\n```"
    if "merge_intervals" in prompt:
        return "```python\ndef merge_intervals(intervals):\n    return intervals\n```"
    if "calculate_mean" in prompt:
        return "```python\ndef calculate_mean(items):\n    return sum(items) / len(items)\n```"
    if "safe_modular_inverse" in prompt:
        return "```python\ndef safe_modular_inverse(a, m):\n    return a % m\n```"
    return ""


class BenchLMSuiteTests(unittest.TestCase):
    def test_terminal_bench_is_harness_check_not_model_accuracy(self) -> None:
        suite = BenchLMSuite(model_name="saleha:test_run", model_callable=correct_model)
        outcomes = suite.run_terminal_bench()
        self.assertEqual(len(outcomes), 2)
        for outcome in outcomes:
            self.assertTrue(outcome.passed, f"Task {outcome.task_id} failed: {outcome.details}")
            self.assertEqual(outcome.exit_code, 0)
            self.assertEqual(outcome.category, "harness_self_check")

    def test_livecode_bench_executes_model_generated_code(self) -> None:
        suite = BenchLMSuite(model_name="saleha:test_run", model_callable=correct_model)
        outcomes = suite.run_livecode_bench()
        self.assertEqual(len(outcomes), 2)
        for outcome in outcomes:
            self.assertTrue(outcome.passed, f"Task {outcome.task_id} failed: {outcome.details}")
            self.assertEqual(outcome.category, "livecode_bench")
            self.assertIn("def ", outcome.generated_code)

    def test_livecode_bench_fails_wrong_model_code(self) -> None:
        suite = BenchLMSuite(model_name="saleha:test_run", model_callable=wrong_model)
        outcomes = suite.run_livecode_bench()
        self.assertEqual(len(outcomes), 2)
        for outcome in outcomes:
            self.assertFalse(outcome.passed)
            self.assertIn("hidden test failed", outcome.details)

    def test_swe_bench_pro_executes_model_generated_code(self) -> None:
        suite = BenchLMSuite(model_name="saleha:test_run", model_callable=correct_model)
        outcomes = suite.run_swe_bench_pro()
        self.assertEqual(len(outcomes), 1)
        outcome = outcomes[0]
        self.assertTrue(outcome.passed, outcome.details)
        self.assertEqual(outcome.category, "swe_bench_pro")

    def test_aime_math_proves_model_generated_guard(self) -> None:
        suite = BenchLMSuite(model_name="saleha:test_run", model_callable=correct_model)
        outcomes = suite.run_aime_math_bench()
        self.assertEqual(len(outcomes), 1)
        outcome = outcomes[0]
        self.assertTrue(outcome.passed, outcome.details)
        self.assertEqual(outcome.category, "aime_math")
        self.assertIn("assert m > 0", outcome.generated_code)

    def test_no_model_call_means_did_not_run(self) -> None:
        suite = BenchLMSuite(model_name="saleha:test_run", model_callable=lambda prompt: "")
        report = suite.run_all()
        self.assertFalse(report.did_run)
        self.assertEqual(report.passed_tasks, 0)
        self.assertEqual(report.overall_accuracy, 0.0)
        self.assertIn("no model call succeeded", report.refusal_reason)

    def test_run_all_uses_model_calls_and_reports_harness_separately(self) -> None:
        suite = BenchLMSuite(model_name="saleha:test_run", model_callable=correct_model)
        report = suite.run_all()
        self.assertTrue(report.did_run)
        self.assertEqual(report.total_tasks, 4)
        self.assertEqual(report.passed_tasks, report.total_tasks)
        self.assertEqual(report.overall_accuracy, 1.0)
        self.assertEqual(len(report.harness_checks), 2)

        data = report.to_dict()
        self.assertEqual(data["platform"], "benchlm.ai")
        self.assertTrue(data["is_local_sovereign"])
        self.assertEqual(data["overall_accuracy_pct"], 100.0)
        self.assertIn("livecode_bench", data["category_scores"])
        self.assertIn("swe_bench_pro", data["category_scores"])
        self.assertIn("aime_math", data["category_scores"])
        # Terminal checks exercise the sandbox, not the model.
        self.assertNotIn("harness_self_check", data["category_scores"])

    def test_test_that_cannot_fail_is_a_harness_defect(self) -> None:
        unfalsifiable_task = {
            "task_id": "unfalsifiable",
            "prompt": "Write a function `f()` that returns 1.",
            "test": "assert True\n",
            "wrong_impl": "def f():\n    return 999\n",
        }
        with patch(
            "saleha.core.harness.benchlm_suite.LIVECODE_TASKS",
            [unfalsifiable_task],
        ):
            suite = BenchLMSuite(model_name="saleha:test_run", model_callable=correct_model)
            report = suite.run_all()

        self.assertFalse(report.did_run)
        self.assertIn("passes against deliberately wrong code", report.refusal_reason)
        refused = [o for o in report.task_outcomes if o.task_id == "unfalsifiable"]
        self.assertEqual(len(refused), 1)
        self.assertFalse(refused[0].passed)


if __name__ == "__main__":
    unittest.main()
