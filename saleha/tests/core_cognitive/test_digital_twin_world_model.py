"""Unit tests for Counterfactual Digital Twin World Model Simulation Engine."""

from saleha.core.cognitive import (
    CounterfactualTrajectory,
    DigitalTwinSimulationReport,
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
    assert report.blast_radius_pct <= 15.0
    assert report.failure_rate_pct <= 10.0
    assert "Verified safe" in report.mitigation_recommendation


def test_digital_twin_counterfactual_destructive_mutation() -> None:
    world_model = DigitalTwinWorldModel()

    # Destructive drop on critical database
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
    assert "Aborted: Blast radius" in report.mitigation_recommendation
