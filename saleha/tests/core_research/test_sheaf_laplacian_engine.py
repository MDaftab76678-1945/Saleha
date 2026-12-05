"""Tests for Saleha Core: Topological Cellular Sheaf Laplacian Agreement Engine."""

from __future__ import annotations

import pytest

from saleha.core.research.sheaf_laplacian_engine import (
    CellularSheafLaplacianEngine,
    SheafConsensusResult,
)


def test_sheaf_laplacian_zero_energy_on_exact_consensus() -> None:
    """Verifies that an identical belief state across agents yields exactly 0 Dirichlet energy."""
    engine = CellularSheafLaplacianEngine(default_dim=2)
    engine.add_agent("agent_1", dim=2)
    engine.add_agent("agent_2", dim=2)
    engine.add_sheaf_edge("agent_1", "agent_2")

    # Identical belief states
    states = {
        "agent_1": [3.14, 2.71],
        "agent_2": [3.14, 2.71],
    }

    energy = engine.compute_dirichlet_energy(states)
    assert energy == pytest.approx(0.0, abs=1e-9)

    obstructions = engine.detect_obstructions(states)
    assert len(obstructions) == 0


def test_sheaf_laplacian_detects_obstruction() -> None:
    """Verifies that clashing agent opinions are detected as topological obstruction edges."""
    engine = CellularSheafLaplacianEngine(default_dim=2)
    engine.add_agent("alpha", dim=2)
    engine.add_agent("beta", dim=2)
    engine.add_sheaf_edge("alpha", "beta")

    clashing_states = {
        "alpha": [10.0, 0.0],
        "beta": [0.0, 10.0],
    }

    energy = engine.compute_dirichlet_energy(clashing_states)
    assert energy > 50.0  # High cognitive dissonance

    obstructions = engine.detect_obstructions(clashing_states, threshold=1.0)
    assert len(obstructions) == 1
    assert obstructions[0][0] == "alpha"
    assert obstructions[0][1] == "beta"
    assert obstructions[0][2] > 50.0


def test_sheaf_laplacian_diffusive_consensus() -> None:
    """Verifies that gradient diffusion across the Sheaf Laplacian achieves harmonic consensus."""
    engine = CellularSheafLaplacianEngine(default_dim=2)
    agents = ["a1", "a2", "a3"]
    for aid in agents:
        engine.add_agent(aid, dim=2)

    # Line topology: a1 - a2 - a3
    engine.add_sheaf_edge("a1", "a2")
    engine.add_sheaf_edge("a2", "a3")

    initial_states = {
        "a1": [1.0, 2.0],
        "a2": [4.0, 5.0],
        "a3": [7.0, 8.0],
    }

    init_energy = engine.compute_dirichlet_energy(initial_states)
    assert init_energy > 0.0

    final_states, result = engine.diffuse_to_consensus(
        initial_states, learning_rate=0.1, max_steps=150, energy_tolerance=1e-4
    )

    assert isinstance(result, SheafConsensusResult)
    assert result.is_harmonic_consensus is True
    assert result.final_dirichlet_energy < 1e-4
    assert result.final_dirichlet_energy < init_energy
    assert len(result.obstruction_edges) == 0


def test_cli_frontier_sheaf_laplacian() -> None:
    """Verifies CLI command `saleha frontier sheaf-laplacian`."""
    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "sheaf-laplacian", "--agents", "3"])
    assert result.exit_code == 0
    assert "Sheaf Laplacian Multi-Agent Harmonic Consensus" in result.output
    assert "HARMONIC CONSENSUS" in result.output


def test_cli_frontier_sheaf_laplacian_json() -> None:
    """Verifies CLI command `saleha frontier sheaf-laplacian --json`."""
    import json

    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "sheaf-laplacian", "--agents", "3", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "final_dirichlet_energy" in data
    assert data["total_agents"] == 3
    assert data["is_harmonic_consensus"] is True

