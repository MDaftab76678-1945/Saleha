"""`saleha benchmark-local` must pass its flags through and refuse honestly.

Pins three things the engine already guarantees but the CLI could silently
drop:

- `--preflight --suite hard` checks the 24-task hard suite, not the default
  12 (a preflight that always checks the wrong list reports "all tests can
  fail" while an unmeasurable suite runs).
- `--no-think` reaches `run_suite(think=...)`; without it a reasoning model
  burns its whole budget thinking and every call times out.
- a refused run (did_run=False) prints "Benchmark did not run" and exits 1
  instead of rendering a score panel.
"""

import unittest
from unittest import mock

from click.testing import CliRunner

from saleha.cli.commands import cli


class BenchmarkLocalCliTests(unittest.TestCase):

    def test_preflight_local_checks_the_12_task_suite(self) -> None:
        result = CliRunner().invoke(
            cli, ["benchmark-local", "--preflight", "--suite", "local"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("All 12 tests fail on wrong code", result.output)

    def test_preflight_hard_checks_the_hard_suite(self) -> None:
        result = CliRunner().invoke(
            cli, ["benchmark-local", "--preflight", "--suite", "hard"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("All 24 tests fail on wrong code", result.output)

    def test_no_think_and_hard_suite_reach_run_suite(self) -> None:
        fake_run = mock.MagicMock()
        fake_run.metadata = {"did_run": True}
        fake_run.solved = 24
        fake_run.total_tasks = 24
        fake_run.score_pct = 100.0
        fake_run.model = "fake-model"
        with mock.patch(
                "saleha.core.harness.swe_leaderboard.local_benchmark.run_suite",
                return_value=fake_run) as run_suite:
            result = CliRunner().invoke(
                cli,
                ["benchmark-local", "-m", "fake-model", "--suite", "hard",
                 "--no-think"])
        self.assertEqual(result.exit_code, 0, result.output)
        kwargs = run_suite.call_args.kwargs
        self.assertIs(kwargs["think"], False)
        self.assertEqual(kwargs["suite"], "hard_tasks")
        self.assertEqual(len(kwargs["tasks"]), 24)

    def test_refused_run_prints_did_not_run_and_exits_nonzero(self) -> None:
        fake_run = mock.MagicMock()
        fake_run.metadata = {"did_run": False}
        fake_run.notes = "REFUSED: no call reached the model"
        with mock.patch(
                "saleha.core.harness.swe_leaderboard.local_benchmark.run_suite",
                return_value=fake_run):
            result = CliRunner().invoke(
                cli, ["benchmark-local", "-m", "fake-model"])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("Benchmark did not run", result.output)
        self.assertIn("REFUSED", result.output)
        self.assertNotIn("Passed:", result.output)


if __name__ == "__main__":
    unittest.main()
