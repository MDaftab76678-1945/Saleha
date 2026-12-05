"""
Tests for MultiRealityEngine (COSMIC-REA X Multi-Reality Simulation & Morphogenesis).
"""

from __future__ import annotations

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.research.multi_reality_engine import (
    DynamicMorphogenesisEngine,
    MultiRealityEngine,
    MultiRealitySimulator,
    RealityType,
    TopologyMorphology,
)


def test_multi_reality_simulator_euclidean_and_hyperbolic() -> None:
    sim = MultiRealitySimulator(seed=42)
    initial_state = [0.1, 0.2, -0.1, 0.05]

    # Euclidean
    euc = sim.simulate_euclidean(initial_state, steps=5)
    assert euc.reality_type == RealityType.EUCLIDEAN_DISCRETE
    assert euc.geodesic_distance > 0.0
    assert euc.entropy_dissipation_ds > 0.0

    # Hyperbolic Poincare
    hyp = sim.simulate_hyperbolic_poincare(initial_state, steps=5)
    assert hyp.reality_type == RealityType.HYPERBOLIC_POINCARE
    assert hyp.geodesic_distance > 0.0
    assert hyp.entropy_dissipation_ds >= 0.0
    assert hyp.converged is True


def test_temporal_event_order_and_reversible_fredkin() -> None:
    sim = MultiRealitySimulator(seed=42)
    initial_state = [0.5, -0.2, 0.1, 0.8]

    # Temporal Event-Order
    event = sim.simulate_temporal_event_order(initial_state, events_count=6)
    assert event.reality_type == RealityType.TEMPORAL_EVENT_ORDER
    assert event.iterations == 6
    assert event.entropy_dissipation_ds == 0.0

    # Reversible Fredkin (Delta S = 0)
    fred = sim.simulate_reversible_fredkin(initial_state, steps=6)
    assert fred.reality_type == RealityType.REVERSIBLE_FREDKIN
    assert fred.entropy_dissipation_ds == 0.0
    assert fred.converged is True
    assert fred.invariant_conserved is True


def test_dynamic_morphogenesis_selection() -> None:
    engine = DynamicMorphogenesisEngine()

    p_low = engine.select_morphology(0.2)
    assert p_low.morphology == TopologyMorphology.LEAN_KERNEL
    assert p_low.active_nodes_count == 1

    p_med = engine.select_morphology(0.55)
    assert p_med.morphology == TopologyMorphology.HIERARCHICAL_OCTOPUS
    assert p_med.active_nodes_count == 8

    p_high = engine.select_morphology(0.85)
    assert p_high.morphology == TopologyMorphology.DECENTRALIZED_SHEAF_MESH
    assert p_high.active_nodes_count == 32


def test_multi_reality_engine_consensus_report() -> None:
    engine = MultiRealityEngine(seed=2026)
    state = [0.2 * (i + 1) for i in range(8)]

    report = engine.evaluate_across_realities(
        goal="Harmonize quantum tensor network across non-Archimedean topologies",
        initial_state=state,
        complexity=0.8,
    )

    assert report.realities_evaluated == 4
    assert report.realities_converged >= 3
    assert report.morphogenesis.morphology == TopologyMorphology.DECENTRALIZED_SHEAF_MESH
    assert report.zero_heat_reversibility_confirmed is True
    assert len(report.universal_invariants_verified) >= 2


def test_cli_frontier_reality() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "reality", "-c", "0.75"])
    assert result.exit_code == 0
    assert "COSMIC-REA X Dynamic Computational Morphogenesis" in result.output
    assert "Multi-Reality Cross-Axiomatic Simulation Report" in result.output
    assert "Universal Invariants Verified" in result.output


def test_cli_frontier_reality_json() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "reality", "-c", "0.25", "--json"])
    assert result.exit_code == 0
    assert '"realities_evaluated": 4' in result.output
    assert '"zero_heat_reversibility_confirmed": true' in result.output


def test_code_realities_temporal_order_converges_for_valid_code() -> None:
    engine = MultiRealityEngine(seed=2026)
    report = engine.evaluate_code_realities(
        code="def add(a, b):\n    total = a + b\n    return total\n",
        goal="Verify arithmetic helper",
    )

    assert report.realities_converged == 4
    assert report.ast_metrics["temporal_order_violations"] == []
    assert report.ast_metrics["temporal_definitions_checked"] >= 3
    assert any("Temporal" in inv for inv in report.universal_invariants_verified)


def test_code_realities_flags_read_before_definition() -> None:
    engine = MultiRealityEngine(seed=2026)
    report = engine.evaluate_code_realities(
        code=(
            "def broken(flag):\n"
            "    total = subtotal + 1\n"
            "    if flag:\n"
            "        subtotal = 2\n"
            "    return total\n"
        ),
        goal="Verify broken dataflow",
    )

    # Only the temporal reality failed; the others still measured normally.
    assert report.realities_converged == 3
    assert report.ast_metrics["temporal_order_violations"]
    assert "subtotal" in report.ast_metrics["temporal_order_violations"][0]
    assert not any("Temporal" in inv for inv in report.universal_invariants_verified)


def test_code_realities_empty_code_is_not_a_vacuous_pass() -> None:
    """No definitions means the temporal reality checked nothing, not that it passed."""
    engine = MultiRealityEngine(seed=2026)
    report = engine.evaluate_code_realities(code="", goal="Nothing to verify")

    assert report.ast_metrics["temporal_definitions_checked"] == 0
    assert not any("Temporal" in inv for inv in report.universal_invariants_verified)
    assert report.realities_converged == 3


def test_code_realities_global_reference_is_not_flagged() -> None:
    """A function reading a module-level name defined later is not a violation."""
    engine = MultiRealityEngine(seed=2026)
    report = engine.evaluate_code_realities(
        code=(
            "def describe():\n"
            "    return LATE_CONSTANT\n"
            "\n"
            "LATE_CONSTANT = 7\n"
        ),
        goal="Verify global resolution",
    )

    assert report.realities_converged == 4

