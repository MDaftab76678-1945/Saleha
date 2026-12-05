"""
Unit tests for Saleha CLI recurrent depth & Looped Transformer commands.
"""

from __future__ import annotations

import json

from click.testing import CliRunner

from saleha.cli.commands import cli


def test_cli_recurrent_simulate() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["recurrent", "simulate", "--tokens", "1,2,3", "--loops", "5", "--json-out"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["token_ids"] == [1, 2, 3]
    assert data["core_physical_layers"] == 2
    assert data["effective_depth"] == data["core_physical_layers"] * data["recurrent_loops_executed"]


def test_cli_recurrent_surgery() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["recurrent", "surgery", "--dim", "4", "--json-out"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["dimension"] == 4
    assert data["residual_projection"] < 1e-5
    assert data["eliminated"] is True


def test_cli_recurrent_circuit() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["recurrent", "circuit", "--dim", "4"])
    assert result.exit_code == 0
    assert "Identity Routing" in result.output
    assert "State Accumulator" in result.output


def test_cli_recurrent_microlora() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["recurrent", "microlora", "--json-out"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["target_corrected"] is True
    assert data["residual_error"] < 1e-5
    assert data["non_target_invariance"] == 1.0

