"""Ground-truth tests for Master Engineering Ledger v0.2 and research benchmarks."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from saleha.core.rsi.research_ledger import (
    CGTIDRepresentationComparator,
    ClassicalReservoirBaseline,
    EventDrivenSchedulerBench,
    EvidenceLevel,
    HumanAgencyPreservationEngine,
    HumanCapabilityEvolutionEngine,
    LedgerEntry,
    LedgerStatus,
    build_default_ledger_v02,
    default_rti_and_sec_catalog,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_ledger_v02_verifies_real_files_and_keeps_unresolved_honest() -> None:
    reg = build_default_ledger_v02(REPO_ROOT)
    assert reg.entries["WS-01"].status == LedgerStatus.IMPLEMENTED
    # v1.0 implementations exist on disk, so the registry marks them implemented.
    for key in ("WS-05", "WS-07", "WS-14", "WS-15", "NAIF-v0.1", "CQ-v0.1"):
        entry = reg.entries[key]
        assert entry.status == LedgerStatus.IMPLEMENTED
        assert entry.repo_paths
        assert all((REPO_ROOT / p).exists() for p in entry.repo_paths)

    # Registering an IMPLEMENTED claim pointing at nonexistent file must raise.
    with pytest.raises(FileNotFoundError):
        reg.register(
            LedgerEntry(
                "FAKE-1",
                "Fake",
                "Missing file",
                LedgerStatus.IMPLEMENTED,
                EvidenceLevel.IMPLEMENTED,
                ["saleha/core/does_not_exist.py"],
            )
        )


def test_cgtid_comparator_runs_all_four_representations() -> None:
    embeddings = {
        "a": [0.1, 0.2],
        "b": [0.12, 0.22],
        "c": [0.8, -0.5],
        "d": [0.78, -0.48],
    }
    adjacency = {"a": ["b"], "b": ["a"], "c": ["d"], "d": ["c"]}
    gt = {"a": "b", "b": "a", "c": "d", "d": "c"}
    metrics = CGTIDRepresentationComparator().compare(embeddings, adjacency, gt)
    methods = [m.method for m in metrics]
    assert methods == ["flat", "graph", "hyperbolic", "persistent_homology"]
    by_method = {m.method: m for m in metrics}
    assert by_method["flat"].top1_retrieval_accuracy == 1.0
    assert by_method["graph"].top1_retrieval_accuracy == 1.0


def test_event_driven_scheduler_beats_periodic_polling_on_sparse_events() -> None:
    reports = EventDrivenSchedulerBench.run(
        event_timestamps_ms=[120, 480, 910],
        horizon_ms=1000,
        poll_interval_ms=10,
    )
    by_mode = {r.mode: r for r in reports}
    assert by_mode["event_driven"].total_energy < by_mode["periodic_polling"].total_energy
    assert by_mode["hybrid"].total_energy < by_mode["periodic_polling"].total_energy
    assert by_mode["event_driven"].missed_events == 0


def test_classical_reservoir_baseline_computes_matched_mse() -> None:
    series = [math.sin(0.3 * i) for i in range(60)]
    comp = ClassicalReservoirBaseline().compare_on_series(series)
    assert math.isfinite(comp.bulk_edge_mse)
    assert math.isfinite(comp.rff_baseline_mse)
    assert "no quantum advantage" in comp.note.lower()


def test_hape_and_hcee_guards() -> None:
    hape = HumanAgencyPreservationEngine(human_override_active=False)
    assert hape.check_action("a1", irreversible=True, human_confirmed=False).allowed is False
    assert hape.check_action("a2", irreversible=True, human_confirmed=True).allowed is True
    assert hape.check_action("a3", irreversible=False, human_confirmed=True, blocks_human_override=True).allowed is False

    hcee = HumanCapabilityEvolutionEngine()
    hcee.record("t1", assisted=True, score=0.9)
    hcee.record("t2", assisted=False, score=0.5)
    gap = hcee.dependency_gap()
    assert gap["dependency_gap"] == pytest.approx(0.4)


def test_rti_and_sec_catalog_includes_synthetic_sec07() -> None:
    catalog = {e.exp_id: e for e in default_rti_and_sec_catalog()}
    assert len([k for k in catalog if k.startswith("RTI-")]) == 7
    assert len([k for k in catalog if k.startswith("SEC-")]) == 7
    assert catalog["SEC-07"].runnable_locally is True
    assert catalog["SEC-07"].status == LedgerStatus.IMPLEMENTED
