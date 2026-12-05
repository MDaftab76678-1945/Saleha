"""Ground-truth physical verification of AFT-X (Adaptive Field Topology Intelligence) engine."""

from __future__ import annotations

from saleha.core.research.aft_x_engine import (
    AFTXEngine,
    ArchitectureCandidateSpec,
    ComputationEvent,
    DynamicTopologyEngine,
    EventDrivenTemporalEngine,
    InformationField,
    RecursiveEvolutionEngine,
)


def test_information_field_diffusion_and_decay() -> None:
    """Assert field energy injection diffuses to adjacent cells and dissipates."""
    field = InformationField(num_cells=8, diffusion_coeff=0.3, decay_rate=0.05)
    assert field.total_energy == 0.0

    # Inject energy at index 3
    field.inject_energy(3, 10.0)
    assert field.total_energy == 10.0
    assert field.field_values[2] == 0.0
    assert field.field_values[4] == 0.0

    # Execute diffusion step
    field.step_diffusion(dt=1.0)

    # Neighboring cells 2 and 4 must receive diffused energy
    assert field.field_values[2] > 0.0
    assert field.field_values[4] > 0.0
    # Central cell energy should decrease
    assert field.field_values[3] < 10.0
    # Due to decay rate lambda > 0, total energy must decrease
    assert field.total_energy < 10.0


def test_dynamic_topology_multi_factor_routing() -> None:
    """Assert multi-factor routing metric evaluates semantic, structural, causal and temporal scores."""
    topo = DynamicTopologyEngine(alpha=0.4, beta=0.2, gamma=0.2, delta=0.2)

    # Add three nodes
    topo.add_node("agent_coder", [1.0, 0.0, 0.0])
    topo.add_node("agent_reasoner", [0.9, 0.1, 0.0])
    topo.add_node("agent_vision", [0.0, 1.0, 0.0])

    topo.add_edge("agent_coder", "agent_reasoner", weight=1.0, causal_transfer=0.9)
    topo.add_edge("agent_coder", "agent_vision", weight=0.5, causal_transfer=0.2)

    # Coder to Reasoner has high semantic alignment + high causal transfer
    score_reasoner = topo.compute_routing_score("agent_coder", "agent_reasoner")
    # Coder to Vision has low semantic alignment + low causal transfer
    score_vision = topo.compute_routing_score("agent_coder", "agent_vision")

    assert score_reasoner > score_vision
    assert 0.0 <= score_reasoner <= 1.0
    assert 0.0 <= score_vision <= 1.0


def test_topological_invariants_betti_numbers() -> None:
    """Assert Betti numbers correctly capture connected components (b_0) and cycles (b_1)."""
    topo = DynamicTopologyEngine()

    # Disconnected graph of 4 nodes: b_0 = 4, b_1 = 0
    for name in ["A", "B", "C", "D"]:
        topo.add_node(name, [0.0, 0.0])

    b0, b1 = topo.compute_betti_numbers()
    assert b0 == 4
    assert b1 == 0

    # Connect A-B, B-C: b_0 = 2, b_1 = 0
    topo.add_edge("A", "B")
    topo.add_edge("B", "C")
    b0, b1 = topo.compute_betti_numbers()
    assert b0 == 2
    assert b1 == 0

    # Form a cycle A-B-C-A: b_0 = 2, b_1 = 1
    topo.add_edge("C", "A")
    b0, b1 = topo.compute_betti_numbers()
    assert b0 == 2
    assert b1 == 1


def test_event_driven_state_transitions() -> None:
    """Assert computation advances through discrete priority-ordered event triggers."""
    temporal = EventDrivenTemporalEngine()
    field = InformationField(num_cells=4)
    topo = DynamicTopologyEngine()

    # Step on empty queue returns None
    assert temporal.step(field, topo) is None

    # Push two events with different priorities
    low_pri = ComputationEvent(
        event_id="e1",
        event_type="energy_injection",
        payload={"cell": 1, "amount": 2.0},
        source="sensor",
        priority=1,
    )
    high_pri = ComputationEvent(
        event_id="e2",
        event_type="energy_injection",
        payload={"cell": 0, "amount": 5.0},
        source="critical_trigger",
        priority=10,
    )

    temporal.push_event(low_pri)
    temporal.push_event(high_pri)

    # First step should process high_pri event (cell 0 injected with 5.0)
    # Energy diffuses to adjacent cells 1 and 3, but opposite cell 2 remains 0.0
    state1 = temporal.step(field, topo)
    assert state1 is not None
    assert state1.step == 1
    assert field.field_values[0] > 0.0
    assert field.field_values[1] > 0.0
    assert field.field_values[2] == 0.0

    # Second step should process low_pri event (cell 1 injected with 2.0)
    state2 = temporal.step(field, topo)
    assert state2 is not None
    assert state2.step == 2
    assert field.field_values[1] > 0.0


def test_recursive_evolution_utility_scoring() -> None:
    """Assert multi-objective utility function J(a_k) prioritizes quality and penalizes cost/latency."""
    evo = RecursiveEvolutionEngine(
        w_quality=0.40,
        w_generalization=0.25,
        w_robustness=0.15,
        w_cost=0.10,
        w_latency=0.10,
    )

    # Candidate 1: High quality, low cost
    cand1 = ArchitectureCandidateSpec(
        candidate_id="arch_opt",
        generation=1,
        quality_score=0.95,
        generalization_score=0.90,
        robustness_score=0.85,
        compute_cost=0.10,
        latency=0.15,
    )

    # Candidate 2: Low quality, expensive
    cand2 = ArchitectureCandidateSpec(
        candidate_id="arch_bloat",
        generation=1,
        quality_score=0.40,
        generalization_score=0.30,
        robustness_score=0.50,
        compute_cost=0.90,
        latency=0.80,
    )

    u1 = evo.evaluate_utility(cand1)
    u2 = evo.evaluate_utility(cand2)

    assert u1 > u2
    best = evo.select_best_candidate([cand1, cand2])
    assert best is not None
    assert best.candidate_id == "arch_opt"


def test_aft_x_engine_integrated_orchestration() -> None:
    """Assert master AFTXEngine coordinates field, topology, events, and simulation steps."""
    aft = AFTXEngine(num_field_cells=8)

    # Submit events
    aft.submit_event("energy_injection", {"cell": 2, "amount": 8.0}, source="input_stream", priority=5)
    aft.submit_event("energy_injection", {"cell": 5, "amount": 4.0}, source="input_stream", priority=2)

    # Advance simulation
    states = aft.advance_simulation(max_steps=5)
    assert len(states) == 2
    assert states[0].field_energy > 0.0
    assert states[1].step == 2
    # Event queue is now drained
    assert len(aft.temporal_engine.event_queue) == 0
