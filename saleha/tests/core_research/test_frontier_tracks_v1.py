"""Ground-truth tests for new v1.0 frontier research tracks."""

from __future__ import annotations

import pytest

from saleha.core.research.frontier_tracks_v1 import (
    AIOutcomeEvidenceAnalyzer,
    CQEngine,
    NAIFEngine,
    NerulQuantumSim,
    OutcomeStudyRecord,
    ProvenanceIntegrityEngine,
    RTRHSimulator,
)


def test_naif_v1_normalizes_and_adapts_weights() -> None:
    eng = NAIFEngine({"accuracy": 1.0, "speed": 1.0}, learning_rate=0.4)
    score = eng.update({"accuracy": 0.9, "speed": 0.1})
    assert sum(eng.state.weights.values()) == pytest.approx(1.0)
    assert eng.state.weights["accuracy"] > eng.state.weights["speed"]
    assert 0.0 <= score <= 1.0


def test_cq_v1_penalizes_overconfident_failure() -> None:
    good = CQEngine.evaluate(0.9, 0.9, 0.9, [(0.9, True), (0.1, False)])
    bad = CQEngine.evaluate(0.9, 0.9, 0.9, [(0.95, False), (0.05, True)])
    assert good.calibrated is True
    assert bad.calibrated is False
    assert bad.overconfident_claims == 1
    assert bad.quotient < good.quotient


def test_rtrh_v1_detects_conservation_violation() -> None:
    sim = RTRHSimulator((3.0, 2.0), invariant_fn=lambda vals: sum(vals))
    # Conserved transfer: sum stays 5.0.
    _, ok1 = sim.step(lambda v: (v[0] - 1.0, v[1] + 1.0), dt_physical=1.0, observer_id="obs_a")
    assert ok1 is True
    # Non-conserved leak: sum becomes 6.0.
    _, ok2 = sim.step(lambda v: (v[0] + 1.0, v[1]), dt_physical=1.0, observer_id="obs_a")
    assert ok2 is False
    assert len(sim.trajectory) == 3


def test_nerul_quantum_v1_bell_state_and_unitarity() -> None:
    q = NerulQuantumSim(num_qubits=2)
    q.h(0)
    q.cnot(0, 1)
    assert q.norm() == pytest.approx(1.0, abs=1e-6)
    probs = q.probabilities()
    assert probs["00"] == pytest.approx(0.5, abs=1e-5)
    assert probs["11"] == pytest.approx(0.5, abs=1e-5)
    assert "01" not in probs and "10" not in probs
    shots = q.sample(shots=200, seed=7)
    assert set(shots.keys()).issubset({"00", "11"})


def test_ws14_outcome_evidence_analyzer_weights_and_labels() -> None:
    an = AIOutcomeEvidenceAnalyzer()
    an.add_study(OutcomeStudyRecord("s1", "coding", 100, 0.2, controlled=True, replicated=True))
    an.add_study(OutcomeStudyRecord("s2", "coding", 100, 0.4, controlled=True, replicated=True))
    an.add_study(OutcomeStudyRecord("s3", "coding", 200, 0.3, controlled=True, replicated=True))
    syn = an.synthesize("coding")
    assert syn.total_sample_size == 400
    assert syn.weighted_effect_size == pytest.approx(0.3)
    assert syn.strength_label == "strong"


def test_ws15_provenance_engine_handles_corroboration_dispute_and_tamper() -> None:
    eng = ProvenanceIntegrityEngine()
    rec = eng.register_claim("c1", "Event X occurred at T0", source_id="src_origin")
    with pytest.raises(ValueError, match="cannot independently corroborate"):
        eng.attest("c1", "src_origin", supports=True)

    eng.attest("c1", "src_a", supports=True)
    assert rec.status == "unverified"
    eng.attest("c1", "src_b", supports=True)
    assert rec.status == "corroborated"
    eng.attest("c1", "src_c", supports=False)
    assert rec.status == "contested"

    assert eng.verify_integrity("c1") is True
    rec.statement = "Tampered claim"
    assert eng.verify_integrity("c1") is False
    assert rec.status == "tampered"
