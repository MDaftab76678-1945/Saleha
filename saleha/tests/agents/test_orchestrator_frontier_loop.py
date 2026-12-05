"""Wiring and contract propagation tests for Saleha Orchestrator Frontier Loop.

Uses deterministic agent mocks to verify pipeline state wiring (Octopus, Multi-Reality, RTL)
without invoking local LLMs or asserting unexecuted model synthesis.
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

    # Mock Planner to return a valid plan
    orch.planner = MagicMock()
    orch.planner.create_plan.return_value = PlanResult(
        success=True,
        steps=["Implement pure calculation function", "Return arithmetic product"],
        raw_response="Plan: implement arithmetic function",
        recommendation="Proceed with direct implementation",
        complexity_score=0.75,
    )

    # Mock Coder to return clean Python arithmetic code
    orch.coder = MagicMock()
    orch.coder.generate_code.return_value = CodeResult(
        success=True,
        code="def compute(a, b):\n    return (a * 2) + b\n",
        attempts=1,
        model_used="qwen2.5-coder:3b",
        language="python",
    )

    # Mock Reviewer to approve
    orch.reviewer = MagicMock()
    orch.reviewer.review_code.return_value = ReviewResult(
        approved=True,
        feedback="Code is clean, pure, and well-typed.",
    )

    return orch


def test_orchestrator_loop_with_octopus(mocked_orchestrator: SalehaOrchestrator) -> None:
    """With only candidate+taint evidence, 2/8 arms vote: no quorum, no fake pass."""
    res = mocked_orchestrator.execute_task(
        user_goal="Build arithmetic accelerator",
        use_octopus=True,
        use_memory=False,
    )

    assert isinstance(res, OrchestrationResult)
    assert res.success is True
    assert res.consensus_outcome is not None
    assert res.consensus_outcome.central_decision == "INSUFFICIENT_EVIDENCE"
    assert res.consensus_outcome.quorum_met is False
    assert res.consensus_outcome.participating_arms == 2
    assert "[0/4] Octopus 9-Brain Swarm:" in res.log
    assert "[Octopus Measured Consensus] INSUFFICIENT_EVIDENCE" in res.log


def test_orchestrator_loop_with_multi_reality(mocked_orchestrator: SalehaOrchestrator) -> None:
    """use_multi_reality=True evaluates the generated code, not a synthetic vector."""
    res = mocked_orchestrator.execute_task(
        user_goal="Build arithmetic accelerator",
        use_multi_reality=True,
        use_memory=False,
    )

    assert isinstance(res, OrchestrationResult)
    assert res.success is True
    assert res.multi_reality_report is not None
    assert res.multi_reality_report.realities_evaluated == 4
    assert res.multi_reality_report.realities_converged == 4
    assert res.multi_reality_report.zero_heat_reversibility_confirmed is True
    assert res.multi_reality_report.ast_metrics.get("syntax_valid") is not False
    assert "[Multi-Reality]" in res.log


def test_orchestrator_loop_with_silicon_rtl(mocked_orchestrator: SalehaOrchestrator) -> None:
    """synthesize_rtl=True compiles verified Python into synthesizable Verilog RTL."""
    res = mocked_orchestrator.execute_task(
        user_goal="Build arithmetic accelerator",
        synthesize_rtl=True,
        use_memory=False,
    )

    assert isinstance(res, OrchestrationResult)
    assert res.success is True
    assert res.rtl_spec is not None
    assert res.rtl_spec.module_name == "rtl_compute"
    assert "module rtl_compute" in res.rtl_spec.verilog_code
    # No timing-driven synthesis ran, so no frequency may be claimed.
    assert res.rtl_spec.target_frequency_mhz is None
    assert "target frequency not measured" in res.log
    assert "[Silicon RTL Synthesizer]" in res.log


def test_orchestrator_loop_combined_frontier(mocked_orchestrator: SalehaOrchestrator) -> None:
    """All frontier systems run; four measured arms still stay below the 6/8 quorum."""
    res = mocked_orchestrator.execute_task(
        user_goal="Build arithmetic accelerator",
        use_octopus=True,
        use_multi_reality=True,
        synthesize_rtl=True,
        use_memory=False,
    )

    assert isinstance(res, OrchestrationResult)
    assert res.success is True
    assert res.consensus_outcome is not None
    assert res.consensus_outcome.central_decision == "INSUFFICIENT_EVIDENCE"
    assert res.consensus_outcome.participating_arms == 4
    assert res.multi_reality_report is not None
    assert res.rtl_spec is not None
    assert "[0/4] Octopus 9-Brain Swarm:" in res.log
    assert "[Multi-Reality]" in res.log
    assert "[Silicon RTL Synthesizer]" in res.log


def test_orchestrator_loop_with_full_consensus(mocked_orchestrator: SalehaOrchestrator) -> None:
    """With full_consensus=True, physical checks are measured and 6/8 quorum is achieved."""
    res = mocked_orchestrator.execute_task(
        user_goal="Build arithmetic accelerator",
        use_octopus=True,
        full_consensus=True,
        use_memory=False,
    )

    assert isinstance(res, OrchestrationResult)
    assert res.success is True
    assert res.consensus_outcome is not None
    assert res.consensus_outcome.central_decision == "UNIFIED_CONSENSUS_REACHED"
    assert res.consensus_outcome.quorum_met is True
    assert res.consensus_outcome.participating_arms >= 6
    assert "[Octopus Measured Consensus] UNIFIED_CONSENSUS_REACHED" in res.log


def test_orchestrator_loop_with_ttc_search(mocked_orchestrator: SalehaOrchestrator) -> None:
    """use_ttc=True activates Confidence-Filtered Beam Search with PRM guidance."""
    res = mocked_orchestrator.execute_task(
        user_goal="Build arithmetic accelerator",
        use_ttc=True,
        use_memory=False,
    )

    assert isinstance(res, OrchestrationResult)
    assert res.success is True
    assert res.ttc_search_report is not None
    assert res.ttc_search_report.success is True
    assert res.ttc_search_report.nodes_explored >= 1
    assert "[TTC Search] Verified candidate found" in res.log


def test_cli_run_frontier_flags() -> None:
    """Verifies that `saleha run` accepts --octopus, --multi-reality, --rtl, --ttc, and --full-consensus flags."""
    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    # Invoke with --help to confirm flags are registered and help texts render
    result = runner.invoke(cli, ["run", "--help"])
    assert result.exit_code == 0
    assert "--octopus" in result.output
    assert "--multi-reality" in result.output
    assert "--rtl" in result.output
    assert "--ttc" in result.output
    assert "--full-consensus" in result.output

