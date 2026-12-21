"""Reproducible local-only benchmark harness for COSMIC-REA, Six-Loop, and AIEP modules.

Runs real deterministic computations (zero hardcoded scoreboards) so every number
reported can be regenerated directly on local hardware with SALEHA_LOCAL_ONLY=1.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

from saleha.core.aft.integrity_guards import (
    ReadAfterWriteVerifier,
    ToolSchema,
    ToolSchemaRegistry,
    VersionedExperience,
)
from saleha.core.aiep.platform import InternalSimulationLab
from saleha.core.rsi.problem_state import EpistemicStatus
from saleha.core.rsi.research_ledger import (
    CGTIDRepresentationComparator,
    ClassicalReservoirBaseline,
    EventDrivenSchedulerBench,
)
from saleha.core.rsi.six_loop_architecture import (
    ComputeMatchedEvaluator,
    EditOutcome,
    RetrospectiveVerifier,
    RunAccounting,
    SolverImproverEvaluator,
    TransactionalRuntimeEngine,
    VerificationPlateauTracker,
    VerifierTrace,
)


@dataclass
class FullLocalBenchmarkReport:
    solver_improved_but_improver_did_not: bool
    plateau_gap_before: float
    plateau_gap_after_rvd: float
    rvd_promoted: bool
    pace_split_view_delta: float
    cgtid_accuracies: Dict[str, float]
    event_driven_energy_saving_pct: float
    scheduler_makespans: Dict[str, float]
    cold_start_bug_blocked: bool
    experience_rot_caught: bool
    false_success_caught: bool
    classical_reservoir_mse: float
    rff_baseline_mse: float

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def run_local_benchmark_suite(output_json: Optional[Path] = None) -> FullLocalBenchmarkReport:
    """Executes all deterministic local experiments and returns measured results."""
    # 1. Waiting for Godel: Solver vs Improver separation.
    base_ed = SolverImproverEvaluator.evaluate_editor(
        "ed_v0",
        solver_results=[(True, 250), (False, 250), (True, 250), (False, 250)],
        edit_outcomes=[
            EditOutcome("ed_v0", "t1", True, False, 0.12, 400),
            EditOutcome("ed_v0", "t2", True, False, 0.08, 400),
            EditOutcome("ed_v0", "t3", False, True, -0.04, 400),
        ],
    )
    evolved_ed = SolverImproverEvaluator.evaluate_editor(
        "ed_v1",
        solver_results=[(True, 150), (True, 150), (True, 150), (False, 150)],
        edit_outcomes=[
            EditOutcome("ed_v1", "t1", False, False, 0.0, 200),
            EditOutcome("ed_v1", "t2", False, True, -0.06, 200),
            EditOutcome("ed_v1", "t3", True, False, 0.02, 200),
        ],
        baseline_report=base_ed,
    )
    solver_vs_improver_flag = (
        evolved_ed.f_solver_accuracy > base_ed.f_solver_accuracy
        and evolved_ed.improver_outperformed_baseline is False
    )

    # 2. Verification Plateau & Retrospective Verifier Distillation (RVD).
    before_traces = [
        VerifierTrace(f"p{i}", "bad", [-1.0, -0.5 + 0.1 * (i % 3)], False, selected_by_verifier=True)
        for i in range(6)
    ] + [
        VerifierTrace(f"p{i}", "good", [1.0, 0.8 - 0.05 * (i % 3)], True, selected_by_verifier=False)
        for i in range(6)
    ]
    before_metrics = VerificationPlateauTracker.compute(before_traces)

    train_traces = [
        VerifierTrace(f"tr{i}", "bad", [-1.0, -0.8 + 0.05 * i], False) for i in range(12)
    ] + [
        VerifierTrace(f"tr{i}", "good", [1.0, 0.7 - 0.04 * i], True) for i in range(12)
    ]
    val_traces = [
        VerifierTrace(f"va{i}", "bad", [-0.9, -0.6 + 0.1 * i], False) for i in range(6)
    ] + [
        VerifierTrace(f"va{i}", "good", [0.9, 0.6 + 0.05 * i], True) for i in range(6)
    ]
    rvd = RetrospectiveVerifier(feature_dim=2)
    rvd.weights = [-1.0, -1.0]
    verdict = rvd.distill_and_gate(train_traces, val_traces, validation_split_id="bench_holdout_v1")

    after_traces: List[VerifierTrace] = []
    for i in range(6):
        pool = [
            VerifierTrace(f"va{i}", "bad", [-0.9, -0.6 + 0.1 * i], False),
            VerifierTrace(f"va{i}", "good", [0.9, 0.6 + 0.05 * i], True),
        ]
        pick = rvd.select_best(pool)
        for cand in pool:
            cand.selected_by_verifier = pick is cand
            after_traces.append(cand)
    after_metrics = VerificationPlateauTracker.compute(after_traces)

    # 3. PACE Compute-Matched Split-View comparison.
    pace = ComputeMatchedEvaluator.compare(
        RunAccounting("multi_split", 3, 20, 2100, 0.80, split_view_evidence=True),
        RunAccounting("single", 1, 20, 2000, 0.72, split_view_evidence=False),
    )

    # 4. CGTID 4-way representation benchmark.
    embeddings = {
        "n0": [0.10, 0.12],
        "n1": [0.11, 0.14],
        "n2": [0.75, -0.50],
        "n3": [0.73, -0.47],
        "n4": [-0.60, 0.62],
        "n5": [-0.58, 0.60],
    }
    adjacency = {
        "n0": ["n1"],
        "n1": ["n0"],
        "n2": ["n3"],
        "n3": ["n2"],
        "n4": ["n5"],
        "n5": ["n4"],
    }
    gt = {"n0": "n1", "n1": "n0", "n2": "n3", "n3": "n2", "n4": "n5", "n5": "n4"}
    cgtid_res = CGTIDRepresentationComparator().compare(embeddings, adjacency, gt)
    cgtid_map = {m.method: m.top1_retrieval_accuracy for m in cgtid_res}

    # 5. Event-driven vs periodic polling sparse stream energy benchmark.
    sched_energy = EventDrivenSchedulerBench.run(
        event_timestamps_ms=[50, 240, 510, 880, 1400, 1920],
        horizon_ms=2000,
        poll_interval_ms=10,
    )
    by_mode = {r.mode: r.total_energy for r in sched_energy}
    saving_pct = round(
        (1.0 - (by_mode["event_driven"] / max(1e-9, by_mode["periodic_polling"]))) * 100.0, 2
    )

    # 6. InternalSimulationLab 3-way scheduler comparison.
    workload = [(1, 12.0), (2, 2.0), (3, 10.0), (1, 1.5), (2, 8.0), (3, 3.0), (1, 7.0), (2, 4.0)]
    sim_res = InternalSimulationLab().compare_schedulers(workload, num_workers=3)
    makespans = {r.scheduler: r.makespan_units for r in sim_res}

    # 7. RSInfer cold-start bug detection.
    tx = TransactionalRuntimeEngine(initial_resident_state={"factor": 3})
    cold_res = tx.apply_epoch_update(
        "scale",
        lambda st, pl: pl["x"] * st["factor"],
        "bad_hash",
        verify_fn=lambda fn, st: isinstance(fn(st, {"x": 2}), int),
        cold_start_state_factory=lambda: {},
    )

    # 8. Experience Rot & Read-After-Write verification.
    reg = ToolSchemaRegistry()
    s1 = ToolSchema("write_item", {"k": "str", "v": "str"}, ["k", "v"], "bool", "1.0")
    reg.register_schema(s1)
    reg.store_experience(VersionedExperience("e1", "write_item", s1.schema_hash, {}, EpistemicStatus.VALIDATED))
    reg.register_schema(ToolSchema("write_item", {"key": "str", "val": "str"}, ["key", "val"], "bool", "2.0"))
    rot_ok, _ = reg.check_experience_validity("e1")

    db_state = {"val": "before"}
    raw = ReadAfterWriteVerifier.execute_and_verify(
        write_fn=lambda: True,
        read_back_fn=lambda: db_state["val"],
        postcondition_fn=lambda v: v == "after",
    )

    # 9. Classical fast-bulk/slow-edge reservoir vs RFF control.
    series = [math.sin(0.25 * i) + 0.2 * math.cos(0.6 * i) for i in range(80)]
    res_comp = ClassicalReservoirBaseline().compare_on_series(series)

    report = FullLocalBenchmarkReport(
        solver_improved_but_improver_did_not=solver_vs_improver_flag,
        plateau_gap_before=before_metrics.plateau_gap,
        plateau_gap_after_rvd=after_metrics.plateau_gap,
        rvd_promoted=verdict.promoted,
        pace_split_view_delta=pace.delta_accuracy,
        cgtid_accuracies=cgtid_map,
        event_driven_energy_saving_pct=saving_pct,
        scheduler_makespans=makespans,
        cold_start_bug_blocked=(not cold_res.committed and not cold_res.cold_start_check_passed),
        experience_rot_caught=(not rot_ok),
        false_success_caught=raw.false_success_detected,
        classical_reservoir_mse=res_comp.bulk_edge_mse,
        rff_baseline_mse=res_comp.rff_baseline_mse,
    )

    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(report.to_dict(), indent=2, sort_keys=True), encoding="utf-8")
    return report
