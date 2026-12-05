"""Unit and integration tests for Autonomous AGI Mind Heartbeat Daemon."""

from __future__ import annotations

import json
import shutil
import tempfile
import time
from pathlib import Path
from typing import Generator

import pytest
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.cognitive.autonomous_mind_heartbeat import (
    AutonomousMindHeartbeat,
    ConjectureDomain,
)


@pytest.fixture
def temp_heartbeat_dir() -> Generator[Path, None, None]:
    temp_p = Path(tempfile.mkdtemp(prefix="saleha_heartbeat_test_"))
    yield temp_p
    shutil.rmtree(temp_p, ignore_errors=True)


def test_heartbeat_step_once(temp_heartbeat_dir: Path) -> None:
    ledger_file = temp_heartbeat_dir / "test_ledger.jsonl"
    hb = AutonomousMindHeartbeat(
        repo_root=temp_heartbeat_dir,
        ledger_path=ledger_file,
        tick_interval_s=0.1,
    )

    cycle = hb.step_once(domain=ConjectureDomain.ALGEBRAIC_COMMUTATIVITY)
    assert cycle.cycle_index == 1
    assert cycle.theorems_proved >= 1
    assert cycle.ast_syntax_valid is True
    assert len(cycle.discoveries) > 0
    assert cycle.duration_ms >= 0.0

    # Verify ledger file written
    assert ledger_file.exists()
    with open(ledger_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
    assert len(lines) == 1
    data = json.loads(lines[0])
    assert data["cycle_id"] == cycle.cycle_id


def test_heartbeat_domain_cycling(temp_heartbeat_dir: Path) -> None:
    ledger_file = temp_heartbeat_dir / "test_ledger_cycling.jsonl"
    hb = AutonomousMindHeartbeat(
        repo_root=temp_heartbeat_dir,
        ledger_path=ledger_file,
        tick_interval_s=0.1,
    )

    c1 = hb.step_once()
    c2 = hb.step_once()
    assert c1.target_domain != c2.target_domain
    assert c1.cycle_index == 1
    assert c2.cycle_index == 2


def test_heartbeat_daemon_start_and_stop(temp_heartbeat_dir: Path) -> None:
    ledger_file = temp_heartbeat_dir / "test_ledger_daemon.jsonl"
    hb = AutonomousMindHeartbeat(
        repo_root=temp_heartbeat_dir,
        ledger_path=ledger_file,
        tick_interval_s=0.05,
    )

    assert hb.get_status().is_running is False
    hb.start_heartbeat()
    assert hb.get_status().is_running is True

    # Allow daemon to tick at least once
    time.sleep(0.15)
    st = hb.get_status()
    assert st.total_cycles_executed >= 1

    hb.stop_heartbeat()
    assert hb.get_status().is_running is False


def test_cli_heartbeat_once_and_status() -> None:
    runner = CliRunner()

    # 1. Test --once --json
    res_once = runner.invoke(cli, ["heartbeat", "--once", "--json"])
    assert res_once.exit_code == 0
    data_once = json.loads(res_once.output)
    assert "cycle_id" in data_once
    assert "theorems_proved" in data_once

    # 2. Test --status --json
    res_status = runner.invoke(cli, ["heartbeat", "--status", "--json"])
    assert res_status.exit_code == 0
    data_status = json.loads(res_status.output)
    assert "total_cycles_executed" in data_status
    assert data_status["total_cycles_executed"] >= 1
