"""Tests for the 3-pillar Artificial Analysis-style internal benchmark suite."""

from __future__ import annotations

from pathlib import Path

from saleha.core.rsi.aa_style_bench import build_aa_style_tasks

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_aa_style_benchmark_has_three_balanced_pillars() -> None:
    tasks = build_aa_style_tasks(REPO_ROOT)
    by_pillar: dict[str, int] = {}
    for t in tasks:
        by_pillar[t.pillar] = by_pillar.get(t.pillar, 0) + 1
    assert by_pillar == {"swe_code": 4, "terminal": 4, "repo_qna": 4}
    assert all(t.grounded_context or t.pillar == "swe_code" for t in tasks)


def test_repo_qna_contexts_contain_expected_answers() -> None:
    tasks = [t for t in build_aa_style_tasks(REPO_ROOT) if t.pillar == "repo_qna"]
    # Grounded context must not truncate away the symbols/facts each grader checks.
    for task in tasks:
        assert task.verify_fn(task.grounded_context, REPO_ROOT), (
            f"{task.task_id} context truncated answer keywords"
        )
