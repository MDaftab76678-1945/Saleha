"""
Tests for Saleha Harness² Recursive Agent Self-Evolution Engine.
"""

from typing import Tuple

import pytest
from saleha.core.loop.harness_squared_engine import (
    EvolutionCycleResult,
    HarnessConfig,
    HarnessMutation,
    HarnessSquaredEngine,
    InnerTaskOutcome,
    harness_squared_engine,
)


def test_harness_config_defaults() -> None:
    cfg = HarnessConfig()
    assert cfg.generation == 1
    assert "ast_check" in cfg.active_tools
    assert "NO_BARE_EXCEPT" in cfg.guard_rules
    assert cfg.max_repair_iterations == 4


def test_inner_loop_clean_execution() -> None:
    engine = HarnessSquaredEngine()
    clean_code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    outcome = engine.execute_inner_loop(task_id="task_clean_01", code_candidate=clean_code)

    assert isinstance(outcome, InnerTaskOutcome)
    assert outcome.success is True
    assert outcome.iterations_used == 1
    assert outcome.residual_delta == 0
    assert outcome.exit_code == 0
    assert outcome.error_trace is None


def test_inner_loop_syntax_repair() -> None:
    engine = HarnessSquaredEngine()
    broken_code = "def compute(x)\n    return x * 2\n"
    outcome = engine.execute_inner_loop(task_id="task_syn_02", code_candidate=broken_code)

    assert outcome.success is True
    assert outcome.iterations_used >= 2
    assert outcome.residual_delta == 0
    assert outcome.exit_code == 0
    assert any("syntax_repair" in patch for patch in outcome.applied_patches)


def test_inner_loop_guard_mitigation() -> None:
    engine = HarnessSquaredEngine()
    bare_except_code = (
        "def safe_run():\n"
        "    try:\n"
        "        pass\n"
        "    except:\n"
        "        return False\n"
        "    return True\n"
    )
    outcome = engine.execute_inner_loop(task_id="task_guard_03", code_candidate=bare_except_code)

    assert outcome.success is True
    assert outcome.residual_delta == 0
    assert any("guard_repair" in patch for patch in outcome.applied_patches)


def test_inner_loop_verification_hook_failure() -> None:
    engine = HarnessSquaredEngine(initial_harness=HarnessConfig(max_repair_iterations=2))

    def strict_verifier(code: str) -> Tuple[bool, int, str]:
        return (False, 42, "Simulated physical sandbox failure")

    candidate = "def fn():\n    return 1\n"
    outcome = engine.execute_inner_loop(
        task_id="task_fail_04",
        code_candidate=candidate,
        verification_fn=strict_verifier,
    )

    assert outcome.success is False
    assert outcome.residual_delta == 1
    assert outcome.exit_code == 42
    assert outcome.error_trace == "Simulated physical sandbox failure"


def test_reflect_and_evolve_outer_loop() -> None:
    engine = HarnessSquaredEngine()

    # Empty history edge case
    empty_res = engine.reflect_and_evolve_outer_loop([])
    assert isinstance(empty_res, EvolutionCycleResult)
    assert empty_res.evolution_accepted is False
    assert empty_res.previous_generation == 1
    assert empty_res.new_generation == 1

    # Populate with failing traces
    failing_outcome_1 = InnerTaskOutcome(
        task_id="task_ast_err",
        success=False,
        iterations_used=4,
        residual_delta=1,
        exit_code=1,
        error_trace="SyntaxError at line 3: invalid syntax",
    )
    failing_outcome_2 = InnerTaskOutcome(
        task_id="task_guard_err",
        success=False,
        iterations_used=4,
        residual_delta=1,
        exit_code=2,
        error_trace="Guard violations: Bare except at line 5",
    )

    evol_res = engine.reflect_and_evolve_outer_loop([failing_outcome_1, failing_outcome_2])

    assert evol_res.evolution_accepted is True
    assert evol_res.previous_generation == 1
    assert evol_res.new_generation == 2
    assert evol_res.skills_distilled >= 1
    assert len(evol_res.mutations_applied) >= 2
    assert evol_res.benchmark_pass_rate_after > evol_res.benchmark_pass_rate_before
    assert engine.harness.generation == 2
    assert "STRICT_CFG_VALIDATION" in engine.harness.guard_rules
