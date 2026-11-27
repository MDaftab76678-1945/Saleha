"""Tests for Saleha CLI categorized Rich help, typo suggestions, and command browser."""

from __future__ import annotations

import json

from click.testing import CliRunner

from saleha.cli.commands import cli


def test_categorized_help_and_no_args_banner() -> None:
    runner = CliRunner()

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "Core Coding & Repair" in help_res.output
    assert "ENRI & Intelligence" in help_res.output
    assert "Verification & Security" in help_res.output
    assert "Quickstart:" in help_res.output

    bare_res = runner.invoke(cli, [])
    assert bare_res.exit_code == 0
    assert "SALEHA AI" in bare_res.output


def test_typo_suggestion_and_commands_explorer() -> None:
    runner = CliRunner()

    typo = runner.invoke(cli, ["enir"])
    assert typo.exit_code != 0
    assert "Did you mean: enri" in typo.output

    cmds = runner.invoke(cli, ["commands", "--filter", "enri", "--json"])
    assert cmds.exit_code == 0
    rows = json.loads(cmds.output)
    assert any(r["command"] == "enri" for r in rows)

    start_omni = runner.invoke(cli, ["start", "-c", "7"])
    assert start_omni.exit_code == 0
    assert "Protein" in start_omni.output
