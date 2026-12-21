"""Ground-truth tests executing the reproducible local benchmark suite."""

from __future__ import annotations

import json
import math
from pathlib import Path

from saleha.core.rsi.benchmark_suite import run_local_benchmark_suite


def test_local_benchmark_suite_produces_consistent_evidence(tmp_path: Path) -> None:
    out_file = tmp_path / "bench.json"
    rep = run_local_benchmark_suite(output_json=out_file)

    assert rep.solver_improved_but_improver_did_not is True
    assert rep.rvd_promoted is True
    assert rep.plateau_gap_after_rvd < rep.plateau_gap_before
    assert rep.pace_split_view_delta > 0.0
    assert rep.cgtid_accuracies["flat"] == 1.0
    assert rep.cgtid_accuracies["graph"] == 1.0
    assert rep.event_driven_energy_saving_pct > 50.0
    assert set(rep.scheduler_makespans.keys()) == {
        "priority_queue",
        "work_stealing",
        "adaptive_hybrid",
    }
    assert rep.cold_start_bug_blocked is True
    assert rep.experience_rot_caught is True
    assert rep.false_success_caught is True
    assert math.isfinite(rep.classical_reservoir_mse)
    assert math.isfinite(rep.rff_baseline_mse)

    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["rvd_promoted"] is True
    assert loaded["cold_start_bug_blocked"] is True
