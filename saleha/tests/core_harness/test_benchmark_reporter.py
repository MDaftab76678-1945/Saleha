import os
from pathlib import Path

import pytest

from saleha.core.harness.benchmark_reporter import BenchmarkReporter, BenchmarkRun


@pytest.fixture
def reporter(tmp_path: Path) -> BenchmarkReporter:
    # Default BenchmarkReporter() writes to the real ~/.saleha/benchmark_scores.jsonl;
    # every test here must use an isolated path instead.
    return BenchmarkReporter(scores_path=os.path.join(tmp_path, "benchmark_scores.jsonl"))


def test_record_run(reporter: BenchmarkReporter) -> None:
    run = reporter.record_run("qwen2.5-coder:3b", "local_tasks", 10, 8)
    assert isinstance(run, BenchmarkRun)


def test_load_runs(reporter: BenchmarkReporter) -> None:
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 10, 8)
    runs = reporter.load_runs()
    assert len(runs) > 0


def test_best_score(reporter: BenchmarkReporter) -> None:
    # The default suite must match what the benchmark actually records, or
    # best_score() silently reports "no runs" for every real run.
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 12, 9,
                        metadata={"did_run": True})
    best = reporter.best_score()
    assert best == 75.0


def test_partial_run_cannot_outrank_a_full_suite(reporter: BenchmarkReporter) -> None:
    # A `--limit 3` run that went 3/3 used to set the headline to 100%
    # under a caption promising twelve problems.
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 12, 10,
                        metadata={"did_run": True})
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 3, 3,
                        metadata={"did_run": True})
    assert reporter.best_score() == 83.33
    assert reporter.excluded_run_count() == 1


def test_run_without_execution_provenance_does_not_back_a_score(reporter: BenchmarkReporter) -> None:
    # Entries written before the engine tracked did_run cannot show that a
    # model was ever called -- they stay in the file, out of the number.
    reporter.record_run("mystery-model", "local_tasks", 12, 12)
    assert reporter.best_score() is None
    assert reporter.excluded_run_count() == 1
    assert "No run recorded yet" in reporter.generate_leaderboard_report()


def test_leaderboard_report_separates_our_score_from_published_figures(reporter: BenchmarkReporter) -> None:
    # This used to assert the single merged ranking, in which Saleha's row was
    # sorted among real published SWE-bench Verified scores and marked
    # " <- YOU" -- a rank on a benchmark this project has never run.
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 12, 9,
                        metadata={"did_run": True})
    report = reporter.generate_leaderboard_report()

    assert "Saleha local task benchmark" in report
    assert "75.00%" in report                      # 9/12, our real number
    assert "has NOT run" in report
    assert "not comparable" in report
    # The published figures are present as context, but never marked as a
    # rank against us.
    assert "Devin (Cognition)" in report
    assert "← YOU" not in report and "<- YOU" not in report


def test_leaderboard_report_says_when_entries_were_excluded(reporter: BenchmarkReporter) -> None:
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 12, 9,
                        metadata={"did_run": True})
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 3, 3,
                        metadata={"did_run": True})
    report = reporter.generate_leaderboard_report()
    assert "75.00%" in report
    assert "not in this number" in report


def test_leaderboard_report_with_no_runs_claims_no_score(reporter: BenchmarkReporter) -> None:
    report = reporter.generate_leaderboard_report()
    assert "No run recorded yet" in report


def test_generate_badge_markdown(reporter: BenchmarkReporter) -> None:
    reporter.record_run("qwen2.5-coder:3b", "local_tasks", 12, 10,
                        metadata={"did_run": True})
    badge = reporter.generate_badge_markdown()
    assert "Not%20Run" not in badge
    assert "83.3" in badge
    # The badge must name the suite it measured, never SWE-bench.
    assert "SWE" not in badge
