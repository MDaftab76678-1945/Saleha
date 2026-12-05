"""Task history is attributed to the genome that produced each run."""

from __future__ import annotations

from pathlib import Path

from saleha.core.identity.context import (
    CURRENT_DNA_ERROR,
    CURRENT_GENOME_ID,
    reset_identity_context,
)
from saleha.core.memory.task_history import UNATTRIBUTED_GENOME_ID, TaskHistory


def _history(tmp_path: Path) -> TaskHistory:
    return TaskHistory(str(tmp_path / "history.jsonl"))


def test_a_run_is_tagged_with_the_active_genome(tmp_path: Path) -> None:
    reset_identity_context()
    continue_genome = "a" * 64
    CURRENT_GENOME_ID.set(continue_genome)
    try:
        history = _history(tmp_path)
        history.log(goal="tagged run", model="mock", success=True, attempts=1, code="")
    finally:
        reset_identity_context()

    record = history.recent(1)[0]
    assert record.extra is not None
    assert record.extra["genome_id"] == continue_genome


def test_an_explicit_genome_id_wins_over_the_ambient_one(tmp_path: Path) -> None:
    reset_identity_context()
    CURRENT_GENOME_ID.set("b" * 64)
    try:
        history = _history(tmp_path)
        history.log(
            goal="explicit", model="mock", success=True, attempts=1, code="",
            genome_id="c" * 64,
        )
    finally:
        reset_identity_context()

    assert history.recent(1)[0].extra == {"genome_id": "c" * 64}


def test_a_dna_verification_error_is_recorded_with_the_run(tmp_path: Path) -> None:
    reset_identity_context()
    CURRENT_DNA_ERROR.set("DNA chain failed verification")
    try:
        history = _history(tmp_path)
        history.log(goal="unverified", model="mock", success=False, attempts=0, code="")
    finally:
        reset_identity_context()

    record = history.recent(1)[0]
    assert record.extra is not None
    assert record.extra["dna_error"] == "DNA chain failed verification"
    assert "genome_id" not in record.extra


def test_genome_stats_counts_runs_per_genome(tmp_path: Path) -> None:
    history = _history(tmp_path)
    history.log(goal="one", model="mock", success=True, attempts=1, code="", genome_id="g1")
    history.log(goal="two", model="mock", success=False, attempts=2, code="", genome_id="g1")
    history.log(goal="three", model="mock", success=True, attempts=1, code="", genome_id="g2")

    stats = history.genome_stats()

    assert stats["g1"] == {"total": 2, "success": 1, "failure": 1, "success_rate": 0.5}
    assert stats["g2"] == {"total": 1, "success": 1, "failure": 0, "success_rate": 1.0}


def test_runs_without_a_genome_are_not_folded_into_one(tmp_path: Path) -> None:
    history = _history(tmp_path)
    history.log(goal="attributed", model="mock", success=True, attempts=1, code="", genome_id="g1")
    history.log(goal="unattributed", model="mock", success=False, attempts=1, code="")

    stats = history.genome_stats()

    assert stats["g1"]["total"] == 1
    assert stats[UNATTRIBUTED_GENOME_ID]["total"] == 1
    assert stats[UNATTRIBUTED_GENOME_ID]["success_rate"] == 0.0


def test_genome_stats_on_an_empty_history_is_empty_not_a_pass(tmp_path: Path) -> None:
    assert _history(tmp_path).genome_stats() == {}
