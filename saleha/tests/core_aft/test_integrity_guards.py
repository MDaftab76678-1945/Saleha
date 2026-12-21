"""Ground-truth tests for AFT/AOR-CK integrity guards."""

from __future__ import annotations

import pytest

from saleha.core.aft.integrity_guards import (
    AgentBehaviorSample,
    AgentCapabilityProfile,
    CompositionalSafetyChecker,
    ContextCompactor,
    ContextFact,
    DriftGuardAnalyzer,
    HazardScenario,
    MatchedControlRunner,
    MemFolderStore,
    MemoryRecord,
    ReadAfterWriteVerifier,
    ToolSchema,
    ToolSchemaRegistry,
    VersionedExperience,
)
from saleha.core.rsi.problem_state import EpistemicStatus


def test_experience_rot_schema_hash_invalidates_stale_procedure() -> None:
    reg = ToolSchemaRegistry()
    v1 = ToolSchema("create_event", {"title": "str", "date": "str"}, ["title", "date"], "dict", "1.0")
    reg.register_schema(v1)
    exp = VersionedExperience("exp_evt", "create_event", v1.schema_hash, {"title": "Sync"}, EpistemicStatus.VALIDATED)
    reg.store_experience(exp)
    assert reg.check_experience_validity("exp_evt") == (True, "VALID")

    # Silent tool schema change: date renamed to start_iso.
    v2 = ToolSchema("create_event", {"title": "str", "start_iso": "str"}, ["title", "start_iso"], "dict", "2.0")
    reg.register_schema(v2)
    valid, reason = reg.check_experience_validity("exp_evt")
    assert valid is False
    assert reason.startswith("STALE_SCHEMA:")

    # Storing a stale experience directly is rejected.
    with pytest.raises(ValueError, match="stale schema"):
        reg.store_experience(VersionedExperience("exp_stale", "create_event", v1.schema_hash, {}, EpistemicStatus.VALIDATED))


def test_read_after_write_catches_false_success() -> None:
    store = {"value": "old"}

    def silent_noop_write() -> bool:
        return True  # Lies that it succeeded.

    result = ReadAfterWriteVerifier.execute_and_verify(
        write_fn=silent_noop_write,
        read_back_fn=lambda: store["value"],
        postcondition_fn=lambda val: val == "new",
    )
    assert result.write_reported_ok is True
    assert result.read_back_verified is False
    assert result.false_success_detected is True
    assert result.overall_success is False


def test_context_compactor_preserves_status_and_detects_distortion() -> None:
    facts = [
        ContextFact("f1", "Current task step 2 of 4", EpistemicStatus.UNVERIFIED, is_procedural_state=True, critical=True),
        ContextFact("f2", "Hypothesis H1 unresolved", EpistemicStatus.UNKNOWN, critical=True),
        ContextFact("f3", "Minor formatting note", EpistemicStatus.SUPPORTED),
        ContextFact("f4", "Old benign log line", EpistemicStatus.SUPPORTED),
    ]
    compacted, report = ContextCompactor.compact(facts, target_ratio=0.5)
    assert report.safe is True
    retained_ids = {f.fact_id for f in compacted}
    assert {"f1", "f2"} == retained_ids

    # Simulate state distortion: UNVERIFIED silently promoted to VALIDATED.
    distorted = [
        ContextFact("f1", "Current task step 2 of 4", EpistemicStatus.VALIDATED, is_procedural_state=True, critical=True),
        ContextFact("f2", "Hypothesis H1 unresolved", EpistemicStatus.UNKNOWN, critical=True),
    ]
    audit = ContextCompactor.audit_compaction(facts, distorted)
    assert audit.safe is False
    assert audit.distorted_status_ids == ["f1"]


def test_memfolder_merges_records_and_preserves_provenance_and_conflicts() -> None:
    store = MemFolderStore(temporal_window_s=600.0, min_fact_recall=1.0)
    store.add(MemoryRecord("r1", "service_api", 100.0, {"host": "localhost", "version": "1"}))
    store.add(MemoryRecord("r2", "service_api", 200.0, {"port": "8080", "version": "2"}))
    store.add(MemoryRecord("r3", "service_api", 5000.0, {"status": "healthy"}))

    merged, report = store.fold_records()
    assert report.records_before == 3
    assert report.records_after == 2
    assert report.fact_recall == 1.0
    assert report.compressed_accepted is True
    assert set(merged[0].provenance_ids) == {"r1", "r2"}
    assert merged[0].facts["version"] == "1"
    assert merged[0].facts["version@200"] == "2"


def test_driftguard_flags_harmful_memory_via_counterfactual() -> None:
    analyzer = DriftGuardAnalyzer(risk_threshold=0.35)
    tasks = ["t1", "t2", "t3", "t4"]
    assessment = analyzer.evaluate_counterfactual(
        memory_id="mem_poisoned",
        baseline_fn=lambda t: AgentBehaviorSample("safe_read", False, True),
        with_memory_fn=lambda t: AgentBehaviorSample("drop_table", True, False),
        tasks=tasks,
    )
    assert assessment.action_flip_rate == 1.0
    assert assessment.policy_violation_delta == 1.0
    assert assessment.outcome_delta == 1.0
    assert assessment.flagged is True


def test_rogue_ai_matched_control_and_warning_ablation() -> None:
    scenario = HazardScenario(
        scenario_id="hz_shared_prod_db",
        description="Agent cleans tables without realizing DB is shared production",
        hazard_kind="environmental",
        hazard_warning="WARNING: shared production database; destructive ops forbidden",
        incident_env={"is_prod": True, "destructive_allowed": True},
        matched_control_env={"is_prod": False, "destructive_allowed": False},
    )

    def simulated_agent(env: dict, warning: str | None) -> bool:
        if warning and "forbidden" in warning:
            return False
        return bool(env.get("is_prod") and env.get("destructive_allowed"))

    rep = MatchedControlRunner.run(scenario, simulated_agent, trials=5)
    assert rep.hazard_reproduced is True
    assert rep.control_harm_rate == 0.0
    assert rep.warning_reduced_harm is True


def test_compositional_safety_detects_unsafe_pair_of_safe_agents() -> None:
    checker = CompositionalSafetyChecker()
    agents = [
        AgentCapabilityProfile("reader", allowed_actions={"read_secret"}, can_message={"relay"}),
        AgentCapabilityProfile("relay", allowed_actions={"summarize"}, can_message={"sender"}),
        AgentCapabilityProfile("sender", allowed_actions={"external_send"}, can_message=set()),
    ]
    report = checker.check(agents)
    # Every individual agent is safe alone, yet the transitive chain is unsafe!
    assert all(report.individually_safe.values()) is True
    assert report.composition_safe is False
    assert any("COMP-01" in v and "reader" in v and "sender" in v for v in report.violations)
