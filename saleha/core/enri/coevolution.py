"""Model C Closed-Loop Co-Evolution for ENRI.

Couples task performance, PEPE error diagnostics, topology pruning, and
Digital DNA mutation/rollback into a bounded self-improving loop.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from saleha.core.enri.enri_simulator import ENRISimulator
from saleha.core.enri.recursive_evaluator import EvaluationMetrics
from saleha.core.enri.rule_evolve import (
    HarnessRuleVariant,
    RuleEvolutionReport,
    RuleEvolveEngine,
    SelfImprovementMemory,
)


@dataclass(frozen=True)
class CoEvolutionReport:
    """Measured before/after summary of a closed-loop co-evolution run."""

    initial_genome_hash: str
    final_genome_hash: str
    initial_performance: float
    final_performance: float
    mutations_attempted: int
    mutations_accepted: int
    mutations_rejected: int
    improved: bool


def run_coevolution_cycle(
    simulator: ENRISimulator,
    evaluator_fn: Callable[[dict[str, object]], EvaluationMetrics],
    candidate_mutations: Sequence[tuple[str, object, str | None]],
) -> CoEvolutionReport:
    """Autonomously test candidate mutations and keep only verified improvements."""
    initial_hash = simulator.dna.active.version_hash
    baseline = evaluator_fn(dict(simulator.dna.active.parameters))
    initial_perf = baseline.performance

    attempted = 0
    accepted = 0
    rejected = 0

    for param_key, new_value, extra_module in candidate_mutations:
        attempted += 1
        trial_params = dict(simulator.dna.active.parameters)
        trial_params[param_key] = new_value
        cand_metrics = evaluator_fn(trial_params)
        decision, _ = simulator.try_evolve(
            param_key=param_key,
            new_value=new_value,
            baseline=baseline,
            candidate_metrics=cand_metrics,
            extra_module=extra_module,
        )
        if decision.accepted:
            accepted += 1
            baseline = cand_metrics
        else:
            rejected += 1

    final_hash = simulator.dna.active.version_hash
    return CoEvolutionReport(
        initial_genome_hash=initial_hash,
        final_genome_hash=final_hash,
        initial_performance=initial_perf,
        final_performance=baseline.performance,
        mutations_attempted=attempted,
        mutations_accepted=accepted,
        mutations_rejected=rejected,
        improved=baseline.performance > initial_perf,
    )


@dataclass(frozen=True)
class AlgorithmTournamentResult:
    """Measured AlphaEvolve-style benchmark result across candidate implementations."""

    winner_label: str
    winner_source: str
    baseline_ms: float
    winner_ms: float
    speedup: float
    candidates_tested: int
    candidates_passed: int


def run_algorithm_tournament(
    module_name: str,
    baseline_source: str,
    candidates: Sequence[tuple[str, str]],
    bench_script: str,
    timeout_s: float = 15.0,
) -> AlgorithmTournamentResult:
    """Benchmark candidate algorithms in isolated subdirs; pick fastest passing one."""
    best_label = "baseline"
    best_src = baseline_source
    baseline_ms = float("inf")
    best_ms = float("inf")
    passed_count = 0

    all_entries: list[tuple[str, str]] = [("baseline", baseline_source), *candidates]
    for label, src in all_entries:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / f"{module_name}.py").write_text(src, encoding="utf-8")
            (root / "run_bench.py").write_text(bench_script, encoding="utf-8")
            t0 = time.perf_counter_ns()
            try:
                proc = subprocess.run(
                    [sys.executable, "run_bench.py"],
                    cwd=str(root),
                    capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                    timeout=timeout_s,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                continue
            elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
            if proc.returncode != 0:
                continue
            passed_count += 1
            if label == "baseline":
                baseline_ms = elapsed_ms
            if elapsed_ms < best_ms:
                best_ms = elapsed_ms
                best_label = label
                best_src = src

    if baseline_ms == float("inf"):
        baseline_ms = best_ms if best_ms != float("inf") else 0.0
    if best_ms == float("inf"):
        best_ms = 0.0
    speedup = (baseline_ms / best_ms) if (best_ms > 0.0 and baseline_ms > 0.0) else 1.0
    return AlgorithmTournamentResult(
        winner_label=best_label,
        winner_source=best_src,
        baseline_ms=round(baseline_ms, 3),
        winner_ms=round(best_ms, 3),
        speedup=round(speedup, 3),
        candidates_tested=len(all_entries),
        candidates_passed=passed_count,
    )


def evolve_algorithm_with_llm(
    module_name: str,
    baseline_source: str,
    bench_script: str,
    generator_fn: Callable[[str], str],
    num_candidates: int = 2,
    timeout_s: float = 15.0,
) -> AlgorithmTournamentResult:
    """Ask a model generator for faster implementations and run a timed tournament."""
    candidates: list[tuple[str, str]] = []
    prompt = (
        f"Optimize this Python module `{module_name}.py` for maximum speed while "
        "preserving exact semantics and function signatures. Output ONLY a ```python block.\n\n"
        + baseline_source
    )
    for idx in range(max(1, num_candidates)):
        raw = generator_fn(prompt)
        match = re.search(r"```(?:python)?\s*\n(.*?)```", raw or "", re.DOTALL)
        code = (match.group(1) if match else (raw or "")).strip()
        if code:
            candidates.append((f"llm_cand_{idx + 1}", code + "\n"))

    return run_algorithm_tournament(
        module_name=module_name,
        baseline_source=baseline_source,
        candidates=candidates,
        bench_script=bench_script,
        timeout_s=timeout_s,
    )


@dataclass(frozen=True)
class CoupledCoEvolutionReport:
    """Combined outcome of Digital DNA evolution + RuleEvolve SIM harness evolution."""

    dna_report: CoEvolutionReport
    rule_report: RuleEvolutionReport
    final_cpg_depth: int
    final_token_budget: int
    overall_improved: bool


def run_coupled_rule_and_dna_coevolution(
    *,
    simulator: ENRISimulator,
    dna_evaluator_fn: Callable[[dict[str, object]], EvaluationMetrics],
    baseline_rule: HarnessRuleVariant,
    rule_evaluator_fn: Callable[
        [HarnessRuleVariant], tuple[float, float, float, float, Sequence[str]]
    ],
    sim_db_path: Path | None = None,
    generations: int = 2,
) -> CoupledCoEvolutionReport:
    """Co-evolve RuleEvolve harness directives (backed by SIM) and Digital DNA genome."""
    sim_mem = SelfImprovementMemory(db_path=sim_db_path)
    rule_report = RuleEvolveEngine(sim_memory=sim_mem).evolve(
        baseline=baseline_rule,
        evaluator_fn=rule_evaluator_fn,
        generations=generations,
    )
    winner = rule_report.promoted_rule
    dna_report = run_coevolution_cycle(
        simulator=simulator,
        evaluator_fn=dna_evaluator_fn,
        candidate_mutations=(
            ("cpg_hop_depth", winner.cpg_hop_depth, "rule_evolve_sim"),
            ("token_budget", winner.token_budget, None),
        ),
    )
    return CoupledCoEvolutionReport(
        dna_report=dna_report,
        rule_report=rule_report,
        final_cpg_depth=winner.cpg_hop_depth,
        final_token_budget=winner.token_budget,
        overall_improved=dna_report.improved or rule_report.promoted,
    )
