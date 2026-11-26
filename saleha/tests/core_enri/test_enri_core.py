"""Tests for ENRI Core v0.1 deterministic simulator (Milestone 01)."""

from __future__ import annotations

import pytest

from saleha.core.enri import (
    ENRISimulator,
    ErrorClass,
    EvaluationMetrics,
    ResourceBudget,
    ResourceBudgetExceeded,
)


def _run_sequence(sim: ENRISimulator) -> dict:
    sim.step(
        subject="sensor_temp",
        action="observation_received",
        obj="cpu_core",
        context={
            "relation": "monitors",
            "weight": 0.9,
            "memory_key": "cpu_temp_state",
            "memory_value": "normal",
            "confidence": 0.8,
        },
        compute_cost=2.0,
        timestamp=1.0,
    )
    sim.step(
        subject="sensor_temp",
        action="observation_received",
        obj="cpu_core",
        context={
            "relation": "monitors",
            "weight": 0.95,
            "memory_key": "cpu_temp_state",
            "memory_value": "overheating",
            "confidence": 0.95,
            "predicted": "normal",
            "observed": "overheating",
        },
        compute_cost=3.0,
        timestamp=2.0,
    )
    return sim.state_digest()


def test_deterministic_event_history_and_state_transitions() -> None:
    sim_a = ENRISimulator()
    sim_b = ENRISimulator()
    digest_a = _run_sequence(sim_a)
    digest_b = _run_sequence(sim_b)
    assert digest_a == digest_b
    assert digest_a["event_count"] == 2
    assert digest_a["compute_used"] == 5.0


def test_memory_conflict_detected_and_pepe_classified() -> None:
    sim = ENRISimulator()
    first = sim.step(
        subject="mem",
        action="observation_received",
        context={"memory_key": "mode", "memory_value": "idle", "confidence": 0.7},
    )
    assert first.conflict is None

    second = sim.step(
        subject="mem",
        action="observation_received",
        context={
            "memory_key": "mode",
            "memory_value": "active",
            "confidence": 0.9,
            "predicted": "idle",
            "observed": "active",
        },
    )
    assert second.conflict is not None
    assert second.conflict.existing_value == "idle"
    assert second.conflict.incoming_value == "active"
    assert second.conflict.resolved_to == "active"
    assert second.error_class == ErrorClass.MEMORY_ERROR
    assert len(sim.memory.conflicts()) == 1


def test_topology_updates_pruning_and_restore() -> None:
    sim = ENRISimulator()
    sim.step(subject="a", action="link", obj="b", context={"relation": "causes", "weight": 0.9})
    sim.step(subject="b", action="link", obj="c", context={"relation": "weak", "weight": 0.1})

    before = sim.topology.measure(prediction_loss=0.0)
    assert before.node_count == 3
    assert before.edge_count == 2

    snap = sim.topology.snapshot()
    removed = sim.topology.prune_below(0.2)
    assert removed == 1
    after = sim.topology.measure(prediction_loss=0.0)
    assert after.edge_count == 1
    assert after.complexity_cost < before.complexity_cost

    sim.topology.restore(snap)
    assert sim.topology.measure().edge_count == 2


def test_digital_dna_gated_evolution_and_rollback() -> None:
    sim = ENRISimulator(budget=ResourceBudget(max_compute_units=50.0), min_safety=0.8)
    genesis_hash = sim.dna.active.version_hash
    baseline = EvaluationMetrics(performance=0.70, safety=0.90, resource_cost=10.0)

    # Reject unsafe mutation
    dec_unsafe, active_after_unsafe = sim.try_evolve(
        param_key="prune_threshold",
        new_value=0.5,
        baseline=baseline,
        candidate_metrics=EvaluationMetrics(performance=0.95, safety=0.50, resource_cost=10.0),
    )
    assert dec_unsafe.accepted is False
    assert "safety_below_min" in dec_unsafe.reason
    assert active_after_unsafe.version_hash == genesis_hash

    # Reject over-budget mutation
    dec_budget, active_after_budget = sim.try_evolve(
        param_key="prune_threshold",
        new_value=0.5,
        baseline=baseline,
        candidate_metrics=EvaluationMetrics(performance=0.95, safety=0.95, resource_cost=75.0),
    )
    assert dec_budget.accepted is False
    assert "resource_cost_exceeds_budget" in dec_budget.reason
    assert active_after_budget.version_hash == genesis_hash

    # Accept valid improvement and then rollback cleanly
    dec_ok, active_after_ok = sim.try_evolve(
        param_key="prune_threshold",
        new_value=0.35,
        baseline=baseline,
        candidate_metrics=EvaluationMetrics(performance=0.85, safety=0.92, resource_cost=12.0),
        extra_module="pepe_classifier",
    )
    assert dec_ok.accepted is True
    assert active_after_ok.version_hash != genesis_hash
    assert "pepe_classifier" in active_after_ok.modules

    rolled_back = sim.dna.rollback()
    assert rolled_back.version_hash == genesis_hash


def test_resource_budget_never_violated() -> None:
    sim = ENRISimulator(budget=ResourceBudget(max_compute_units=5.0, max_steps=10))
    sim.step(subject="s1", action="tick", compute_cost=3.0)
    with pytest.raises(ResourceBudgetExceeded):
        sim.step(subject="s2", action="tick", compute_cost=3.0)
    assert sim.resources.compute_used == 3.0
