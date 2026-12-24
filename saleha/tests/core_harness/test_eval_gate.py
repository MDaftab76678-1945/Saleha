"""Unified eval gate: normalization, reports, baseline regression checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.harness import eval_gate
from saleha.core.harness.eval_gate import (
    GateReport,
    SuiteResult,
    baseline_from_report,
    evaluate_gate,
    run_suite,
    write_baseline,
)


def _register(monkeypatch: Any, name: str, fn: Any) -> None:
    monkeypatch.setitem(eval_gate.SUITE_RUNNERS, name, fn)
    monkeypatch.setitem(eval_gate.SUITE_DESCRIPTIONS, name, "test suite")


def _ok_runner(passed: int, total: int, rate: float) -> Any:
    def runner(model: str, **kwargs: Any) -> SuiteResult:
        return SuiteResult(suite="seed", model=model, ran=True,
                           passed=passed, total=total, pass_rate=rate,
                           seconds=0.01, detail={"kwargs": sorted(kwargs)})
    return runner


def test_evaluate_gate_ok_and_writes_report(monkeypatch: Any, tmp_path: Path) -> None:
    _register(monkeypatch, "alpha", _ok_runner(3, 4, 75.0))
    report = evaluate_gate(
        ["alpha"], "m1",
        baseline={"suites": {"alpha": {"pass_rate": 75.0, "ran": True}}},
        reports_dir=tmp_path,
    )
    assert report.ok is True
    assert report.regressions == []
    assert Path(report.report_path).is_file()
    saved = json.loads(Path(report.report_path).read_text(encoding="utf-8"))
    assert saved["model"] == "m1"
    assert saved["results"][0]["suite"] == "alpha"
    assert saved["results"][0]["passed"] == 3


def test_evaluate_gate_detects_regression(monkeypatch: Any, tmp_path: Path) -> None:
    _register(monkeypatch, "alpha", _ok_runner(3, 4, 75.0))
    report = evaluate_gate(
        ["alpha"], "m1",
        baseline={"suites": {"alpha": {"pass_rate": 80.0, "ran": True}}},
        reports_dir=tmp_path,
    )
    assert report.ok is False
    assert report.regressions and "alpha" in report.regressions[0]
    assert "80.0% -> 75.0%" in report.regressions[0]


def test_evaluate_gate_missing_baseline_path_is_noted(
        monkeypatch: Any, tmp_path: Path) -> None:
    _register(monkeypatch, "alpha", _ok_runner(1, 2, 50.0))
    report = evaluate_gate(["alpha"], "m1",
                           baseline=str(tmp_path / "missing.json"),
                           reports_dir=tmp_path)
    assert report.ok is True
    assert any("baseline file not found" in note for note in report.notes)
    assert report.baseline_path.endswith("missing.json")


def test_suite_exception_is_recorded_not_hidden(
        monkeypatch: Any, tmp_path: Path, caplog: Any) -> None:
    def boom(model: str, **kwargs: Any) -> SuiteResult:
        raise RuntimeError("harness exploded")

    _register(monkeypatch, "boom", boom)
    with caplog.at_level("ERROR", logger=eval_gate.__name__):
        result = run_suite("boom", "m1")
    assert result.ran is False
    assert "RuntimeError: harness exploded" in result.error
    assert "harness exploded" in caplog.text

    report = evaluate_gate(["boom"], "m1", reports_dir=tmp_path)
    assert report.ok is False
    assert report.results[0].ran is False
    assert "harness exploded" in report.results[0].error


def test_bad_runner_return_type_is_rejected(monkeypatch: Any, tmp_path: Path) -> None:
    _register(monkeypatch, "bad", lambda model, **kwargs: {"passed": 1})
    result = run_suite("bad", "m1")
    assert result.ran is False
    assert "expected SuiteResult" in result.error


def test_unknown_suite_raises() -> None:
    with pytest.raises(ValueError):
        run_suite("no-such-suite", "m1")


def test_write_baseline_and_reload(monkeypatch: Any, tmp_path: Path) -> None:
    _register(monkeypatch, "alpha", _ok_runner(3, 4, 75.0))
    baseline_path = tmp_path / "baseline.json"
    report = evaluate_gate(["alpha"], "m1", reports_dir=tmp_path)
    assert write_baseline(report, baseline_path) is True
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    assert data["suites"]["alpha"]["pass_rate"] == 75.0
    assert data["suites"]["alpha"]["ran"] is True
    assert baseline_from_report(report)["model"] == "m1"

    monkeypatch.setitem(eval_gate.SUITE_RUNNERS, "alpha", _ok_runner(2, 4, 50.0))
    regressed = evaluate_gate(["alpha"], "m1", baseline=baseline_path,
                              reports_dir=tmp_path)
    assert regressed.ok is False
    assert regressed.regressions


def test_dry_run_suite_is_not_a_pass(monkeypatch: Any, tmp_path: Path) -> None:
    def runner(model: str, **kwargs: Any) -> SuiteResult:
        return SuiteResult(suite="d", model=model, ran=False, total=4,
                           error="dry run: no tasks executed")

    _register(monkeypatch, "dry", runner)
    report = evaluate_gate(["dry"], "m1", dry_run=True, reports_dir=tmp_path)
    assert report.ok is False
    assert report.dry_run is True


def test_eval_cli_reports_gate(monkeypatch: Any) -> None:
    report = GateReport(model="m1", ok=True, results=[
        SuiteResult(suite="alpha", model="m1", ran=True, passed=2, total=2,
                    pass_rate=100.0)])
    called: List[Dict[str, Any]] = []

    def fake_gate(suites: Any, *, model: str, **kwargs: Any) -> GateReport:
        called.append({"suites": suites, "model": model, **kwargs})
        return report

    monkeypatch.setattr(eval_gate, "evaluate_gate", fake_gate)
    res = CliRunner().invoke(cli, ["eval", "--suite", "alpha", "--model", "m1", "--json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output.strip().splitlines()[-1])
    assert payload["ok"] is True
    assert called[0]["suites"] == ["alpha"]

    failed = GateReport(model="m1", ok=False, results=[
        SuiteResult(suite="alpha", model="m1", ran=False, error="boom")])
    monkeypatch.setattr(eval_gate, "evaluate_gate", lambda *a, **k: failed)
    res = CliRunner().invoke(cli, ["eval", "--suite", "alpha"])
    assert res.exit_code == 1
    assert "GATE: FAIL" in res.output

    listed = CliRunner().invoke(cli, ["eval", "--list"])
    assert listed.exit_code == 0
    assert "evaluator" in listed.output
