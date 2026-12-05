"""
Unit tests for MCTS Test-Time Compute & CEGIS Synthesis Engine
(saleha/core/verification/mcts_cegis_engine.py).
"""

from __future__ import annotations

from typing import Optional, Tuple

from saleha.core.harness.real_task_bench import run_in_subprocess
from saleha.core.verification.mcts_cegis_engine import (
    MCTSCEGISEngine,
    MCTSExecutionReport,
    MCTSNode,
)

FIBONACCI_TESTS = (
    "assert fibonacci(0) == 0\n"
    "assert fibonacci(1) == 1\n"
    "assert fibonacci(10) == 55\n"
    "try:\n"
    "    fibonacci(-1)\n"
    "except ValueError:\n"
    "    pass\n"
    "else:\n"
    "    raise AssertionError('negative input must raise ValueError')\n"
)


def real_evaluator(code: str) -> Tuple[bool, float, Optional[str]]:
    """A genuine evaluator: hidden tests execute in a subprocess."""
    passed, err = run_in_subprocess(code, FIBONACCI_TESTS, timeout=10)
    return (True, 1.0, None) if passed else (False, 0.0, err)


def test_mcts_node_uct_selection() -> None:
    """Verify Upper Confidence Bound for Trees (UCT) selection logic."""
    root = MCTSNode(code="def root(): pass", visits=10, value=5.0)
    child_a = MCTSNode(code="def a(): pass", parent=root, visits=5, value=2.5)
    child_b = MCTSNode(code="def b(): pass", parent=root, visits=2, value=1.8)
    root.children = [child_a, child_b]

    child_c = MCTSNode(code="def c(): pass", parent=root, visits=0, value=0.0)
    root.children.append(child_c)

    best = root.best_child()
    assert best == child_c, "Unvisited child must receive infinite UCT priority"


def test_mcts_refuses_without_evaluator() -> None:
    """No evaluator means no test ran; the engine must refuse to score code."""
    engine = MCTSCEGISEngine(max_simulations=10)
    report = engine.synthesize("def fibonacci(n):\n    return n\n")

    assert isinstance(report, MCTSExecutionReport)
    assert report.did_run is False
    assert report.is_verified is False
    assert report.total_simulations == 0
    assert "no test evaluator" in report.refusal_reason
    assert report.winning_score == 0.0


def test_mcts_cegis_synthesizes_negative_guard() -> None:
    """CEGIS resolves the real failing test by synthesizing a negative guard."""
    engine = MCTSCEGISEngine(max_simulations=10)

    initial_draft = (
        "def fibonacci(n: int) -> int:\n"
        "    if n == 0: return 0\n"
        "    if n == 1: return 1\n"
        "    return fibonacci(n - 1) + fibonacci(n - 2)\n"
    )

    report: MCTSExecutionReport = engine.synthesize(initial_draft, test_evaluator=real_evaluator)

    assert report.did_run is True
    assert report.is_verified is True
    assert "if n < 0:" in report.best_code
    assert "raise ValueError" in report.best_code
    assert report.winning_score == 1.0
    assert len(report.counterexamples_resolved) >= 1


def test_mcts_early_stopping_on_passing_candidate() -> None:
    """A candidate that already passes stops the search after one evaluation."""
    engine = MCTSCEGISEngine(max_simulations=20)
    perfect_code = (
        "def fibonacci(n: int) -> int:\n"
        "    if n < 0: raise ValueError('negative')\n"
        "    if n == 0: return 0\n"
        "    if n == 1: return 1\n"
        "    return fibonacci(n - 1) + fibonacci(n - 2)\n"
    )

    report = engine.synthesize(perfect_code, test_evaluator=real_evaluator)

    assert report.is_verified is True
    assert report.total_simulations == 1


def test_mcts_does_not_trust_a_high_score_that_did_not_pass() -> None:
    """A candidate is verified only when the evaluator says passed=True."""
    engine = MCTSCEGISEngine(max_simulations=3)

    def evaluator_that_fails(code: str) -> Tuple[bool, float, Optional[str]]:
        return False, 1.0, "assertion failed"

    report = engine.synthesize(
        "def fibonacci(n: int) -> int:\n    return n\n",
        test_evaluator=evaluator_that_fails,
    )
    assert report.did_run is True
    assert report.is_verified is False


def test_mcts_evaluator_exception_is_a_failure_not_a_pass() -> None:
    """An evaluator crash cannot be interpreted as success."""
    engine = MCTSCEGISEngine(max_simulations=2)

    def broken_evaluator(code: str) -> Tuple[bool, float, Optional[str]]:
        raise RuntimeError("sandbox unavailable")

    report = engine.synthesize("def f(): return 1\n", test_evaluator=broken_evaluator)
    assert report.is_verified is False
    assert report.winning_score == 0.0
