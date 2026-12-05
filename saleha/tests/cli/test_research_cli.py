"""Tests for deep-research and active-infer CLI commands and orchestrator methods."""
from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.orchestrator import SalehaOrchestrator


def test_cli_deep_research_help() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["deep-research", "--help"])
    assert res.exit_code == 0
    assert "Autonomous Deep Research" in res.output


def test_cli_deep_research_execution(tmp_path: Path) -> None:
    runner = CliRunner()
    out_file = tmp_path / "research_report.md"
    res = runner.invoke(cli, ["deep-research", "active inference", "--no-external", "-o", str(out_file)])
    assert res.exit_code == 0
    assert out_file.exists()
    content = out_file.read_text(encoding="utf-8")
    assert "Autonomous Deep Research Dossier" in content


def test_cli_active_infer_help() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["active-infer", "--help"])
    assert res.exit_code == 0
    assert "Active Inference Free Energy" in res.output


def test_cli_active_infer_clean_file(tmp_path: Path) -> None:
    sample_file = tmp_path / "clean_code.py"
    sample_file.write_text("x = 10\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(cli, ["active-infer", str(sample_file)])
    assert res.exit_code == 0
    assert "CONVERGED" in res.output


def test_orchestrator_deep_research_and_active_infer(tmp_path: Path) -> None:
    sample_file = tmp_path / "mod.py"
    sample_file.write_text("a = 1\n", encoding="utf-8")

    orchestrator = SalehaOrchestrator()
    # Test orchestrator.deep_research
    report = orchestrator.deep_research("quantum memory", include_external=False)
    assert report.topic == "quantum memory"
    assert len(report.hypotheses) > 0

    # Test orchestrator.active_infer
    infer_res = orchestrator.active_infer(sample_file)
    assert infer_res["converged"] is True
    assert infer_res["status"] == "CONVERGED"
