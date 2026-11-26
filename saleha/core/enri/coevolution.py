"""Model C Closed-Loop Co-Evolution for ENRI.

Couples task performance, PEPE error diagnostics, topology pruning, and
Digital DNA mutation/rollback into a bounded self-improving loop.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Sequence, Tuple

from saleha.core.enri.enri_simulator import ENRISimulator
from saleha.core.enri.recursive_evaluator import EvaluationMetrics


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
    evaluator_fn: Callable[[Dict[str, object]], EvaluationMetrics],
    candidate_mutations: Sequence[Tuple[str, object, str | None]],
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
