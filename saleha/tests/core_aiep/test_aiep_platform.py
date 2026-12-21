"""Ground-truth tests for AIEP / IES v0.1 platform."""

from __future__ import annotations

from pathlib import Path
from typing import Set

import pytest

from saleha.core.aiep import (
    AIEPEvaluationEngine,
    AIEPKnowledgeStore,
    AIEPPlatform,
    CognitiveArchitectureFactory,
    CognitiveEngineRegistry,
    CognitiveRequest,
    CognitiveResult,
    DurableTaskRuntime,
    InternalSimulationLab,
    KnowledgeRecord,
    ResourceBudget,
    ResourceEstimate,
    TaskRecord,
    TaskState,
)


class _DummySolver:
    def __init__(self, eid: str, caps: Set[str], cost: float, value: int, gpu: bool = False) -> None:
        self._eid = eid
        self._caps = set(caps)
        self._cost = cost
        self._value = value
        self._gpu = gpu

    def engine_id(self) -> str:
        return self._eid

    def capabilities(self) -> Set[str]:
        return set(self._caps)

    def estimate_cost(self, request: CognitiveRequest) -> ResourceEstimate:
        return ResourceEstimate(
            estimated_ms=10,
            estimated_memory_mb=64,
            estimated_cost_units=self._cost,
            requires_gpu=self._gpu,
        )

    def solve(self, request: CognitiveRequest) -> CognitiveResult:
        return CognitiveResult(
            engine_id=self._eid,
            request_id=request.request_id,
            success=True,
            output=self._value,
            evidence={"source": self._eid},
            confidence=0.9,
            cost_units=self._cost,
        )


def test_engine_registry_routes_by_capability_cost_and_gpu() -> None:
    reg = CognitiveEngineRegistry()
    reg.register(_DummySolver("heavy_gpu", {"math"}, cost=1.0, value=42, gpu=True))
    reg.register(_DummySolver("cheap_cpu", {"math"}, cost=2.0, value=42, gpu=False))
    reg.register(_DummySolver("pricey_cpu", {"math"}, cost=8.0, value=42, gpu=False))

    req = CognitiveRequest("r1", "solve equation", {"math"}, budget=ResourceBudget(max_cost_units=5.0))
    chosen_cpu, _ = reg.select_best(req, gpu_available=False)
    assert chosen_cpu.engine_id() == "cheap_cpu"

    chosen_gpu, _ = reg.select_best(req, gpu_available=True)
    assert chosen_gpu.engine_id() == "heavy_gpu"


def test_durable_task_runtime_recovers_after_reopen(tmp_path: Path) -> None:
    db = tmp_path / "aiep.sqlite"
    rt = DurableTaskRuntime(db)
    rt.create_project("proj_1", "Scheduler")
    rt.create_task(TaskRecord("t1", "proj_1", "Build scheduler"))
    rt.create_task(TaskRecord("t2", "proj_1", "Benchmark scheduler", dependencies=["t1"]))
    rt.transition("t1", TaskState.PLANNED)
    rt.transition("t1", TaskState.READY)
    rt.transition("t1", TaskState.RUNNING, assigned_engine="cpu_coder")
    rt.save_checkpoint("t1", "mid_build", {"files_done": 3})

    # Dependency guard blocks t2 while t1 is not Completed.
    rt.transition("t2", TaskState.PLANNED)
    rt.transition("t2", TaskState.READY)
    with pytest.raises(RuntimeError, match="not Completed"):
        rt.transition("t2", TaskState.RUNNING)
    rt.close()

    # Reopen simulates process restart.
    rt2 = DurableTaskRuntime(db)
    recovered = rt2.recover_incomplete_tasks()
    assert recovered == ["t1"]
    assert rt2.get_task("t1").state == TaskState.RECOVERY
    ckpt = rt2.load_latest_checkpoint("t1")
    assert ckpt is not None
    assert ckpt[1] == "mid_build"
    assert ckpt[2] == {"files_done": 3}
    rt2.close()


def test_knowledge_store_flags_contradictions_without_silent_overwrite(tmp_path: Path) -> None:
    db = tmp_path / "kb.sqlite"
    ks = AIEPKnowledgeStore(db)
    c0 = ks.store(
        KnowledgeRecord(
            "k1", "evidence", "lsm_vs_btree", "LSM faster writes", True, "bench_1", "verified", 0.9, {"workload": "write_heavy"}
        )
    )
    assert c0 == []

    # Different scope -> scope_dependent, NOT direct conflict.
    c_scope = ks.store(
        KnowledgeRecord(
            "k2", "evidence", "lsm_vs_btree", "B-tree faster reads", False, "bench_2", "verified", 0.88, {"workload": "read_heavy"}
        )
    )
    assert len(c_scope) == 1
    assert c_scope[0].classification == "scope_dependent"

    # Same scope -> direct_conflict and marks both contested without deleting either!
    c_direct = ks.store(
        KnowledgeRecord(
            "k3", "evidence", "lsm_vs_btree", "LSM slower writes", False, "bench_3", "observed", 0.7, {"workload": "write_heavy"}
        )
    )
    assert len(c_direct) == 1
    assert c_direct[0].classification == "direct_conflict"

    all_recs = {r.record_id: r for r in ks.query(subject="lsm_vs_btree")}
    assert len(all_recs) == 3
    assert all_recs["k1"].status == "contested"
    assert all_recs["k3"].status == "contested"
    ks.close()


def test_architecture_factory_and_internal_simulation_lab() -> None:
    factory = CognitiveArchitectureFactory()
    cands = factory.generate_candidates(
        models=["qwen2.5-coder:3b", "qwen3.5:4b"],
        reasoning_modes=["direct", "cot"],
        solvers=["ast_check"],
        verifiers=["pytest"],
        knowledge_modes=["repo_graph"],
    )
    assert len(cands) == 4
    best, ranked = factory.select_best(
        cands,
        benchmark_fn=lambda spec: (0.9, 1.5) if spec.model == "qwen2.5-coder:3b" and spec.reasoning == "direct" else (0.92, 6.0),
    )
    assert best.spec.model == "qwen2.5-coder:3b"
    assert len(ranked) == 4

    lab = InternalSimulationLab()
    workload = [(1, 10.0), (2, 1.0), (3, 1.0), (1, 9.0), (2, 2.0), (3, 8.0), (1, 2.0), (2, 3.0)]
    results = lab.compare_schedulers(workload, num_workers=3)
    names = [r.scheduler for r in results]
    assert names == ["priority_queue", "work_stealing", "adaptive_hybrid"]
    assert all(r.tasks_completed == len(workload) and r.makespan_units > 0 for r in results)


def test_evaluation_engine_rejects_self_approval_and_tracks_ratio() -> None:
    ev = AIEPEvaluationEngine(evaluator_id="eval_ind")
    self_res = CognitiveResult("eval_ind", "r1", True, 42)
    v_self = ev.evaluate("t1", self_res, lambda x: True, lambda x: True, lambda x: True)
    assert v_self.accepted is False
    assert "cannot certify" in v_self.reason

    good_res = CognitiveResult("coder_1", "r2", True, 10)
    v_good = ev.evaluate("t2", good_res, lambda x: x == 10, lambda x: isinstance(x, int), lambda x: x > 0)
    assert v_good.accepted is True
    assert ev.improvement_metric.total_proposed == 2
    assert ev.improvement_metric.accepted == 1
    assert ev.improvement_metric.ratio == pytest.approx(0.5)


def test_aiep_platform_end_to_end_cycle(tmp_path: Path) -> None:
    db = tmp_path / "platform.sqlite"
    platform = AIEPPlatform(db)
    platform.registry.register(_DummySolver("sym_math", {"math"}, cost=0.5, value=25))
    platform.registry.register(_DummySolver("llm_code", {"code"}, cost=2.0, value=99))

    outcome = platform.run_task(
        project_id="proj_math",
        task_id="task_eq_1",
        objective="Solve math equation optimization",
        output_check=lambda out: out == 25,
        execution_check=lambda out: isinstance(out, int),
        generalization_check=lambda out: out > 0,
    )
    assert outcome.task.state == TaskState.COMPLETED
    assert outcome.engine_result.engine_id == "sym_math"
    assert outcome.verdict.accepted is True
    assert outcome.events_emitted == 4
    assert outcome.verified_improvement_ratio == 1.0
    assert len(platform.knowledge.query(tier="evidence")) == 1
    assert len(platform.runtime.load_events("task_eq_1")) == 4
    platform.close()
