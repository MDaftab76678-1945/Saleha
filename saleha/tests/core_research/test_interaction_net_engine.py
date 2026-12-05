"""Tests for Saleha Core: Lafont Interaction Net Graph Particle Reduction Engine."""

from __future__ import annotations

from saleha.core.research.interaction_net_engine import (
    InteractionNetReport,
    LafontInteractionEngine,
    NodeType,
)


def test_interaction_net_annihilation() -> None:
    """Verifies Lafont annihilation rule: CON <-> CON cancels out instantly."""
    engine = LafontInteractionEngine()
    con1 = engine.create_node(NodeType.CON, label=0)
    con2 = engine.create_node(NodeType.CON, label=0)

    # Link principal ports (slot 0)
    engine.link(con1.id, 0, con2.id, 0)
    assert len(engine.find_active_pairs()) == 1

    acted = engine.reduce_step()
    assert acted is True
    assert engine.annihilations == 1
    assert len(engine.nodes) == 0
    assert len(engine.find_active_pairs()) == 0


def test_interaction_net_erasure() -> None:
    """Verifies that an ERA node destroys target binary nodes and propagates."""
    engine = LafontInteractionEngine()
    con = engine.create_node(NodeType.CON)
    era = engine.create_node(NodeType.ERA)

    # Wire ERA to principal port of CON
    engine.link(con.id, 0, era.id, 0)
    acted = engine.reduce_step()
    assert acted is True
    assert engine.erasures == 1
    assert con.id not in engine.nodes
    assert era.id not in engine.nodes


def test_interaction_net_commutation_and_normal_form() -> None:
    """Verifies commutation and full reduction to Church-Rosser normal form."""
    engine = LafontInteractionEngine()
    engine.compile_duplication_benchmark(depth=2)

    assert len(engine.find_active_pairs()) >= 1
    report = engine.reduce_to_normal_form(max_steps=200)

    assert isinstance(report, InteractionNetReport)
    assert report.total_steps > 0
    assert report.is_normal_form is True
    assert report.active_pairs_remaining == 0
    assert report.reclaimed_nodes_count >= 0
    assert report.duration_ms >= 0.0


def test_cli_frontier_inet() -> None:
    """Verifies CLI command `saleha frontier inet`."""
    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "inet"])
    assert result.exit_code == 0
    assert "Lafont Interaction Net Particle Reduction Telemetry" in result.output
    assert "Annihilations" in result.output


def test_cli_frontier_inet_json() -> None:
    """Verifies CLI command `saleha frontier inet --json`."""
    import json

    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "inet", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "total_steps" in data
    assert "annihilations" in data

