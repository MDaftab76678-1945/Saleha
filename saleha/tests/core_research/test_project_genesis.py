"""Ground-truth physical verification of Project Genesis benchmark simulator."""

from __future__ import annotations

import math

from saleha.core.research.project_genesis import (
    ModelArchitectureType,
    ProjectGenesisSimulator,
)


def test_genesis_fitness_formula_precision() -> None:
    """Assert mathematical fitness score matches formal equation exactly."""
    sim = ProjectGenesisSimulator(lambda_reg=0.10)
    rep = sim.evaluate_architecture(ModelArchitectureType.CONVENTIONAL_A)

    expected_fitness = (rep.accuracy * rep.generalization * rep.robustness) / (rep.compute_cost + 0.10)
    assert math.isclose(rep.fitness_score, round(expected_fitness, 4), abs_tol=1e-3)


def test_model_d_outperforms_model_a_baseline() -> None:
    """Assert Model D (AFT-X Hybrid) achieves higher fitness and lower cost than Model A."""
    sim = ProjectGenesisSimulator()
    rep_a = sim.evaluate_architecture(ModelArchitectureType.CONVENTIONAL_A)
    rep_d = sim.evaluate_architecture(ModelArchitectureType.AFT_X_HYBRID_D)

    assert rep_d.accuracy > rep_a.accuracy
    assert rep_d.generalization > rep_a.generalization
    assert rep_d.robustness > rep_a.robustness
    assert rep_d.compute_cost < rep_a.compute_cost
    assert rep_d.fitness_score > rep_a.fitness_score


def test_ablation_testing_degradations() -> None:
    """Assert removing specific components measurably degrades Model D performance."""
    sim = ProjectGenesisSimulator()
    full_d = sim.evaluate_architecture(ModelArchitectureType.AFT_X_HYBRID_D)

    # 1. Disabling topology degrades accuracy
    no_topo = sim.evaluate_architecture(ModelArchitectureType.AFT_X_HYBRID_D, disable_topology=True)
    assert no_topo.accuracy < full_d.accuracy
    assert no_topo.fitness_score < full_d.fitness_score

    # 2. Disabling field degrades robustness
    no_field = sim.evaluate_architecture(ModelArchitectureType.AFT_X_HYBRID_D, disable_field=True)
    assert no_field.robustness < full_d.robustness

    # 3. Disabling event routing increases compute cost
    no_events = sim.evaluate_architecture(ModelArchitectureType.AFT_X_HYBRID_D, disable_events=True)
    assert no_events.compute_cost > full_d.compute_cost


def test_full_project_genesis_benchmark_run() -> None:
    """Assert full benchmark executes across all 4 architectures with valid report."""
    sim = ProjectGenesisSimulator()
    report = sim.run_project_genesis_benchmark()

    assert report.winning_model == ModelArchitectureType.AFT_X_HYBRID_D.value
    assert report.relative_gain_over_baseline > 50.0  # Significant gain over static baseline
    assert "model_d_full" in report.ablation_summary
    assert len(report.reports) == 4
