"""End-to-end tests for the live `saleha rsi` CLI commands wiring all new modules."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli


def test_rsi_bench_cli_json() -> None:
    res = CliRunner().invoke(cli, ["rsi", "bench", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["rvd_promoted"] is True
    assert data["cold_start_bug_blocked"] is True


def test_rsi_ledger_cli_json() -> None:
    res = CliRunner().invoke(cli, ["rsi", "ledger", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    ids = {e["id"] for e in data["entries"]}
    assert {"WS-01", "WS-05", "WS-07", "WS-14", "WS-15", "NAIF-v0.1", "CQ-v0.1"}.issubset(ids)


def test_rsi_firmware_scan_cli_json() -> None:
    res = CliRunner().invoke(cli, ["rsi", "firmware-scan", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["f1"] == 1.0
    assert data["total_fixtures"] == 14


def test_rsi_aiep_run_cli_json(tmp_path: Path) -> None:
    db_file = tmp_path / "aiep_cli.sqlite"
    res = CliRunner().invoke(cli, ["rsi", "aiep-run", "--db", str(db_file), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["accepted"] is True
    assert data["task_state"] == "Completed"
    assert db_file.exists()


def test_rsi_rust_check_cli_json() -> None:
    res = CliRunner().invoke(cli, ["rsi", "rust-check", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert all(data["aor_ck_parity"].values()) is True
    assert data["native"]["all_surfaces_present"] is True
    assert len(data["native"]["crates"]) >= 9


def test_rsi_tracks_check_cli_json() -> None:
    res = CliRunner().invoke(cli, ["rsi", "tracks-check", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["rtrh_conserved"] is True
    assert data["ws15_integrity_ok"] is True
    assert data["unified_dna_integrity_ok"] is True


def test_rsi_showcase_cli_json(tmp_path: Path) -> None:
    receipt = tmp_path / "receipt.json"
    res = CliRunner().invoke(cli, ["rsi", "showcase", "--skip-cargo", "--out", str(receipt), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["cloud_bytes_sent"] == 0
    assert data["stage_2_repo_ast_z3_audit"]["ast_security_flags"] == 0
    assert data["stage_3_crystal_oracle"]["all_6_checks_passed"] is True
    assert all(data["stage_4_safety_and_tamper_guards"].values()) is True
    assert receipt.exists()
