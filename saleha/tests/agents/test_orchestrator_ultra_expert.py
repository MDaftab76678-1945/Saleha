"""
Unit tests for Saleha Orchestrator Ultra-Expert Wiring:
Mythos Interprocedural Taint Scanning and MCTS CEGIS Integration.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from saleha.agents.coder import CodeResult
from saleha.agents.planner import PlanResult
from saleha.agents.reviewer import ReviewResult
from saleha.orchestrator import OrchestrationResult, SalehaOrchestrator


@pytest.fixture
def ultra_expert_orchestrator() -> SalehaOrchestrator:
    """Deterministic orchestrator fixture for testing ultra-expert security gates."""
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
        code="def add(a: int, b: int) -> int:\n    return a + b\n",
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


def test_orchestrator_sovereign_taint_clean_code(ultra_expert_orchestrator: SalehaOrchestrator) -> None:
    """Verify clean code passes sovereign taint scan and attaches report."""
    result: OrchestrationResult = ultra_expert_orchestrator.execute_task(
        user_goal="Implement pure addition function",
        use_memory=False,
        use_taint_guard=True,
    )

    assert result.success is True
    assert result.verified is True
    assert result.taint_guard_report is not None
    assert result.taint_guard_report.is_secure is True
    assert "0 exploit chains detected" in result.log


def test_orchestrator_mcts_cegis_wiring(ultra_expert_orchestrator: SalehaOrchestrator) -> None:
    """MCTS runs only with a real generated suite, and that suite decides the result."""
    ultra_expert_orchestrator.coder.generate_tests.return_value = CodeResult(
        success=True,
        code=(
            "def test_add():\n"
            "    assert add(2, 3) == 5\n"
            "    assert add(-1, 1) == 0\n"
            "    assert add(0, 0) == 0\n"
        ),
        attempts=1,
        model_used="qwen2.5-coder:3b",
        language="python",
    )
    result: OrchestrationResult = ultra_expert_orchestrator.execute_task(
        user_goal="Synthesize algorithm with MCTS CEGIS exploration",
        use_memory=False,
        use_mcts_cegis=True,
        generate_tests=True,
    )

    assert result.success is True
    assert result.verified is True
    assert result.mcts_cegis_report is not None
    assert result.mcts_cegis_report.did_run is True
    assert result.mcts_cegis_report.is_verified is True
    assert result.mcts_cegis_report.total_simulations >= 1
    assert "MCTS CEGIS" in result.log


def test_orchestrator_mcts_skips_without_test_suite(ultra_expert_orchestrator: SalehaOrchestrator) -> None:
    """No suite means no evaluator: MCTS must refuse instead of grading heuristics."""
    result: OrchestrationResult = ultra_expert_orchestrator.execute_task(
        user_goal="Synthesize algorithm with MCTS CEGIS exploration",
        use_memory=False,
        use_mcts_cegis=True,
    )

    assert result.success is True
    assert result.mcts_cegis_report is None
    assert "MCTS CEGIS] skipped: no test suite" in result.log


def test_orchestrator_sovereign_taint_blocks_vulnerable_code(ultra_expert_orchestrator: SalehaOrchestrator) -> None:
    """Verify that vulnerable code with path traversal is BLOCKED by Sovereign Taint Guard."""
    # Force coder to emit code with unsanitized taint flow to a dangerous sink
    coder_mock = MagicMock()
    coder_mock.generate_code.return_value = CodeResult(
        success=True,
        code=(
            "def handle_request(request):\n"
            "    filename = request.args.get('file')\n"
            "    f = open(filename)\n"
            "    return f.read()\n"
        ),
        attempts=1,
        model_used="qwen2.5-coder:3b",
        language="python",
    )
    ultra_expert_orchestrator.coder = coder_mock

    result: OrchestrationResult = ultra_expert_orchestrator.execute_task(
        user_goal="Process request file upload",
        use_memory=False,
        use_taint_guard=True,
    )

    assert result.success is False
    assert result.verified is False
    assert "Sovereign Taint Guard" in result.log
    assert "BLOCKED" in result.log

