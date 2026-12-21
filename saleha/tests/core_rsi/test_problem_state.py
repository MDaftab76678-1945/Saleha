"""Ground-truth tests for ProblemState, ELITE Explore-Integrate, and SkillDiff."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from saleha.core.rsi.problem_state import (
    AttemptedExperiment,
    CandidatePatch,
    EpistemicStatus,
    EvidenceItem,
    ExploreThenIntegrateSelector,
    ProblemState,
    ProblemStateStore,
    SkillDiffPreserver,
)


def test_problem_state_evidence_updates_belief_and_status(tmp_path: Path) -> None:
    ps = ProblemState(problem_id="p_001", title="Reduce verifier plateau gap")
    ps.add_bottleneck("Selection accuracy lags behind oracle pass@k")
    ps.add_question("Does RVD reduce false accepts on unseen tasks?")
    hyp = ps.register_hypothesis(
        "h1",
        "Distilled verifier trained on exit traces narrows the gap",
        falsification_condition="No selection gain on held-out split",
        prior_prob=0.4,
    )
    assert hyp.status == EpistemicStatus.UNVERIFIED
    assert ps.confidence == pytest.approx(0.4)

    # One strong validated item on a skeptical 0.4 prior raises belief to SUPPORTED (~0.71).
    ev1 = EvidenceItem(
        evidence_id="ev1",
        hypothesis_id="h1",
        source="pytest_holdout",
        summary="Selection accuracy rose from 0.50 to 0.90",
        supports=True,
        strength=0.9,
        status=EpistemicStatus.VALIDATED,
    )
    first_update = ps.attach_evidence(ev1)
    assert 0.65 < first_update.confidence < 0.75
    assert first_update.status == EpistemicStatus.SUPPORTED

    # A second corroborating validated item pushes posterior past 0.75 into VALIDATED.
    ev2 = EvidenceItem(
        evidence_id="ev2",
        hypothesis_id="h1",
        source="pytest_replication",
        summary="Second independent seed confirmed gain",
        supports=True,
        strength=0.8,
        status=EpistemicStatus.VALIDATED,
    )
    updated = ps.attach_evidence(ev2)
    assert updated.confidence > 0.75
    assert updated.status == EpistemicStatus.VALIDATED
    assert ps.confidence == updated.confidence

    # Question cannot be resolved with fabricated evidence id.
    with pytest.raises(ValueError, match="without existing evidence_id"):
        ps.resolve_question("Does RVD reduce false accepts on unseen tasks?", "fake_ev")
    assert ps.resolve_question("Does RVD reduce false accepts on unseen tasks?", "ev1")

    ps.record_experiment(
        AttemptedExperiment(
            experiment_id="exp1",
            hypothesis_id="h1",
            command_or_desc="pytest holdout",
            exit_code=0,
            metric_value=0.9,
            passed=True,
            compute_cost_units=1.5,
        )
    )

    store = ProblemStateStore(storage_dir=tmp_path)
    saved_path = store.save(ps)
    assert saved_path is not None and saved_path.exists()
    loaded = store.load("p_001")
    assert loaded.hypotheses["h1"].confidence == updated.confidence
    assert loaded.attempted_experiments[0].exit_code == 0
    assert len(store.history("p_001")) == 1


def test_problem_state_validated_refutation_falsifies_hypothesis() -> None:
    ps = ProblemState(problem_id="p_002", title="Check falsification path")
    ps.register_hypothesis("h_bad", "Claim", "Fails counterexample", prior_prob=0.5)
    ps.attach_evidence(
        EvidenceItem(
            evidence_id="ev_refute",
            hypothesis_id="h_bad",
            source="z3_counterexample",
            summary="Produced counterexample x=-1",
            supports=False,
            strength=1.0,
            status=EpistemicStatus.FALSIFIED,
        )
    )
    hyp = ps.hypotheses["h_bad"]
    assert hyp.confidence < 0.35
    assert hyp.status == EpistemicStatus.FALSIFIED


def test_problem_state_conflicting_evidence_raises_uncertainty() -> None:
    ps = ProblemState(problem_id="p_003", title="Conflict check")
    ps.register_hypothesis("h1", "Mixed evidence claim", "Disproven by replication")
    ps.attach_evidence(
        EvidenceItem("e1", "h1", "run1", "pass", True, 0.8, EpistemicStatus.SUPPORTED)
    )
    unc_single = ps.hypotheses["h1"].uncertainty
    ps.attach_evidence(
        EvidenceItem("e2", "h1", "run2", "fail", False, 0.8, EpistemicStatus.SUPPORTED)
    )
    unc_conflict = ps.hypotheses["h1"].uncertainty
    assert unc_conflict > unc_single


def test_elite_selector_integrates_complementary_and_drops_conflicts() -> None:
    parent = (
        "def add(a, b):\n"
        "    return a + b\n\n"
        "def mul(a, b):\n"
        "    return a * b\n"
    )
    p_hash = hashlib.sha256(parent.encode("utf-8")).hexdigest()[:16]

    c_add = CandidatePatch(
        "c_add",
        p_hash,
        "Guard add input",
        "def add(a, b):\n    return int(a) + int(b)\n\ndef mul(a, b):\n    return a * b\n",
    )
    c_mul = CandidatePatch(
        "c_mul",
        p_hash,
        "Guard mul input",
        "def add(a, b):\n    return a + b\n\ndef mul(a, b):\n    return int(a) * int(b)\n",
    )
    c_conflict = CandidatePatch(
        "c_conflict",
        p_hash,
        "Conflicting add",
        "def add(a, b):\n    return float(a) + float(b)\n\ndef mul(a, b):\n    return a * b\n",
    )

    selector = ExploreThenIntegrateSelector()
    # Without independent eval callback, acceptance must stay False.
    no_eval = selector.integrate(parent, [c_add, c_mul, c_conflict], independent_eval_fn=None)
    assert no_eval.independently_evaluated is False
    assert no_eval.accepted is False
    assert no_eval.selected_candidates == ["c_add", "c_mul"]
    assert no_eval.dropped_candidates == ["c_conflict"]
    assert "int(a) + int(b)" in no_eval.integrated_source
    assert "int(a) * int(b)" in no_eval.integrated_source

    # Pairwise relation classification must catch conflict accurately.
    rel_map = {(r.candidate_a, r.candidate_b): r.relation for r in no_eval.pairwise_relations}
    assert rel_map[("c_add", "c_mul")] == "complementary"
    assert rel_map[("c_add", "c_conflict")] == "conflicting"

    # With passing independent evaluation, integrated plan is accepted.
    with_eval = selector.integrate(
        parent,
        [c_add, c_mul],
        independent_eval_fn=lambda src: ("int(a) + int(b)" in src and "int(a) * int(b)" in src, "ok"),
    )
    assert with_eval.accepted is True


def test_skilldiff_blocks_feedback_free_rewrite_of_expert_item() -> None:
    preserver = SkillDiffPreserver()
    preserver.add_item(
        "sk_win_cp1252",
        "Always pass PYTHONIOENCODING=utf-8 on Windows cp1252 console.",
        origin="expert",
        author="repo_owner",
        outside_model_prior=True,
    )

    ok_blind, reason = preserver.propose_rewrite(
        "sk_win_cp1252",
        "Run pytest normally.",
        evidence_ids=[],
        regression_passed=False,
        has_task_feedback=False,
    )
    assert ok_blind is False
    assert "Blocked rewrite" in reason
    assert "PYTHONIOENCODING=utf-8" in preserver.items["sk_win_cp1252"].content
    assert len(preserver.rejected) == 1
    assert preserver.survival_rate(outside_prior_only=True) == 1.0

    ok_verified, _ = preserver.propose_rewrite(
        "sk_win_cp1252",
        "Use PYTHONIOENCODING=utf-8 for pytest runs on cp1252 Windows.",
        evidence_ids=["ev_cp1252_crash"],
        regression_passed=True,
        has_task_feedback=True,
    )
    assert ok_verified is True
    assert preserver.items["sk_win_cp1252"].version == 2
