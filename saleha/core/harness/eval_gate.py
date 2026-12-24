"""Unified evaluation gate across Saleha's benchmark harnesses.

One command (``saleha eval``) runs the selected suites, normalizes their
reports into one shape, writes a JSON report under ``~/.saleha/evals/``, and
compares pass rates against a saved baseline so a regression fails the gate.

Honesty rules:
- a suite that did not actually run (refused, dry run, exception) is recorded
  with ``ran=False`` and its reason, never as a 0% or 100% score;
- the gate passes only when every requested suite ran, reported no error, and
  did not regress against the baseline.
"""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Union

from saleha.core.platform.atomic_io import atomic_write_json, read_json

logger = logging.getLogger(__name__)


@dataclass
class SuiteResult:
    suite: str
    model: str
    ran: bool = False
    passed: int = 0
    total: int = 0
    pass_rate: float = 0.0
    seconds: float = 0.0
    error: str = ""
    detail: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GateReport:
    model: str
    results: List[SuiteResult] = field(default_factory=list)
    regressions: List[str] = field(default_factory=list)
    ok: bool = False
    dry_run: bool = False
    started_at: float = 0.0
    duration_sec: float = 0.0
    report_path: str = ""
    baseline_path: str = ""
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "ok": self.ok,
            "dry_run": self.dry_run,
            "started_at": self.started_at,
            "duration_sec": self.duration_sec,
            "report_path": self.report_path,
            "baseline_path": self.baseline_path,
            "regressions": list(self.regressions),
            "notes": list(self.notes),
            "results": [r.to_dict() for r in self.results],
        }


def _run_evaluator_suite(model: str, **kwargs: Any) -> SuiteResult:
    from saleha.core.harness.evaluator import evaluator
    start = time.monotonic()
    dry_run = bool(kwargs.get("dry_run", False))
    limit = kwargs.get("limit")
    score = evaluator.run_benchmark(model=model, limit=limit, dry_run=dry_run)
    return SuiteResult(
        suite="evaluator",
        model=model,
        ran=not dry_run,
        passed=int(getattr(score, "passed_tasks", 0)),
        total=int(getattr(score, "total_tasks", 0)),
        pass_rate=float(getattr(score, "pass_rate", 0.0)),
        seconds=time.monotonic() - start,
        error="dry run: no tasks were executed" if dry_run else "",
        detail={"avg_latency_sec": getattr(score, "avg_latency_sec", 0.0)},
    )


def _run_agent_bench_suite(model: str, **kwargs: Any) -> SuiteResult:
    from saleha.core.harness.agent_bench import run_bench
    start = time.monotonic()
    limit = kwargs.get("limit")
    bench_kwargs = {k: v for k, v in kwargs.items()
                    if k not in ("limit", "dry_run")}
    report = run_bench(model=model, **bench_kwargs)
    total = int(getattr(report, "total_tasks", 0))
    solved = int(getattr(report, "solved", 0))
    if limit:
        total = min(total, int(limit))
    return SuiteResult(
        suite="agent_bench",
        model=model,
        ran=True,
        passed=solved,
        total=total,
        pass_rate=float(getattr(report, "pass_rate_pct", 0.0)),
        seconds=time.monotonic() - start,
        detail={
            "false_claims": getattr(report, "false_claims", 0),
            "refused": list(getattr(report, "refused", []) or []),
        },
    )


def _run_real_tasks_suite(model: str, **kwargs: Any) -> SuiteResult:
    from saleha.core.harness.real_task_bench import run_benchmark
    start = time.monotonic()
    allowed = {k: v for k, v in kwargs.items()
               if k in ("limit", "tasks", "think", "max_repairs", "use_docker")}
    report = run_benchmark(model=model, **allowed)
    did_run = bool(getattr(report, "did_run", True))
    return SuiteResult(
        suite="real_tasks",
        model=model,
        ran=did_run,
        passed=int(getattr(report, "passed", 0)),
        total=int(getattr(report, "total", 0)),
        pass_rate=float(getattr(report, "pass_rate", 0.0)),
        seconds=time.monotonic() - start,
        error=str(getattr(report, "refused_reason", "") or "") if not did_run else "",
        detail={"total_sec": getattr(report, "total_sec", 0.0)},
    )


SUITE_RUNNERS: Dict[str, Callable[..., SuiteResult]] = {
    "evaluator": _run_evaluator_suite,
    "agent_bench": _run_agent_bench_suite,
    "real_tasks": _run_real_tasks_suite,
}

SUITE_DESCRIPTIONS: Dict[str, str] = {
    "evaluator": "HumanEval-style coding tasks via ModelBenchmarkEvaluator",
    "agent_bench": "Multi-step repository agent tasks with hidden pytest checks",
    "real_tasks": "Self-contained Python tasks evaluated in a subprocess sandbox",
}


def register_suite(name: str, runner: Callable[..., SuiteResult]) -> None:
    if not name or not callable(runner):
        raise ValueError("suite name and callable runner are required")
    SUITE_RUNNERS[name] = runner
    SUITE_DESCRIPTIONS.setdefault(name, "custom registered suite")


def run_suite(name: str, model: str, **kwargs: Any) -> SuiteResult:
    runner = SUITE_RUNNERS.get(name)
    if runner is None:
        raise ValueError(
            f"unknown eval suite '{name}'; available: {', '.join(sorted(SUITE_RUNNERS))}")
    start = time.monotonic()
    try:
        result = runner(model=model, **kwargs)
    except Exception as exc:
        logger.exception("eval suite %s crashed", name)
        return SuiteResult(
            suite=name,
            model=model,
            ran=False,
            seconds=time.monotonic() - start,
            error=f"{type(exc).__name__}: {exc}",
        )
    if not isinstance(result, SuiteResult):
        return SuiteResult(
            suite=name,
            model=model,
            ran=False,
            seconds=time.monotonic() - start,
            error=f"suite runner returned {type(result).__name__}, expected SuiteResult",
        )
    if result.suite != name:
        result.suite = name
    return result


def _load_baseline(baseline: Union[str, Path, Dict[str, Any], None],
                   notes: List[str]) -> Dict[str, Dict[str, Any]]:
    if baseline is None:
        return {}
    data: Any = baseline
    if isinstance(baseline, (str, Path)):
        path = Path(baseline)
        if not path.is_file():
            notes.append(f"baseline file not found: {path}")
            return {}
        data = read_json(path, log=logger)
        if data is None:
            notes.append(f"baseline file could not be read: {path}")
            return {}
    if not isinstance(data, dict):
        notes.append("baseline had an unsupported shape")
        return {}
    suites = data.get("suites")
    if not isinstance(suites, dict):
        notes.append("baseline has no 'suites' mapping")
        return {}
    return {str(k): v for k, v in suites.items() if isinstance(v, dict)}


def baseline_from_report(report: GateReport) -> Dict[str, Any]:
    return {
        "model": report.model,
        "created_at": time.time(),
        "suites": {
            r.suite: {
                "pass_rate": r.pass_rate,
                "passed": r.passed,
                "total": r.total,
                "ran": r.ran,
            }
            for r in report.results
        },
    }


def evaluate_gate(
    suites: Optional[Sequence[str]] = None,
    model: str = "auto",
    *,
    baseline: Union[str, Path, Dict[str, Any], None] = None,
    reports_dir: Optional[Union[str, Path]] = None,
    dry_run: bool = False,
    **suite_kwargs: Any,
) -> GateReport:
    names = list(suites) if suites else list(SUITE_RUNNERS)
    report = GateReport(model=model, dry_run=dry_run, started_at=time.time())
    baseline_map = _load_baseline(baseline, report.notes)
    if isinstance(baseline, (str, Path)):
        report.baseline_path = str(baseline)

    gate_start = time.monotonic()
    for name in names:
        result = run_suite(name, model, dry_run=dry_run, **suite_kwargs)
        report.results.append(result)
        base = baseline_map.get(name)
        if not base:
            continue
        if not base.get("ran", True):
            continue
        if not result.ran or result.error:
            report.regressions.append(
                f"{name}: baseline {base.get('pass_rate')}% vs current not run "
                f"({result.error or 'no result'})")
            continue
        base_rate = float(base.get("pass_rate", 0.0) or 0.0)
        if result.pass_rate + 1e-9 < base_rate:
            report.regressions.append(
                f"{name}: pass rate dropped {base_rate}% -> {result.pass_rate}%")

    report.duration_sec = time.monotonic() - gate_start
    all_ran = all(r.ran and not r.error for r in report.results)
    report.ok = bool(report.results) and all_ran and not report.regressions

    if reports_dir is None:
        from saleha.core.platform.path_utils import get_saleha_home
        reports_dir = get_saleha_home() / "evals"
    report_dir = Path(reports_dir)
    safe_model = "".join(c if c.isalnum() or c in "-_." else "-" for c in model) or "model"
    report_path = report_dir / f"eval-{time.strftime('%Y%m%d-%H%M%S')}-{safe_model}.json"
    if atomic_write_json(report_path, report.to_dict(), log=logger):
        report.report_path = str(report_path)
    else:
        report.notes.append(f"could not write report to {report_path}")
    return report


def write_baseline(report: GateReport, path: Union[str, Path]) -> bool:
    return atomic_write_json(Path(path), baseline_from_report(report), log=logger)
