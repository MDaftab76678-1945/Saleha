"""
Unit tests for Saleha SLH Mathematical Research Lab (ZetaExplorer, PrimeDistributionEngine, ZetaProofDAG).
"""

from __future__ import annotations

import math
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.research.slh_lab.slh_explorer import SlhExplorer, ZetaExplorer
from saleha.core.research.slh_lab.prime_distribution import PrimeDistributionEngine
from saleha.core.research.slh_lab.proof_dag_engine import (
    ZetaProofDAG,
    LemmaNode,
    NodeStatus,
)


def test_hardy_z_known_zeros() -> None:
    explorer = ZetaExplorer(dps=20)
    result = explorer.verify_known_zeros(count=3, tol=1e-5)
    assert result["verified"] is True
    assert result["zeros_checked"] == 3
    for detail in result["details"]:
        assert detail["passed"] is True
        assert detail["error"] < 1e-5


def test_riemann_siegel_theta_and_gram_points() -> None:
    explorer = ZetaExplorer(dps=20)
    # At Gram point g_0, theta(g_0) should be 0 mod pi
    g0 = explorer.gram_point(0)
    theta_g0 = explorer.riemann_siegel_theta(g0)
    assert abs(theta_g0) < 1e-5

    # At Gram point g_1, theta(g_1) should be pi
    g1 = explorer.gram_point(1)
    theta_g1 = explorer.riemann_siegel_theta(g1)
    assert abs(theta_g1 - math.pi) < 1e-5


def test_scan_zeros_critical_line() -> None:
    explorer = ZetaExplorer(dps=20)
    zeros = explorer.scan_zeros(t_min=13.0, t_max=22.0, step=0.25)
    assert len(zeros) >= 2
    # First zero near 14.1347
    assert abs(zeros[0].t_value - 14.1347) < 0.01
    # Second zero near 21.0220
    assert abs(zeros[1].t_value - 21.0220) < 0.01


def test_prime_counting_and_chebyshev() -> None:
    engine = PrimeDistributionEngine(dps=20)
    assert engine.prime_counting_pi(10.0) == 4
    assert engine.prime_counting_pi(100.0) == 25

    theta_val = engine.chebyshev_theta(30.0)
    psi_val = engine.chebyshev_psi(30.0)
    # By definition, psi(x) >= theta(x)
    assert psi_val >= theta_val
    assert theta_val > 0.0


def test_riemann_explicit_psi() -> None:
    engine = PrimeDistributionEngine(dps=20)
    explorer = ZetaExplorer(dps=20)
    # Using first 3 zeros
    gammas = explorer.KNOWN_FIRST_ZEROS[:3]
    psi_approx = engine.riemann_explicit_psi(x=100.0, zero_gammas=gammas)
    # psi(100) is approximately 94.13, explicit approximation should be close to 100
    assert 70.0 < psi_approx < 120.0

    audit = engine.audit_prime_bounds(x=3000.0)
    assert audit["pi_actual"] == 430
    assert audit["pi_schoenfeld_bound"] is not None
    assert audit["pi_within_bound"] is True


def test_zeta_proof_dag_canonical_soundness() -> None:
    dag = ZetaProofDAG.create_canonical_rh_graph()
    audit = dag.audit_soundness()
    assert audit["acyclic"] is True
    assert audit["sound"] is True
    assert audit["total_nodes"] == 14

    gaps = dag.get_open_gaps()
    gap_ids = [g.id for g in gaps]
    assert "riemann_hypothesis" in gap_ids
    assert "schoenfeld_bound" in gap_ids


def test_zeta_proof_dag_cycle_detection() -> None:
    dag = ZetaProofDAG()
    dag.add_node(LemmaNode(id="A", title="Node A", description="", status=NodeStatus.PROVEN_ANALYTICALLY))
    dag.add_node(LemmaNode(id="B", title="Node B", description="", status=NodeStatus.PROVEN_ANALYTICALLY))
    dag.add_node(LemmaNode(id="C", title="Node C", description="", status=NodeStatus.PROVEN_ANALYTICALLY))

    dag.add_dependency("B", "A")
    dag.add_dependency("C", "B")
    assert dag.is_acyclic() is True

    # Inject cycle: A requires C
    dag.add_dependency("A", "C")
    assert dag.is_acyclic() is False


def test_zeta_proof_dag_soundness_violation() -> None:
    dag = ZetaProofDAG()
    dag.add_node(LemmaNode(id="open_p", title="Open", description="", status=NodeStatus.OPEN_GAP))
    # Marked PROVEN but depends on open gap
    dag.add_node(LemmaNode(
        id="claimed_proven",
        title="Claimed",
        description="",
        status=NodeStatus.PROVEN_ANALYTICALLY,
        dependencies=["open_p"],
    ))

    audit = dag.audit_soundness()
    assert audit["sound"] is False
    assert len(audit["flawed_nodes"]) == 1
    assert audit["flawed_nodes"][0]["node_id"] == "claimed_proven"


def test_cli_frontier_zeta_json() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "zeta", "--json", "--count", "2", "--x", "50"])
    assert result.exit_code == 0
    assert "zero_verification" in result.output
    assert "prime_audit" in result.output
    assert "dag_audit" in result.output


def test_cli_frontier_slh_json() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "slh", "--json", "--count", "2", "--x", "50"])
    assert result.exit_code == 0
    assert "zero_verification" in result.output
    assert "prime_audit" in result.output
    assert "dag_audit" in result.output

