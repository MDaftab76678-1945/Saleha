"""Unit tests for the deterministic dependency-graph Digital Twin model."""

import pytest

from saleha.core.cognitive import (
    DigitalTwinWorldModel,
)


def test_digital_twin_counterfactual_safe_action() -> None:
    world_model = DigitalTwinWorldModel()

    report = world_model.simulate_counterfactuals(
        action_name="read_audit_metrics",
        target_resource="metrics_db",
        num_trajectories=100,
    )
    assert report.trajectories_simulated == 100
    assert report.is_safe_to_execute is True
    assert report.blast_radius_pct == 0.0
    assert report.failure_rate_pct == 0.0
    assert "Model-based estimate" in report.mitigation_recommendation
    assert report.is_model_based is True
    assert report.is_measured is False
    assert report.assumptions


def test_digital_twin_counterfactual_destructive_mutation() -> None:
    world_model = DigitalTwinWorldModel()

    report = world_model.simulate_counterfactuals(
        action_name="drop_table_users",
        target_resource="users_db",
        num_trajectories=100,
    )
    assert report.trajectories_simulated == 100
    assert report.is_safe_to_execute is False
    assert report.blast_radius_pct > 15.0
    assert report.failure_rate_pct > 10.0
    assert report.worst_case_perturbation != "none"
    assert "Model-based abort" in report.mitigation_recommendation
    assert "Zero ambient risk" not in report.mitigation_recommendation


def test_digital_twin_is_deterministic_and_validates_inputs() -> None:
    world_model = DigitalTwinWorldModel()
    first = world_model.simulate_counterfactuals("update_orders_db", "orders_db", 24)
    second = world_model.simulate_counterfactuals("update_orders_db", "orders_db", 24)
    first_d = first.to_dict()
    second_d = second.to_dict()
    first_d.pop("simulation_duration_ms")
    second_d.pop("simulation_duration_ms")
    assert first_d == second_d
    with pytest.raises(ValueError):
        world_model.simulate_counterfactuals("read_x", "users_db", 0)
    with pytest.raises(ValueError):
        world_model.simulate_counterfactuals("", "users_db", 10)
    with pytest.raises(ValueError):
        world_model.simulate_counterfactuals("read_x", "", 10)
