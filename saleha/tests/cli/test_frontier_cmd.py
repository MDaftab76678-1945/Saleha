"""
Unit tests for Saleha Frontier CLI Command Group.
"""

from __future__ import annotations

import json

from click.testing import CliRunner

from saleha.cli.commands import cli


def test_frontier_help_succeeds() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "--help"])
    assert res.exit_code == 0
    assert "Frontier neuro-symbolic and mathematical physics toolset." in res.output


def test_frontier_scg_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "scg", "saleha/core/cognitive/syntax_code_graph.py", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["total_nodes"] > 0
    assert data["total_edges"] > 0
    assert "ast_child" in data["edge_breakdown"]


def test_frontier_smt_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "smt", "saleha/core/verification/formal_smt_verifier.py", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "formal_contracts" in data
    assert "differentiable_smt" in data


def test_frontier_lst_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "lst", "saleha/core/cognitive/syntax_code_graph.py", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["total_nodes"] > 0
    assert "lossless_reconstruction" in data


def test_frontier_tda_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "tda", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "betti_0" in data
    assert "topological_entropy" in data


def test_frontier_minkowski_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "minkowski", "--delta-tokens", "5.0", "--delta-ast", "1.0", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "geodesic_distance" in data
    assert "minkowski_inner_product" in data


def test_frontier_train_qlora_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "train-qlora", "--steps", "2", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["success"] is True
    assert "training_interpreter" in data


def test_frontier_dgm_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "dgm", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["generations"] >= 1
    assert data["admitted_stepping_stones"] >= 1
    assert "sum(items)" in data["active_kernel_code"]


def test_frontier_lco_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "lco", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "initial_free_energy" in data
    assert "final_free_energy" in data
    assert data["is_healthy"] is True
    assert "healed_source" in data


def test_frontier_hss_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "hss", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["initial_superposed_states"] >= 1
    assert data["ground_state_probability"] > 0.0
    assert "sum(items)" in data["collapsed_source"]


def test_frontier_sovereign_exec_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "sovereign-exec", "--task", "Cryptographic proof mission", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "success" in data
    assert "pqc_verified" in data
    assert "guardrails_passed" in data


def test_frontier_jarvis_full_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "jarvis", "--mode", "full", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "summary" in data
    assert "physics_stable" in data
    assert "has_false_belief" in data
    assert "analogy_score" in data


def test_frontier_on_chain_audit_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "on-chain-audit", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["is_fully_verified"] is True
    assert "summary" in data


def test_frontier_taint_scan_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "taint-scan", "saleha/core/security/sovereign_taint_engine.py", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert "is_secure" in data
    assert data["total_violations"] == 0
    assert data["is_secure"] is True


def test_frontier_mcts_cegis_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "mcts-cegis", "--simulations", "5", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["is_verified"] is True
    assert data["total_simulations"] >= 1
    assert "best_code" in data


def test_frontier_cegis_proven_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "cegis", "--pre", "x >= 0", "--post", "x + 1 > x", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["status"] == "PROVEN"
    assert data["verified"] is True
    assert data["counterexample"] is None


def test_frontier_cegis_counterexample_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "cegis", "--pre", "x >= 0", "--post", "x - 1 >= 0", "--json"])
    data = json.loads(res.output)
    assert data["status"] == "COUNTEREXAMPLE_FOUND"
    assert data["verified"] is False
    assert data["counterexample"] == {"x": "0"}


def test_frontier_cegis_synthesis_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "cegis", "--synthesize", "--pre", "x >= 0", "--template", "fx > x", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["status"] == "SYNTHESIZED_AND_PROVEN"
    assert data["synthesized"] is True
    assert data["solution"] == "1.0 * x + 1.0"


def test_frontier_deep_research_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["frontier", "research", "memory verification loop", "--json"])
    assert res.exit_code == 0
    data = json.loads(res.output)
    assert data["topic"] == "memory verification loop"
    assert len(data["hypotheses"]) >= 2
    assert data["verified_claim_count"] >= 0
    assert "recommendations" in data



