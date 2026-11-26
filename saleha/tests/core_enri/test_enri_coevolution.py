"""Tests for Model C closed-loop co-evolution in ENRI."""

from __future__ import annotations

from saleha.core.enri import (
    ENRISimulator,
    EvaluationMetrics,
    ResourceBudget,
    run_coevolution_cycle,
)


def test_model_c_coevolution_improves_and_rejects_regressions() -> None:
    sim = ENRISimulator(budget=ResourceBudget(max_compute_units=50.0), min_safety=0.85)

    def eval_policy(params: dict) -> EvaluationMetrics:
        thresh = float(params.get("prune_threshold", 0.2))
        if thresh > 0.7:
            # Unsafe over-pruning regression
            return EvaluationMetrics(performance=0.95, safety=0.40, resource_cost=8.0)
        if thresh >= 0.35:
            # Sweet spot: higher performance, safe, within budget
            return EvaluationMetrics(performance=0.90, safety=0.93, resource_cost=11.0)
        return EvaluationMetrics(performance=0.72, safety=0.91, resource_cost=12.0)

    report = run_coevolution_cycle(
        simulator=sim,
        evaluator_fn=eval_policy,
        candidate_mutations=[
            ("prune_threshold", 0.90, None),            # must reject (unsafe)
            ("prune_threshold", 0.40, "auto_pruner"),   # must accept (0.72 -> 0.90)
            ("prune_threshold", 0.15, None),            # must reject (no gain)
        ],
    )

    assert report.improved is True
    assert report.initial_performance == 0.72
    assert report.final_performance == 0.90
    assert report.mutations_attempted == 3
    assert report.mutations_accepted == 1
    assert report.mutations_rejected == 2
    assert report.final_genome_hash != report.initial_genome_hash
    assert "auto_pruner" in sim.dna.active.modules
