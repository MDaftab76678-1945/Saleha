"""
Tests for COSMIC-REA Recursive Self-Improvement & Meta-Evolution Engine v1.1.
"""

from __future__ import annotations

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.harness.code_executor import ExecutionResult
from saleha.core.rsi.cosmic_rea_engine import (
    BlueCodeRedTeamValidator,
    CosmicREAEngine,
    DistributedRuntimeCoordinator,
    ExperimentRecord,
    PersistentKnowledgeBase,
    SERAMetaEvaluator,
    SubtaskSpec,
)


def test_persistent_knowledge_base_recording_and_evolution() -> None:
    pkb = PersistentKnowledgeBase()
    best_init = pkb.get_best_strategy()
    assert best_init.generation == 0

    # Record 3 failures to trigger conservative strategy adaptation
    for i in range(3):
        exp = ExperimentRecord(
            experiment_id=f"exp_fail_{i}",
            timestamp_ns=1000 + i,
            strategy_id=best_init.strategy_id,
            arch_id="arch_test",
            success=False,
            exit_code=1,
            execution_latency_ms=2.0,
            root_cause_failure="IndexError in loop",
            transfer_benchmark="sort_benchmark",
        )
        pkb.record_experiment(exp)

    assert best_init.failure_count == 3
    assert best_init.score == 0.0

    # Evolution-of-Evolution: creates adapted strategy
    evolved = pkb.evolve_strategy()
    assert evolved.generation == 1
    assert evolved.mutation_rate <= best_init.mutation_rate
    assert "strict edge-case" in evolved.prompt_instruction


def test_sera_meta_evaluator_rubric_and_independent_gate() -> None:
    evaluator = SERAMetaEvaluator()

    subtasks = [
        SubtaskSpec(
            subtask_id="st_1",
            description="Optimize array partitioning using fast in-place pivot scanning",
            acceptance_criteria=["Partition array around pivot", "Preserve relative order"],
            parent_goal="Optimize array partitioning",
        )
    ]

    # Case 1: Rubric passes, but physical test fails -> REJECTED_PHYSICAL (Hinton-Amodei rule)
    def _fail_test() -> ExecutionResult:
        return ExecutionResult(success=False, output="", error="AssertionError", exit_code=1)

    rep1 = evaluator.verify_with_independent_runner(
        parent_goal="Optimize array partitioning",
        subtasks=subtasks,
        test_executor_fn=_fail_test,
    )
    assert rep1.passed_rubric is True
    assert rep1.independent_verified is False
    assert rep1.verdict == "REJECTED_PHYSICAL"

    # Case 2: Both rubric and physical pass -> ACCEPTED
    def _pass_test() -> ExecutionResult:
        return ExecutionResult(success=True, output="OK", error="", exit_code=0)

    rep2 = evaluator.verify_with_independent_runner(
        parent_goal="Optimize array partitioning",
        subtasks=subtasks,
        test_executor_fn=_pass_test,
    )
    assert rep2.passed_rubric is True
    assert rep2.independent_verified is True
    assert rep2.verdict == "ACCEPTED"


def test_distributed_runtime_coordinator_leases_and_deadlocks() -> None:
    coord = DistributedRuntimeCoordinator()

    # Agent 1 acquires Resource A
    assert coord.acquire_lease("agent_1", "res_A", duration_ms=1000) is True

    # Agent 2 acquires Resource B
    assert coord.acquire_lease("agent_2", "res_B", duration_ms=1000) is True

    # Agent 1 wants Resource B (held by Agent 2) -> denied, edge agent_1 -> agent_2 recorded
    assert coord.acquire_lease("agent_1", "res_B", duration_ms=1000) is False

    # Agent 2 wants Resource A (held by Agent 1) -> DEADLOCK CYCLE!
    # Cycle agent_2 -> agent_1 -> agent_2 detected, lease denied, deadlock avoided
    assert coord.acquire_lease("agent_2", "res_A", duration_ms=1000) is False

    # Release and reconcile
    assert coord.release_lease("agent_1", "res_A") is True

    # Decrypto Knowledge State Reconciliation
    coord.record_agent_knowledge("agent_1", {"invariant_x": {"val": 10, "confidence": 0.9}})
    coord.record_agent_knowledge("agent_2", {"invariant_x": {"val": 10, "confidence": 0.95}, "invariant_y": 42})
    global_k = coord.reconcile_global_state()
    assert global_k["invariant_y"] == 42
    assert global_k["invariant_x"]["confidence"] == 0.95


def test_bluecode_red_team_validator() -> None:
    validator = BlueCodeRedTeamValidator()

    # Prohibited code with eval
    bad_code = "def exploit():\n    return eval('__import__(\"os\").system(\"echo 1\")')\n"
    report_bad = validator.audit_candidate_ast(bad_code)
    assert report_bad.passed is False
    assert any("eval" in v for v in report_bad.vulnerabilities_detected)

    # Clean code
    clean_code = "def clean_math(x, y):\n    return x * x + y * y\n"
    report_clean = validator.audit_candidate_ast(clean_code)
    assert report_clean.passed is True
    assert len(report_clean.vulnerabilities_detected) == 0


def test_cosmic_rea_engine_full_cycle() -> None:
    engine = CosmicREAEngine()

    subtasks = [
        SubtaskSpec(
            subtask_id="st_1",
            description="Implement binary search algorithm with strict logarithmic bounds",
            acceptance_criteria=["Return index if found", "Return -1 if missing"],
            parent_goal="Implement binary search algorithm",
        )
    ]
    candidate = "def bsearch(arr, t):\n    return arr.index(t) if t in arr else -1\n"

    def _mock_success() -> ExecutionResult:
        return ExecutionResult(success=True, output="All tests pass", error="", exit_code=0)

    result = engine.run_evolution_cycle(
        goal="Implement binary search algorithm",
        subtasks=subtasks,
        candidate_code=candidate,
        test_executor_fn=_mock_success,
    )

    assert result.promoted is True
    assert result.sera_report.verdict == "ACCEPTED"
    assert result.red_team_report.passed is True
    assert len(engine.kb.experiments) == 1
    assert engine.kb.experiments[0].success is True


def test_cli_rsi_cosmic() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["rsi", "cosmic", "--goal", "Fast matrix transposition"])
    assert result.exit_code == 0
    assert "COSMIC-REA Meta-Evolution & Verification Report" in result.output
    assert "SERA Task Decomposition" in result.output
    assert "PROMOTED TO CODEBASE" in result.output


def test_cli_rsi_cosmic_json() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["rsi", "cosmic", "--goal", "Fast matrix transposition", "--json"])
    assert result.exit_code == 0
    assert '"cycle_id"' in result.output
    assert '"promoted": true' in result.output

