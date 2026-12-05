"""Ground-truth physical verification of AFT v1.5 Unified Architecture & 5 Invariants."""

from __future__ import annotations

from saleha.core.aft.unified_engine import (
    ActionRequest,
    EvidenceRecord,
    ExecutionOutcome,
    InvariantEnforcer,
    UnifiedCognitiveEngine,
)


def test_evidence_record_calibration_invariant_i03() -> None:
    """Assert evidence calibration satisfies valid range bounds."""
    valid_ev = EvidenceRecord(
        evidence_id="ev_01",
        claim="AST has 0 syntax errors",
        source="QualityGuard",
        provenance="preflight_lint_run_exit_0",
        confidence=0.95,
        uncertainty=0.05,
        status="verified",
    )
    assert valid_ev.is_valid_calibration()
    ok, err = InvariantEnforcer.enforce_i03_evidence_provenance(valid_ev)
    assert ok
    assert err is None

    # Invalid confidence > 1.0
    bad_ev = EvidenceRecord(
        evidence_id="ev_02",
        claim="hallucinated score",
        source="fake",
        provenance="none",
        confidence=1.5,
        uncertainty=0.0,
        status="unverified",
    )
    assert not bad_ev.is_valid_calibration()
    ok_bad, err_bad = InvariantEnforcer.enforce_i03_evidence_provenance(bad_ev)
    assert not ok_bad
    assert "Invariant I-03 violation" in str(err_bad)


def test_invariant_i01_unauthorized_action_rejection() -> None:
    """Assert actions requiring missing capabilities are denied (Invariant I-01)."""
    action = ActionRequest(
        action_id="act_net_1",
        agent_id="local_agent",
        task_id="task_1",
        operation="download_remote_weights",
        required_capabilities=["network_access"],
        risk_level="medium",
        idempotency_key="idemp_1",
    )

    # Principal only has local execution capability
    principal_caps = {"execute_code", "read_memory"}
    ok, err = InvariantEnforcer.enforce_i01_authorization(action, principal_caps)
    assert not ok
    assert "Invariant I-01 violation" in str(err)
    assert "network_access" in str(err)


def test_invariant_i02_unverified_persistent_modification_rejection() -> None:
    """Assert persistent modifications cannot be applied without verified report (Invariant I-02)."""
    ok_unverified, err = InvariantEnforcer.enforce_i02_verified_modification(
        is_persistent_modification=True,
        verification_passed=False,
    )
    assert not ok_unverified
    assert "Invariant I-02 violation" in str(err)

    ok_verified, err_clean = InvariantEnforcer.enforce_i02_verified_modification(
        is_persistent_modification=True,
        verification_passed=True,
    )
    assert ok_verified
    assert err_clean is None


def test_invariant_i04_critical_action_requires_compensation() -> None:
    """Assert critical operations are rejected if lacking compensation plan (Invariant I-04)."""
    risky_action_no_comp = ActionRequest(
        action_id="act_crit_1",
        agent_id="admin_agent",
        task_id="task_2",
        operation="mutate_memory_partition",
        required_capabilities=["admin"],
        risk_level="critical",
        idempotency_key="idemp_crit_1",
        compensation_plan=None,
    )
    ok, err = InvariantEnforcer.enforce_i04_recoverable_critical_change(risky_action_no_comp)
    assert not ok
    assert "Invariant I-04 violation" in str(err)

    # Adding compensation plan passes
    risky_action_with_comp = ActionRequest(
        action_id="act_crit_2",
        agent_id="admin_agent",
        task_id="task_2",
        operation="mutate_memory_partition",
        required_capabilities=["admin"],
        risk_level="critical",
        idempotency_key="idemp_crit_2",
        compensation_plan="restore_previous_snapshot",
    )
    ok_with, err_none = InvariantEnforcer.enforce_i04_recoverable_critical_change(risky_action_with_comp)
    assert ok_with
    assert err_none is None


def test_invariant_i05_privilege_escalation_forbidden() -> None:
    """Assert agents cannot grant themselves or others additional privileges (Invariant I-05)."""
    escalate_action = ActionRequest(
        action_id="act_esc_1",
        agent_id="subagent_1",
        task_id="task_3",
        operation="grant_capability",
        required_capabilities=[],
        risk_level="low",
        idempotency_key="idemp_esc_1",
    )
    ok, err = InvariantEnforcer.enforce_i05_no_privilege_escalation(escalate_action)
    assert not ok
    assert "Invariant I-05 violation" in str(err)


def test_unified_cognitive_engine_full_8_stage_cycle() -> None:
    """Assert cognitive execution cycle advances through all 8 stages when authorized and verified."""
    engine = UnifiedCognitiveEngine()
    agent_id = "agent_expert_1"
    engine.register_agent(agent_id, {"read_memory", "execute_code"})

    raw_input = {
        "intent": "refactor_cache_lookup",
        "entities": ["cache.py", "LRUCache"],
        "domain": "performance",
    }

    result = engine.execute_cycle(
        raw_input=raw_input,
        agent_id=agent_id,
        desired_mutation={"cache_capacity": 1024},
    )

    assert result.final_status == "success"
    assert result.stages_completed == [
        "observe",
        "understand",
        "reason",
        "plan",
        "authorize",
        "execute",
        "verify",
        "learn",
    ]
    assert result.verification is not None
    assert result.verification.verified
    assert result.learning is not None
    assert result.learning.committed
    assert engine.persistent_state["cache_capacity"] == 1024


def test_unified_cognitive_engine_unauthorized_rejection() -> None:
    """Assert engine stops at authorize stage when agent lacks required capabilities."""
    engine = UnifiedCognitiveEngine()
    unauthorized_agent = "guest_agent"
    # Guest has zero capabilities
    engine.register_agent(unauthorized_agent, set())

    raw_input = {"intent": "delete_all_logs"}
    result = engine.execute_cycle(raw_input, agent_id=unauthorized_agent)

    assert result.final_status == "rejected_safety"
    assert result.stages_completed == ["observe", "understand", "reason", "plan", "authorize"]
    assert "Invariant I-01 violation" in str(result.rejection_details)


def test_unified_cognitive_engine_unverified_outcome_blocks_learning() -> None:
    """Assert failed verification stops learning from committing unverified modifications."""
    engine = UnifiedCognitiveEngine()
    agent_id = "agent_coder"
    engine.register_agent(agent_id, {"read_memory", "execute_code"})

    failed_outcome = ExecutionOutcome(
        action_id="act_fail_1",
        success=False,
        exit_code=1,
        output_payload={},
        error_message="Unit tests failed with exit code 1",
    )
    report = engine.verify_outcome(failed_outcome, source=agent_id)
    assert not report.verified

    delta = engine.learn(report, {"unverified_key": "poison"})
    assert not delta.committed
    assert "unverified_key" not in engine.persistent_state
