"""Unit tests for CapabilityBundle primitives and EpisodicSkillSynthesizer reflection."""

import pytest

from saleha.core.skills import (
    CapabilityBundle,
    EpisodicSkillSynthesizer,
    ExecutionTrace,
)


def test_capability_bundle_guardrail_validation() -> None:
    bundle = CapabilityBundle(
        capability_id="test_cap",
        name="Test Capability",
        version="1.0.0",
        system_instructions="Run unit tests",
        allowed_mcp_tools=["run_pytest"],
        required_fields=["test_target", "timeout_sec"],
        risk_level="low",
    )
    # Valid payload
    bundle.validate_input({"test_target": "tests/", "timeout_sec": 30})

    # Missing required field
    with pytest.raises(ValueError, match=r"missing required fields \['timeout_sec'\]"):
        bundle.validate_input({"test_target": "tests/"})


def test_episodic_skill_synthesizer_reflection(tmp_path) -> None:
    synthesizer = EpisodicSkillSynthesizer(storage_dir=tmp_path)

    # 1. Incomplete trace (should not synthesize)
    failed_trace = ExecutionTrace(
        trace_id="tr_001",
        goal="Fix bug",
        delegated_skills=["debug_ast"],
        mcp_tools_invoked=["read_file"],
        required_human_approval=False,
        final_status="failed",
    )
    res = synthesizer.record_and_reflect(failed_trace)
    assert res is None

    # 2. Single skill trace (should not synthesize macro)
    single_trace = ExecutionTrace(
        trace_id="tr_002",
        goal="Run tests",
        delegated_skills=["run_pytest"],
        mcp_tools_invoked=["exec"],
        required_human_approval=False,
        final_status="completed",
    )
    res2 = synthesizer.record_and_reflect(single_trace)
    assert res2 is None

    # 3. Successful multi-step composite workflow trace
    success_trace = ExecutionTrace(
        trace_id="tr_003",
        goal="Audit PR and deploy payments",
        delegated_skills=["audit_pr", "deploy_service"],
        mcp_tools_invoked=["static_scan", "deploy_k8s"],
        required_human_approval=True,
        final_status="completed",
    )
    synthesized = synthesizer.record_and_reflect(success_trace)
    assert synthesized is not None
    assert synthesized.capability_id == "macro_audit_pr_deploy_service"
    assert "deploy_k8s" in synthesized.allowed_mcp_tools
    assert synthesized.risk_level == "high"  # because human approval was required

    # Verify persistence
    saved_file = tmp_path / "macro_audit_pr_deploy_service.json"
    assert saved_file.exists()

    # Verify retrieval
    retrieved = synthesizer.get_capability("macro_audit_pr_deploy_service")
    assert retrieved is not None
    assert retrieved.name == synthesized.name
