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

