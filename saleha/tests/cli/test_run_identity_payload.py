"""`saleha run --json` reports the identity that produced the result."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

from click.testing import CliRunner

from saleha.cli.commands import cli

GENOME_ID = "ab" * 32


def _result(**overrides: object) -> SimpleNamespace:
    base = {
        "success": True,
        "final_code": "def add(a, b):\n    return a + b\n",
        "attempts": 1,
        "log": "Goal: x",
        "profile_used": "",
        "verified": False,
        "unverified_reason": "not executed",
        "genome_id": GENOME_ID,
        "dna_error": "",
        "rtl_spec": None,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_run_json_includes_the_genome_id() -> None:
    with patch("saleha.cli.commands.SalehaOrchestrator") as orch_cls:
        orch_cls.return_value.execute_task.return_value = _result()
        invoked = CliRunner().invoke(cli, ["run", "add two numbers", "--json"])

    assert invoked.exit_code == 0, invoked.output
    payload = json.loads(invoked.stdout)
    assert payload["genome_id"] == GENOME_ID
    assert payload["dna_error"] == ""


def test_run_json_reports_a_dna_error_instead_of_hiding_it() -> None:
    broken = _result(genome_id="", dna_error="DNA chain failed verification: hash mismatch")
    with patch("saleha.cli.commands.SalehaOrchestrator") as orch_cls:
        orch_cls.return_value.execute_task.return_value = broken
        invoked = CliRunner().invoke(cli, ["run", "add two numbers", "--json"])

    assert invoked.exit_code == 0, invoked.output
    payload = json.loads(invoked.stdout)
    assert payload["genome_id"] == ""
    assert "failed verification" in payload["dna_error"]
