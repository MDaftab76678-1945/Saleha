"""Meta-Intelligence Control Plane, Cognitive Architecture Factory, Simulation Lab, and Evaluation Engine.

Unifies the 6 AIEP / 12 IES planes into a runnable local-first vertical system:
- MetaControlPlane: formalizes ProblemSpecification, decomposes, routes, and enforces budgets.
- CognitiveArchitectureFactory: searches A = (M, R, S, V, K) candidate pipelines.
- InternalSimulationLab: benchmarks candidate schedulers (priority_queue, work_stealing,
  adaptive_hybrid) on identical synthetic workloads before adoption.
- AIEPEvaluationEngine: independent 3-part evaluation (output, execution, generalization)
  blocking self-approval and tracking VerifiedImprovement ratio.
- AIEPPlatform: executes the full Build -> Execute -> Observe -> Verify -> Learn -> Evolve loop.
"""

from __future__ import annotations

import heapq
import itertools
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from saleha.core.aiep.contracts import (
    CognitiveEngineRegistry,
    CognitiveRequest,
    CognitiveResult,
    DurableEventBus,
    ProblemSpecification,
    ResourceBudget,
    TaskRecord,
    TaskState,
    VerifiedImprovementMetric,
    make_stable_id,
)
from saleha.core.aiep.storage import (
    AIEPKnowledgeStore,
    DurableTaskRuntime,
    KnowledgeRecord,
)

# ============================================================================
# 1. Meta-Intelligence Control Plane
# ============================================================================


class MetaControlPlane:
    """Interprets tasks, decomposes subtasks, routes engines, and guards budgets."""

    def interpret(
        self,
        objective: str,
        constraints: Optional[Dict[str, Any]] = None,
        success_criteria: Optional[List[str]] = None,
        required_evidence: Optional[List[str]] = None,
        budget: Optional[ResourceBudget] = None,
    ) -> ProblemSpecification:
        lower = objective.lower()
        classes: List[str] = []
        if any(k in lower for k in ("math", "prove", "equation", "optim")):
            classes.append("mathematical")
        if any(k in lower for k in ("code", "rust", "python", "scheduler", "database", "build")):
            classes.append("systems_engineering")
        if any(k in lower for k in ("search", "plan", "route")):
            classes.append("planning")
        if not classes:
            classes.append("general_reasoning")

        return ProblemSpecification(
            objective=objective.strip(),
            problem_classes=classes,
            constraints=dict(constraints or {}),
            success_criteria=list(success_criteria or ["correctness", "reproducibility"]),
            required_evidence=list(required_evidence or ["independent_tests"]),
            budget=budget or ResourceBudget(),
        )

    def decompose(self, spec: ProblemSpecification) -> List[str]:
        steps = [f"Specify invariants for: {spec.objective}"]
        if "mathematical" in spec.problem_classes:
            steps.append("Formulate equations and verify constraints")
        if "systems_engineering" in spec.problem_classes:
            steps.append("Implement candidate solution")
        if "planning" in spec.problem_classes:
            steps.append("Search candidate plans")
        steps.append("Run independent verification and generalization checks")
        return steps

    def select_capabilities(self, spec: ProblemSpecification) -> Set[str]:
        caps: Set[str] = set()
        for cls_name in spec.problem_classes:
            if cls_name == "mathematical":
                caps.add("math")
            elif cls_name == "systems_engineering":
                caps.add("code")
            elif cls_name == "planning":
                caps.add("search")
            else:
                caps.add("reasoning")
        return caps


# ============================================================================
# 2. Cognitive Architecture Factory: A = (M, R, S, V, K)
# ============================================================================


@dataclass(frozen=True)
class CognitivePipelineSpec:
    """Candidate architecture tuple A = (M, R, S, V, K)."""

    pipeline_id: str
    model: str
    reasoning: str
    search_or_solver: str
    verifier: str
    knowledge_config: str


@dataclass
class PipelineBenchmarkResult:
    spec: CognitivePipelineSpec
    score: float
    cost_units: float
    utility_per_cost: float


class CognitiveArchitectureFactory:
    """Generates and ranks candidate cognitive pipelines for a problem class."""

    def generate_candidates(
        self,
        models: List[str],
        reasoning_modes: List[str],
        solvers: List[str],
        verifiers: List[str],
        knowledge_modes: List[str],
        limit: int = 12,
    ) -> List[CognitivePipelineSpec]:
        candidates: List[CognitivePipelineSpec] = []
        for m, r, s, v, k in itertools.product(models, reasoning_modes, solvers, verifiers, knowledge_modes):
            pid = make_stable_id("arch", f"{m}|{r}|{s}|{v}|{k}")
            candidates.append(CognitivePipelineSpec(pid, m, r, s, v, k))
            if len(candidates) >= limit:
                break
        return candidates

    def select_best(
        self,
        candidates: List[CognitivePipelineSpec],
        benchmark_fn: Callable[[CognitivePipelineSpec], Tuple[float, float]],
    ) -> Tuple[PipelineBenchmarkResult, List[PipelineBenchmarkResult]]:
        """benchmark_fn(spec) returns (quality_score, cost_units)."""
        if not candidates:
            raise ValueError("No pipeline candidates provided")
        results: List[PipelineBenchmarkResult] = []
        for spec in candidates:
            score, cost = benchmark_fn(spec)
            safe_cost = max(0.01, cost)
            results.append(
                PipelineBenchmarkResult(
                    spec=spec,
                    score=round(score, 4),
                    cost_units=round(cost, 4),
                    utility_per_cost=round(score / safe_cost, 4),
                )
            )
        results.sort(key=lambda r: (r.utility_per_cost, r.score), reverse=True)
        return results[0], results


# ============================================================================
# 3. Internal Simulation Laboratory (Scheduler Benchmarks)
# ============================================================================


@dataclass
class SchedulerSimResult:
    scheduler: str  # "priority_queue", "work_stealing", "adaptive_hybrid"
    tasks_completed: int
    makespan_units: float
    throughput: float
    worker_load_imbalance: float


class InternalSimulationLab:
    """Simulates candidate task schedulers on identical workloads in isolation."""

    @staticmethod
    def simulate_scheduler(
        scheduler: str,
        task_durations: List[Tuple[int, float]],  # (priority, duration)
        num_workers: int = 4,
    ) -> SchedulerSimResult:
        if num_workers <= 0:
            raise ValueError("num_workers must be positive")
        if not task_durations:
            return SchedulerSimResult(scheduler, 0, 0.0, 0.0, 0.0)

        worker_loads = [0.0] * num_workers

        if scheduler == "priority_queue":
            # Single global priority queue dispatching strictly to earliest free worker.
            heap: List[Tuple[int, int, float]] = [
                (-prio, idx, dur) for idx, (prio, dur) in enumerate(task_durations)
            ]
            heapq.heapify(heap)
            while heap:
                _, _, dur = heapq.heappop(heap)
                min_w = min(range(num_workers), key=lambda i: worker_loads[i])
                worker_loads[min_w] += dur
        elif scheduler == "work_stealing":
            InternalSimulationLab._run_work_stealing(task_durations, worker_loads, num_workers)
        elif scheduler == "adaptive_hybrid":
            # Longest-processing-time-first weighted by priority onto least-loaded worker.
            ordered = sorted(task_durations, key=lambda pair: (pair[0], pair[1]), reverse=True)
            for _, dur in ordered:
                min_w = min(range(num_workers), key=lambda i: worker_loads[i])
                worker_loads[min_w] += dur
        else:
            raise ValueError(f"Unknown scheduler '{scheduler}'")

        makespan = max(worker_loads)
        mean_load = sum(worker_loads) / num_workers
        imbalance = (makespan - mean_load) / max(1e-9, mean_load)
        throughput = len(task_durations) / max(1e-9, makespan)
        return SchedulerSimResult(
            scheduler=scheduler,
            tasks_completed=len(task_durations),
            makespan_units=round(makespan, 4),
            throughput=round(throughput, 4),
            worker_load_imbalance=round(imbalance, 4),
        )

    @staticmethod
    def _run_work_stealing(
        task_durations: List[Tuple[int, float]],
        worker_loads: List[float],
        num_workers: int,
    ) -> None:
        queues: List[deque[float]] = [deque() for _ in range(num_workers)]
        for idx, (_, dur) in enumerate(task_durations):
            queues[idx % num_workers].append(dur)
        while any(queues):
            w = min(range(num_workers), key=lambda i: worker_loads[i])
            if queues[w]:
                worker_loads[w] += queues[w].popleft()
                continue
            donor = max(range(num_workers), key=lambda i: len(queues[i]))
            if queues[donor]:
                # Small stealing overhead reflects real queue coordination cost.
                worker_loads[w] += queues[donor].pop() + 0.05

    def compare_schedulers(
        self,
        task_durations: List[Tuple[int, float]],
        num_workers: int = 4,
    ) -> List[SchedulerSimResult]:
        return [
            self.simulate_scheduler(name, task_durations, num_workers)
            for name in ("priority_queue", "work_stealing", "adaptive_hybrid")
        ]


# ============================================================================
# 4. Independent Evaluation Engine
# ============================================================================


@dataclass
class EvaluationVerdict:
    task_id: str
    producer_engine_id: str
    evaluator_id: str
    output_ok: bool
    execution_ok: bool
    generalization_ok: bool
    accepted: bool
    reason: str


class AIEPEvaluationEngine:
    """Enforces independent output, execution, and generalization checks."""

    def __init__(self, evaluator_id: str = "independent_evaluator_v1") -> None:
        self.evaluator_id = evaluator_id
        self.improvement_metric = VerifiedImprovementMetric()

    def evaluate(
        self,
        task_id: str,
        result: CognitiveResult,
        output_check: Callable[[Any], bool],
        execution_check: Callable[[Any], bool],
        generalization_check: Callable[[Any], bool],
        proposer_attempted_self_approval: bool = False,
    ) -> EvaluationVerdict:
        if proposer_attempted_self_approval or result.engine_id == self.evaluator_id:
            self.improvement_metric.record(False)
            return EvaluationVerdict(
                task_id=task_id,
                producer_engine_id=result.engine_id,
                evaluator_id=self.evaluator_id,
                output_ok=False,
                execution_ok=False,
                generalization_ok=False,
                accepted=False,
                reason="Rejected: producer cannot certify its own output",
            )

        out_ok = bool(result.success and output_check(result.output))
        exec_ok = bool(result.success and execution_check(result.output))
        gen_ok = bool(result.success and generalization_check(result.output))
        accepted = out_ok and exec_ok and gen_ok
        self.improvement_metric.record(accepted)

        return EvaluationVerdict(
            task_id=task_id,
            producer_engine_id=result.engine_id,
            evaluator_id=self.evaluator_id,
            output_ok=out_ok,
            execution_ok=exec_ok,
            generalization_ok=gen_ok,
            accepted=accepted,
            reason="Accepted across output, execution, and generalization checks"
            if accepted
            else "Rejected: one or more independent verification checks failed",
        )


# ============================================================================
# 5. Unified AIEP Platform
# ============================================================================


@dataclass
class AIEPCycleOutcome:
    task: TaskRecord
    specification: ProblemSpecification
    engine_result: CognitiveResult
    verdict: EvaluationVerdict
    artifact_id: str
    verified_improvement_ratio: float
    events_emitted: int = field(default=0)


class AIEPPlatform:
    """Connects all 6 AIEP planes with durable SQLite storage and event bus."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.runtime = DurableTaskRuntime(self.db_path)
        self.knowledge = AIEPKnowledgeStore(self.db_path)
        self.events = DurableEventBus(persist_fn=self.runtime.persist_event)
        self.registry = CognitiveEngineRegistry()
        self.meta = MetaControlPlane()
        self.factory = CognitiveArchitectureFactory()
        self.sim_lab = InternalSimulationLab()
        self.evaluator = AIEPEvaluationEngine()

    def close(self) -> None:
        self.runtime.close()
        self.knowledge.close()

    def run_task(
        self,
        project_id: str,
        task_id: str,
        objective: str,
        output_check: Callable[[Any], bool],
        execution_check: Callable[[Any], bool],
        generalization_check: Callable[[Any], bool],
        payload: Optional[Dict[str, Any]] = None,
        budget: Optional[ResourceBudget] = None,
        gpu_available: bool = False,
    ) -> AIEPCycleOutcome:
        """Executes Build -> Execute -> Observe -> Verify -> Learn with durability."""
        self.runtime.create_project(project_id, project_id)
        spec = self.meta.interpret(objective, budget=budget)
        req_caps = self.meta.select_capabilities(spec)

        task = self.runtime.create_task(
            TaskRecord(task_id=task_id, project_id=project_id, objective=objective, budget=spec.budget)
        )
        self.events.publish("task.created", "meta_control", project_id, {"objective": objective}, task_id)

        task = self.runtime.transition(task_id, TaskState.PLANNED)
        self.runtime.save_checkpoint(task_id, "planned", {"steps": self.meta.decompose(spec)})
        task = self.runtime.transition(task_id, TaskState.READY)

        req = CognitiveRequest(
            request_id=f"req_{task_id}",
            objective=objective,
            required_capabilities=req_caps,
            payload=dict(payload or {}),
            budget=spec.budget,
        )
        engine, est = self.registry.select_best(req, gpu_available=gpu_available)
        self.events.publish(
            "cognition.engine_selected",
            "meta_control",
            project_id,
            {"engine_id": engine.engine_id(), "estimated_cost": est.estimated_cost_units},
            task_id,
        )

        task = self.runtime.transition(task_id, TaskState.RUNNING, assigned_engine=engine.engine_id())
        t0 = time.perf_counter()
        result = engine.solve(req)
        result.latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        art_id = self.runtime.save_artifact(task_id, "engine_output", repr(result.output))
        self.runtime.save_checkpoint(task_id, "executed", {"artifact_id": art_id, "success": result.success})
        self.events.publish(
            "execution.completed",
            engine.engine_id(),
            project_id,
            {"artifact_id": art_id, "success": result.success},
            task_id,
        )

        task = self.runtime.transition(task_id, TaskState.VERIFYING, result_artifact_id=art_id)
        verdict = self.evaluator.evaluate(task_id, result, output_check, execution_check, generalization_check)
        self.events.publish(
            "evaluation.verdict",
            self.evaluator.evaluator_id,
            project_id,
            {"accepted": verdict.accepted, "reason": verdict.reason},
            task_id,
        )

        final_state = TaskState.COMPLETED if verdict.accepted else TaskState.FAILED
        task = self.runtime.transition(task_id, final_state, error_message="" if verdict.accepted else verdict.reason)

        self.knowledge.store(
            KnowledgeRecord(
                record_id=make_stable_id("evk", f"{task_id}:{verdict.accepted}"),
                tier="evidence",
                subject=objective[:64],
                claim=verdict.reason,
                polarity=verdict.accepted,
                source=self.evaluator.evaluator_id,
                status="verified" if verdict.accepted else "observed",
                confidence=1.0 if verdict.accepted else 0.0,
                scope={"project_id": project_id, "engine_id": engine.engine_id()},
            )
        )
        emitted = len(self.runtime.load_events(task_id))
        return AIEPCycleOutcome(
            task=task,
            specification=spec,
            engine_result=result,
            verdict=verdict,
            artifact_id=art_id,
            verified_improvement_ratio=self.evaluator.improvement_metric.ratio,
            events_emitted=emitted,
        )
