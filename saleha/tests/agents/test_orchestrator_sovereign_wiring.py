"""
Wiring tests for Saleha Orchestrator Sovereign & Jarvis Frontier modules.

Validates report containment and parameter propagation through OrchestrationResult
using deterministic agent mocks (offline unit test).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from saleha.agents.coder import CodeResult
from saleha.agents.planner import PlanResult
from saleha.agents.reviewer import ReviewResult
from saleha.orchestrator import OrchestrationResult, SalehaOrchestrator


@pytest.fixture
def mocked_orchestrator() -> SalehaOrchestrator:
    """Creates a SalehaOrchestrator with deterministic agent mocks."""
    orch = SalehaOrchestrator(model="qwen2.5-coder:3b", max_healing_attempts=2)

    orch.planner = MagicMock()
    orch.planner.create_plan.return_value = PlanResult(
        success=True,
        steps=["Plan step 1", "Plan step 2"],
        raw_response="Plan: verified function",
        recommendation="Proceed",
        complexity_score=0.7,
    )

    orch.coder = MagicMock()
    orch.coder.generate_code.return_value = CodeResult(
        success=True,
        code="def calculate(x, y):\n    return x + y\n",
        attempts=1,
        model_used="qwen2.5-coder:3b",
        language="python",
    )

    orch.reviewer = MagicMock()
    orch.reviewer.review_code.return_value = ReviewResult(
        approved=True,
        feedback="Code passes all standards.",
    )

    return orch


def test_orchestrator_sovereign_executor_wiring(mocked_orchestrator: SalehaOrchestrator) -> None:
    """Verify that use_sovereign_exec wires sovereign executor report into OrchestrationResult."""
    result: OrchestrationResult = mocked_orchestrator.execute_task(
        user_goal="Run sovereign mission with post-quantum security",
        use_memory=False,
        use_sovereign_exec=True,
    )

    assert result.success is True
    assert result.verified is True
    assert result.sovereign_exec_report is not None
    assert result.sovereign_exec_report.pqc_verified is True
    assert result.sovereign_exec_report.tee_signed is True
    assert "Sovereign Executor:" in result.log


def test_orchestrator_jarvis_perception_wiring(mocked_orchestrator: SalehaOrchestrator) -> None:
    """Verify that use_jarvis wires Jarvis perception engine report into OrchestrationResult."""
    result: OrchestrationResult = mocked_orchestrator.execute_task(
        user_goal="Evaluate jarvis naive physics: apple on table, and agent sally believes basket but reality is box",
        use_memory=False,
        use_jarvis=True,
    )

    assert result.success is True
    assert result.verified is True
    assert result.jarvis_perception_report is not None
    assert result.jarvis_perception_report.physics is not None
    assert result.jarvis_perception_report.theory_of_mind is not None
    assert "Jarvis Perception:" in result.log


def test_orchestrator_chain_audit_wiring(mocked_orchestrator: SalehaOrchestrator) -> None:
    """Verify that use_chain_audit wires formal on-chain and TLA+ audit into OrchestrationResult."""
    result: OrchestrationResult = mocked_orchestrator.execute_task(
        user_goal="Audit escrow marketplace contract and tla consensus spec",
        use_memory=False,
        use_chain_audit=True,
    )

    assert result.success is True
    assert result.verified is True
    assert result.chain_audit_report is not None
    assert result.chain_audit_report.is_fully_verified is True
    assert result.chain_audit_report.contract_report.is_compliant is True
    assert result.chain_audit_report.tla_report.quorum_intersection_proved is True
    assert "Sovereign Chain Audit:" in result.log

