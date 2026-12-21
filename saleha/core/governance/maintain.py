"""One maintenance pass for Saleha's self-governance loop.

A pass does three things, in order:

1. Regenerate marked doc regions and version the managed docs so counts,
   rule tables and the CLI reference stop lying after structural changes.
2. Run every governance control against the working tree.
3. Lower ratchet baselines for metrics that improved, and optionally invoke
   the verified hardening improver on failing encodings/timeouts.

Nothing here pushes, force-resets, or raises a ratchet baseline. The
``improver`` writes only to its isolated ``auto/governance`` branch.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from saleha.core.governance import controls, doc_sync

REPO_ROOT = Path(__file__).resolve().parents[3]

_IMPROVE_METRICS = {
    "subprocess_text_without_encoding": "encoding",
    "subprocess_without_timeout": "timeout",
}


@dataclass
class MaintenanceReport:
    dry_run: bool = False
    doc_changes: List[str] = field(default_factory=list)
    written: List[str] = field(default_factory=list)
    results: List[Any] = field(default_factory=list)
    baseline_changes: Dict[str, Any] = field(default_factory=dict)
    improves: List[Any] = field(default_factory=list)

    def failures(self) -> List[Any]:
        return [r for r in self.results if r.status == controls.FAIL]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "doc_changes": self.doc_changes,
            "written": self.written,
            "results": [r.to_dict() for r in self.results],
            "baseline_changes": {
                key: list(value) for key, value in self.baseline_changes.items()
            },
            "improves": [
                asdict(item) if hasattr(item, "__dataclass_fields__") else item
                for item in self.improves
            ],
        }


def run_maintenance(
    root: Path = REPO_ROOT,
    apply: bool = True,
    improve: bool = False,
    cycles: int = 1,
    model: str = "qwen2.5-coder:3b",
    today: Optional[str] = None,
) -> MaintenanceReport:
    """Run sync -> controls -> baseline-lower -> optional verified improve.

    With ``apply=False`` the pass is read-only: no docs, manifest, baseline or
    improver branch is written.
    """
    report = MaintenanceReport(dry_run=not apply)
    root = Path(root)
    baseline_path = root / "saleha" / "core" / "governance" / "baseline.json"
    changes = doc_sync.plan_sync(root, today=today)
    report.doc_changes = [
        f"{change.path}: {', '.join(change.regions_changed) or 'content'}"
        for change in changes
        if change.content_changed
    ]
    if apply:
        report.written = doc_sync.apply_sync(changes, root, today=today)

    baseline = controls.load_baseline(baseline_path)
    report.results = controls.run_controls(root=root, baseline=baseline)
    if apply:
        report.baseline_changes = controls.update_baseline(
            report.results, path=baseline_path)

    if apply and improve:
        failing_metrics = {
            result.metric for result in report.failures() if result.metric
        }
        for metric, kind in _IMPROVE_METRICS.items():
            if metric not in failing_metrics:
                continue
            from saleha.core.governance import improver

            for _ in range(max(1, cycles)):
                report.improves.append(improver.run_cycle(metric=kind, model=model))
    return report
