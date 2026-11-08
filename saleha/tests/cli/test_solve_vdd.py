"""Tests for `saleha solve --vdd` CLI command."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.editing.diff_engine import DiffResult
from saleha.core.loop.vdd_orchestrator import VDDResult


def test_solve_vdd_cli_success(tmp_path: Path) -> None:
    target = tmp_path / "math_ops.py"
    target.write_text("def subtract(a, b): return a - b\n", encoding="utf-8")

    dummy_diff = DiffResult(
        file_path="math_ops.py",
        old_content="def subtract(a, b): return a + b\n",
        new_content="def subtract(a, b): return a - b\n",
        hunks=[],
        risk_score=1,
        risk_reason="Low risk",
        lines_added=1,
        lines_removed=1,
        unified_diff="--- a/math_ops.py\n+++ b/math_ops.py",
    )

    mock_res = VDDResult(
        success=True,
        phase_reached="COMMITTED",
        goal="Fix subtraction",
        target_file="math_ops.py",
        reproducer_script="assert True",
        red_verified=True,
        red_exit_code=1,
        green_verified=True,
        green_exit_code=0,
        blast_radius_safe=True,
        importers_checked=["client.py"],
        diff_result=dummy_diff,
        audit_hash="a1b2c3d4e5f67890",
        commit_hash="abc1234",
        summary="VDD resolution verified",
    )

    with patch("saleha.core.loop.vdd_orchestrator.VDDOrchestrator.run", return_value=mock_res):
        runner = CliRunner()
        res = runner.invoke(
            cli,
            [
                "solve",
                "Fix subtraction in math_ops.py",
                "--dir",
                str(tmp_path),
                "--vdd",
                "--json",
            ],
        )

    assert res.exit_code == 0, res.output
    out = json.loads(res.output.strip().splitlines()[-1])
    assert out["success"] is True
    assert out["red_verified"] is True
    assert out["green_verified"] is True
    assert out["blast_radius_safe"] is True
    assert out["audit_hash"] == "a1b2c3d4e5f67890"


def test_solve_vdd_cli_failure_exits_1(tmp_path: Path) -> None:
    mock_res = VDDResult(
        success=False,
        phase_reached="RED",
        goal="Broken goal",
        target_file="unknown.py",
        red_verified=False,
        error="Target file unreadable",
        summary="Failed at RED",
    )

    with patch("saleha.core.loop.vdd_orchestrator.VDDOrchestrator.run", return_value=mock_res):
        runner = CliRunner()
        res = runner.invoke(
            cli,
            [
                "solve",
                "Broken goal",
                "--dir",
                str(tmp_path),
                "--vdd",
                "--json",
            ],
        )

    assert res.exit_code == 1
    out = json.loads(res.output.strip().splitlines()[-1])
    assert out["success"] is False
    assert out["phase_reached"] == "RED"

