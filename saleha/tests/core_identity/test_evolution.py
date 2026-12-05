"""Self-evolution: a genome changes only when the twin measures a pass."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path
from typing import Any

from saleha.core.identity.digital_dna import DNAStore, default_sections
from saleha.core.identity.digital_twin import TwinCheck
from saleha.core.identity.evolution import SelfEvolutionEngine

CHECK_SCRIPT = textwrap.dedent(
    """
    import json
    import pathlib
    import sys

    dna = json.loads(pathlib.Path(".saleha/dna.json").read_text(encoding="utf-8"))
    role = dna["sections"]["persona"].get("role", "")
    print("self-evolution check role=%s" % role)
    sys.exit(1 if role == "regressed" else 0)
    """
)


def _workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "check.py").write_text(CHECK_SCRIPT, encoding="utf-8")
    return workspace


def _store(tmp_path: Path) -> DNAStore:
    store = DNAStore(tmp_path / "dna")
    store.genesis(sections=default_sections())
    return store


def _check(workspace: Path, **kwargs: Any) -> TwinCheck:
    return TwinCheck(
        workspace=workspace,
        command=(sys.executable, "check.py"),
        timeout_s=60,
        **kwargs,
    )


def _change(role: str) -> dict[str, Any]:
    return {"persona": {"role": role}}


def test_a_measured_pass_promotes_and_records_evidence(tmp_path: Path) -> None:
    store = _store(tmp_path)
    baseline = store.active()
    result = SelfEvolutionEngine(store).propose(
        _change("engineering partner"), _check(_workspace(tmp_path)), notes="e2e"
    )

    assert result.did_run is True
    assert result.measured is True
    assert result.promoted is True
    assert result.baseline_id == baseline.genome_id
    assert result.candidate_id is not None
    assert store.active().genome_id == result.candidate_id
    assert store.promotions()[-1]["evidence"]["promoted"] is True
    assert store.verify_chain().is_valid is True


def test_a_regression_is_measured_and_never_promoted(tmp_path: Path) -> None:
    store = _store(tmp_path)
    active_before = store.active().genome_id
    result = SelfEvolutionEngine(store).propose(
        _change("regressed"), _check(_workspace(tmp_path))
    )

    assert result.did_run is True
    assert result.measured is True
    assert result.promoted is False
    assert "regressed" in result.reason
    assert store.active().genome_id == active_before
    assert result.candidate_id is not None
    assert [item.genome_id for item in store.candidates()] == [result.candidate_id]


def test_no_check_is_a_refusal_not_a_promotion(tmp_path: Path) -> None:
    store = _store(tmp_path)
    active_before = store.active().genome_id
    check = TwinCheck(workspace=_workspace(tmp_path), command=(), timeout_s=30)
    result = SelfEvolutionEngine(store).propose(_change("engineering partner"), check)

    assert result.did_run is False
    assert result.measured is False
    assert result.promoted is False
    assert "refuses to invent a check" in result.reason
    assert store.active().genome_id == active_before
    assert result.candidate_id is not None


def test_an_identical_change_creates_no_candidate(tmp_path: Path) -> None:
    store = _store(tmp_path)
    result = SelfEvolutionEngine(store).propose(
        {"persona": {"name": "Saleha"}}, _check(_workspace(tmp_path))
    )

    assert result.did_run is False
    assert result.candidate_id is None
    assert "changed nothing" in result.reason
    assert store.candidates() == []


def test_measure_only_keeps_the_candidate_inactive(tmp_path: Path) -> None:
    store = _store(tmp_path)
    active_before = store.active().genome_id
    result = SelfEvolutionEngine(store).propose(
        _change("engineering partner"), _check(_workspace(tmp_path)), promote=False
    )

    assert result.did_run is True
    assert result.measured is True
    assert result.promoted is False
    assert "promotion skipped" in result.reason
    assert store.active().genome_id == active_before
    assert result.candidate_id in [item.genome_id for item in store.candidates()]


def test_evolution_without_an_active_genome_is_refused(tmp_path: Path) -> None:
    store = DNAStore(tmp_path / "empty")
    result = SelfEvolutionEngine(store).propose(
        _change("engineering partner"), _check(_workspace(tmp_path))
    )

    assert result.did_run is False
    assert "no active genome" in result.reason
    assert result.candidate_id is None
