"""Ground-truth tests for the six-loop COSMIC-REA architecture components."""

from __future__ import annotations

import pytest

from saleha.core.rsi.six_loop_architecture import (
    ASGMOrganizationEvolver,
    ComputeMatchedEvaluator,
    EditOutcome,
    OrganizationSpec,
    RetrospectiveVerifier,
    RoleNode,
    RunAccounting,
    SolverImproverEvaluator,
    TransactionalRuntimeEngine,
    VerificationPlateauTracker,
    VerifierTrace,
    canonical_state_hash,
)


def test_solver_vs_improver_distinguishes_editor_capability() -> None:
    base = SolverImproverEvaluator.evaluate_editor(
        editor_id="ed_v0",
        solver_results=[(True, 200), (False, 300)],
        edit_outcomes=[
            EditOutcome("ed_v0", "t1", accepted=True, regressed=False, score_delta=0.1, tokens_used=500),
            EditOutcome("ed_v0", "t2", accepted=False, regressed=True, score_delta=-0.05, tokens_used=500),
        ],
    )
    # Better solver score, fewer tokens, BUT worse improver accept rate!
    evolved = SolverImproverEvaluator.evaluate_editor(
        editor_id="ed_v1",
        solver_results=[(True, 100), (True, 100)],
        edit_outcomes=[
            EditOutcome("ed_v1", "t1", accepted=False, regressed=False, score_delta=0.0, tokens_used=200),
            EditOutcome("ed_v1", "t2", accepted=False, regressed=True, score_delta=-0.1, tokens_used=200),
        ],
        baseline_report=base,
    )
    assert evolved.f_solver_accuracy > base.f_solver_accuracy
    assert evolved.improver_outperformed_baseline is False


def test_verification_plateau_and_rvd_one_use_gate() -> None:
    # Build separable pool: passing candidates have high exit_ok & ast_ok.
    traces = [
        VerifierTrace("t1", "c1", [0.0, 0.0], actually_passed=False, selected_by_verifier=True),
        VerifierTrace("t1", "c2", [1.0, 1.0], actually_passed=True, selected_by_verifier=False),
        VerifierTrace("t2", "c1", [0.0, 0.2], actually_passed=False, selected_by_verifier=True),
        VerifierTrace("t2", "c2", [1.0, 0.9], actually_passed=True, selected_by_verifier=False),
    ]
    metrics = VerificationPlateauTracker.compute(traces)
    assert metrics.candidate_coverage == 1.0
    assert metrics.realized_accuracy == 0.0
    assert metrics.plateau_gap == 1.0
    assert metrics.false_acceptance_rate == 1.0

    train = [
        VerifierTrace(f"tr_{i}", "bad", [-1.0, -1.0], False) for i in range(10)
    ] + [
        VerifierTrace(f"tr_{i}", "good", [1.0, 1.0], True) for i in range(10)
    ]
    val = [
        VerifierTrace("v1", "bad", [-0.8, -0.9], False),
        VerifierTrace("v1", "good", [0.9, 0.8], True),
        VerifierTrace("v2", "bad", [-0.7, -0.5], False),
        VerifierTrace("v2", "good", [0.8, 0.7], True),
    ]

    rvd = RetrospectiveVerifier(feature_dim=2)
    # Force an adversarial initial weight that prefers bad candidates so improvement is genuine.
    rvd.weights = [-1.0, -1.0]
    verdict = rvd.distill_and_gate(train, val, validation_split_id="val_split_001")
    assert verdict.promoted is True
    assert verdict.new_selection_accuracy == 1.0
    assert verdict.new_false_acceptance == 0.0

    # Reusing the same validation split must fail loudly (one-use gate).
    with pytest.raises(ValueError, match="already consumed"):
        rvd.distill_and_gate(train, val, validation_split_id="val_split_001")


def test_pace_compute_matched_evaluator() -> None:
    single = RunAccounting("single", 1, total_samples=10, total_tokens=1000, accuracy=0.70, split_view_evidence=False)
    multi_dup = RunAccounting("multi_dup", 3, total_samples=10, total_tokens=1000, accuracy=0.66, split_view_evidence=False)
    multi_split = RunAccounting("multi_split", 3, total_samples=10, total_tokens=1050, accuracy=0.78, split_view_evidence=True)
    multi_unmatched = RunAccounting("multi_big", 5, total_samples=30, total_tokens=5000, accuracy=0.90, split_view_evidence=True)

    c_dup = ComputeMatchedEvaluator.compare(multi_dup, single)
    assert c_dup.budget_matched is True
    assert c_dup.recommendation.startswith("PREFER_SINGLE_AGENT")

    c_split = ComputeMatchedEvaluator.compare(multi_split, single)
    assert c_split.budget_matched is True
    assert c_split.delta_accuracy == pytest.approx(0.08)
    assert c_split.recommendation.startswith("KEEP_MULTI_AGENT")

    c_unm = ComputeMatchedEvaluator.compare(multi_unmatched, single)
    assert c_unm.budget_matched is False
    assert c_unm.recommendation.startswith("UNMATCHED_BUDGET")


def test_asgm_blocks_automatic_privilege_inheritance() -> None:
    init = OrganizationSpec(
        org_id="org_root",
        generation=0,
        roles={"lead": RoleNode("lead", "Coordinate", capabilities={"read", "write", "exec"})},
    )
    evolver = ASGMOrganizationEvolver(init)
    desc = evolver.spawn_role("org_root", "lead", "reviewer", "Independent code review")

    # Newly created role must NOT inherit creator's privileges.
    assert desc.roles["reviewer"].capabilities == set()

    # Role cannot self-grant capabilities.
    with pytest.raises(PermissionError, match="Invariant I-05"):
        evolver.grant_role_capability(desc.org_id, "reviewer", "exec", approved_by="reviewer")

    evolver.grant_role_capability(desc.org_id, "reviewer", "read", approved_by="human_owner")
    assert desc.roles["reviewer"].capabilities == {"read"}
    assert evolver.promote_org(desc.org_id, fitness_score=0.8) is True
    assert evolver.active_org_id == desc.org_id


def test_transactional_runtime_catches_cold_start_bug_and_rolls_back() -> None:
    resident = {"cached_factor": 2, "weights_id": "w_v1"}
    init_hash = canonical_state_hash(resident)
    engine = TransactionalRuntimeEngine(initial_resident_state=resident)
    assert engine.resident_state_identity == init_hash

    def good_fn(state, payload):
        return payload["x"] * state.get("cached_factor", 1)

    res_ok = engine.apply_epoch_update(
        "scaler",
        good_fn,
        "hash_v1",
        verify_fn=lambda fn, st: fn(st, {"x": 3}) == 3 * st.get("cached_factor", 1),
        cold_start_state_factory=lambda: {},
    )
    assert res_ok.committed is True
    assert engine.epoch == 1
    assert engine.execute("scaler", {"x": 5}) == 10

    # Buggy module passes only because warm resident state contains cached_factor.
    def warm_dependent_fn(state, payload):
        return payload["x"] * state["cached_factor"]

    res_cold_fail = engine.apply_epoch_update(
        "scaler",
        warm_dependent_fn,
        "hash_v2_bad",
        verify_fn=lambda fn, st: isinstance(fn(st, {"x": 2}), int),
        cold_start_state_factory=lambda: {},
    )
    assert res_cold_fail.committed is False
    assert res_cold_fail.warm_check_passed is True
    assert res_cold_fail.cold_start_check_passed is False
    assert res_cold_fail.rolled_back is True
    assert engine.epoch == 1
    assert engine.execute("scaler", {"x": 5}) == 10
    assert engine.rollback_to_epoch(0) is True
    assert engine.resident_state_identity == init_hash
