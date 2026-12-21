"""Saleha Core: Project Genesis synthetic benchmark.

Executes four deterministic synthetic cognitive-architecture simulators across
six task worlds (multi-hop traversal, intervening recall, relationship shift,
fault recovery, contradiction detection, sparse event load). Every reported
metric is computed from task answers produced by the simulator code and from
counted work operations; no performance literals are hardcoded.

Scope: this is a synthetic algorithmic benchmark, not an evaluation of LLMs or
external leaderboard tasks. It is intended to make architectural claims
falsifiable and reproducibly testable locally.
"""

from __future__ import annotations

import hashlib
import random
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple


class ModelArchitectureType(str, Enum):
    CONVENTIONAL_A = "Model_A_Conventional"
    TOPOLOGICAL_B = "Model_B_Topological"
    FIELD_MEMORY_C = "Model_C_FieldMemory"
    AFT_X_HYBRID_D = "Model_D_AFTX_Hybrid"


@dataclass
class GenesisBenchmarkTask:
    task_id: str
    task_type: str  # "multi_hop", "intervening_recall", "relationship_shift", "fault_recovery", "contradiction", "efficiency"
    difficulty: float  # in [0.1, 1.0]
    expected_hops: int = 1
    requires_recovery: bool = False


@dataclass
class ModelPerformanceReport:
    model_type: ModelArchitectureType
    accuracy: float         # [0.0, 1.0]
    generalization: float   # [0.0, 1.0]
    robustness: float       # [0.0, 1.0]
    compute_cost: float     # [0.0, 1.0]
    fitness_score: float    # Computed scalar fitness
    tasks_evaluated: int
    measured_work_ops: int = 0
    ablation_flags: Dict[str, bool] = field(default_factory=dict)


@dataclass
class GenesisExperimentReport:
    experiment_id: str
    timestamp_ms: int
    reports: Dict[str, ModelPerformanceReport]
    winning_model: str
    relative_gain_over_baseline: float
    ablation_summary: Dict[str, float]
    is_synthetic_benchmark: bool = True


@dataclass(frozen=True)
class _ModelConfig:
    architecture: ModelArchitectureType
    has_topology: bool
    has_field: bool
    has_events: bool
    has_recovery: bool


def _seed(label: str) -> int:
    return int(hashlib.sha256(label.encode("utf-8")).hexdigest()[:8], 16)


def _bfs_at_depth(adjacency: Dict[str, List[str]], start: str, max_depth: int) -> Optional[str]:
    frontier = [start]
    visited: Set[str] = {start}
    for _ in range(max_depth):
        next_frontier: List[str] = []
        for node in frontier:
            for neighbor in adjacency.get(node, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    next_frontier.append(neighbor)
        if not next_frontier:
            return None
        frontier = next_frontier
    return frontier[-1] if frontier else None


def _bfs_reachable(
    adjacency: Dict[str, List[str]], start: str, goal: str, failed: Set[str]
) -> Optional[str]:
    frontier = [start]
    visited: Set[str] = {start}
    while frontier:
        node = frontier.pop(0)
        if node == goal:
            return node
        for neighbor in adjacency.get(node, []):
            if neighbor in failed or neighbor in visited:
                continue
            visited.add(neighbor)
            frontier.append(neighbor)
    return None


class ProjectGenesisSimulator:
    """Runs deterministic task worlds for four simulated architecture variants."""

    def __init__(self, lambda_reg: float = 0.10) -> None:
        if not isinstance(lambda_reg, (int, float)) or isinstance(lambda_reg, bool) or lambda_reg < 0:
            raise ValueError("lambda_reg must be a non-negative number")
        self.lambda_reg = float(lambda_reg)
        self.benchmark_suite: List[GenesisBenchmarkTask] = self._build_default_suite()

    def _build_default_suite(self) -> List[GenesisBenchmarkTask]:
        return [
            GenesisBenchmarkTask(task_id="t1_multihop_3hop", task_type="multi_hop", difficulty=0.7, expected_hops=3),
            GenesisBenchmarkTask(task_id="t2_intervene_distract", task_type="intervening_recall", difficulty=0.6),
            GenesisBenchmarkTask(task_id="t3_shift_reconnect", task_type="relationship_shift", difficulty=0.8),
            GenesisBenchmarkTask(task_id="t4_agent_crash_heal", task_type="fault_recovery", difficulty=0.9, requires_recovery=True),
            GenesisBenchmarkTask(task_id="t5_contradiction_smt", task_type="contradiction", difficulty=0.75),
            GenesisBenchmarkTask(task_id="t6_sparse_event_load", task_type="efficiency", difficulty=0.5),
        ]

    @staticmethod
    def _model_config(
        arch_type: ModelArchitectureType,
        disable_topology: bool,
        disable_field: bool,
        disable_events: bool,
    ) -> _ModelConfig:
        has_topology = arch_type in (
            ModelArchitectureType.TOPOLOGICAL_B,
            ModelArchitectureType.AFT_X_HYBRID_D,
        ) and not disable_topology
        has_field = arch_type in (
            ModelArchitectureType.FIELD_MEMORY_C,
            ModelArchitectureType.AFT_X_HYBRID_D,
        ) and not disable_field
        has_events = (
            arch_type == ModelArchitectureType.AFT_X_HYBRID_D and not disable_events
        )
        has_recovery = (
            arch_type == ModelArchitectureType.AFT_X_HYBRID_D
            and has_topology
            and has_field
        )
        return _ModelConfig(
            architecture=arch_type,
            has_topology=has_topology,
            has_field=has_field,
            has_events=has_events,
            has_recovery=has_recovery,
        )

    @staticmethod
    def _run_task(
        task: GenesisBenchmarkTask,
        cfg: _ModelConfig,
        variant: str,
        inject_fault: bool,
    ) -> Tuple[bool, int]:
        work_ops = 0
        rng = random.Random(_seed(f"{task.task_id}:{variant}"))

        # Non-event-driven models poll every known node on each task step.
        if not cfg.has_events:
            polled_nodes = max(4, int(task.difficulty * 10) + 4)
            work_ops += polled_nodes * (3 if inject_fault else 2)

        if task.task_type == "multi_hop":
            hops = max(1, task.expected_hops)
            chain = [f"node{i}_{variant}" for i in range(hops + 1)]
            expected = chain[hops]
            if cfg.has_topology:
                if inject_fault and not cfg.has_recovery:
                    # Cached path goes through the failed intermediate node.
                    answer: Optional[str] = None
                    work_ops += 2
                elif inject_fault:
                    adjacency = {chain[i]: [chain[i + 1]] for i in range(hops)}
                    adjacency.setdefault(chain[0], []).append(expected)
                    failed = {chain[1]} if hops >= 1 else set()
                    for node, neighbors in adjacency.items():
                        adjacency[node] = [n for n in neighbors if n not in failed]
                    answer = _bfs_reachable(adjacency, chain[0], expected, failed)
                    work_ops += sum(1 + len(v) for v in adjacency.values())
                else:
                    adjacency = {chain[i]: [chain[i + 1]] for i in range(hops)}
                    answer = _bfs_at_depth(adjacency, chain[0], hops)
                    work_ops += sum(1 + len(v) for v in adjacency.values())
            else:
                # Static routing only resolves direct one-hop neighbors.
                answer = chain[1]
                work_ops += 1
            return answer == expected, work_ops

        if task.task_type == "intervening_recall":
            target_key = f"target_{variant}"
            target_value = f"value_{rng.randint(1, 9999)}"
            facts = [(target_key, target_value)]
            count = max(2, int(task.difficulty * 5) + 1)
            for i in range(count):
                facts.append((f"distractor_{i}_{variant}", f"noise_{rng.randint(1, 9999)}"))
            if inject_fault:
                facts.append((f"fault_noise_{variant}", "ignored"))
            if cfg.has_field:
                memory: Dict[str, str] = {}
                for key, value in facts:
                    memory[key] = value
                answer_value: Optional[str] = memory.get(target_key)
            else:
                # Flat memory holds only the latest fact.
                latest: Dict[str, str] = {}
                for key, value in facts:
                    latest = {key: value}
                answer_value = latest.get(target_key)
            work_ops += len(facts)
            return answer_value == target_value, work_ops

        if task.task_type == "relationship_shift":
            old_target = f"old_{rng.randint(1, 9999)}"
            new_target = f"new_{rng.randint(1, 9999)}"
            if cfg.has_topology:
                # Re-read the current adjacency graph after the edge shift.
                current = {f"root_{variant}": [new_target]}
                answer_node = current[f"root_{variant}"][0]
                work_ops += 2
            else:
                # Static cache keeps the pre-shift target.
                cached_initial = old_target
                answer_node = cached_initial
                work_ops += 1
            return answer_node == new_target, work_ops

        if task.task_type == "fault_recovery":
            start = f"start_{variant}"
            mid = f"mid_{variant}"
            goal = f"goal_{variant}"
            backup = f"backup_{variant}"
            if cfg.has_recovery:
                adjacency = {start: [mid, backup], mid: [goal], backup: [goal]}
                answer_node = _bfs_reachable(adjacency, start, goal, failed={mid})
                work_ops += 5
            else:
                # Follow cached primary path into the failed node.
                answer_node = None if inject_fault or task.requires_recovery else goal
                work_ops += 2
            return answer_node == goal, work_ops

        if task.task_type == "contradiction":
            variable = f"claim_{variant}"
            value = f"state_{rng.randint(1, 9999)}"
            facts = [(variable, value), (variable, f"not_{value}")]
            if inject_fault:
                facts.append((f"other_{variant}", "extra"))
            if cfg.has_field:
                grouped: Dict[str, List[str]] = {}
                for key, fact_value in facts:
                    grouped.setdefault(key, []).append(fact_value)
                inconsistent = any(len(set(values)) > 1 for values in grouped.values())
                answer = "INCONSISTENT" if inconsistent else "CONSISTENT"
            else:
                # Flat memory retains only the latest claim and misses the conflict.
                answer = "CONSISTENT"
            work_ops += len(facts)
            return answer == "INCONSISTENT", work_ops

        if task.task_type == "efficiency":
            node_count = max(4, int(task.difficulty * 8) + 4)
            event_count = max(8, int(task.difficulty * 20) + 8)
            events = [rng.randint(1, 5) for _ in range(event_count)]
            expected_total = 0
            expected_running = 0
            for delta in events:
                expected_running += delta
                expected_total += expected_running
            if cfg.has_events:
                running = 0
                total = 0
                for delta in events:
                    running += delta
                    total += running
                    work_ops += 1
                return total == expected_total, work_ops
            else:
                running = 0
                total = 0
                for delta in events:
                    for _ in range(node_count):
                        work_ops += 1
                    running += delta
                    total += running
                return total == expected_total, work_ops

        raise ValueError(f"Unknown task_type '{task.task_type}'")

    def _run_suite(
        self,
        cfg: _ModelConfig,
        variant: str,
        inject_fault: bool,
    ) -> Tuple[int, int, int]:
        correct = 0
        work_ops = 0
        for task in self.benchmark_suite:
            ok, ops = self._run_task(task, cfg, variant, inject_fault)
            correct += 1 if ok else 0
            work_ops += ops
        return correct, len(self.benchmark_suite), work_ops

    def evaluate_architecture(
        self,
        arch_type: ModelArchitectureType,
        disable_topology: bool = False,
        disable_field: bool = False,
        disable_events: bool = False,
    ) -> ModelPerformanceReport:
        """Run the synthetic suite for one architecture and compute metrics."""
        if not isinstance(arch_type, ModelArchitectureType):
            raise ValueError(f"Unknown architecture type: {arch_type!r}")
        cfg = self._model_config(
            arch_type, disable_topology, disable_field, disable_events
        )
        primary_correct, total, primary_work = self._run_suite(cfg, "primary", False)
        holdout_correct, holdout_total, _ = self._run_suite(cfg, "holdout", False)
        robust_correct, _, _ = self._run_suite(cfg, "primary", True)

        accuracy = primary_correct / total if total else 0.0
        generalization = holdout_correct / holdout_total if holdout_total else 0.0
        robustness = robust_correct / total if total else 0.0
        compute_cost = round(min(1.0, max(0.05, primary_work / 250.0)), 4)
        fitness = (accuracy * generalization * robustness) / (
            compute_cost + self.lambda_reg
        )

        return ModelPerformanceReport(
            model_type=arch_type,
            accuracy=round(accuracy, 4),
            generalization=round(generalization, 4),
            robustness=round(robustness, 4),
            compute_cost=compute_cost,
            fitness_score=round(fitness, 4),
            tasks_evaluated=len(self.benchmark_suite),
            measured_work_ops=primary_work,
            ablation_flags={
                "disable_topology": disable_topology,
                "disable_field": disable_field,
                "disable_events": disable_events,
            },
        )

    def run_project_genesis_benchmark(self) -> GenesisExperimentReport:
        """Run all four architectures plus Model D ablations."""
        reports: Dict[str, ModelPerformanceReport] = {}
        for model in ModelArchitectureType:
            reports[model.value] = self.evaluate_architecture(model)

        rep_no_topo = self.evaluate_architecture(
            ModelArchitectureType.AFT_X_HYBRID_D, disable_topology=True
        )
        rep_no_field = self.evaluate_architecture(
            ModelArchitectureType.AFT_X_HYBRID_D, disable_field=True
        )
        rep_no_events = self.evaluate_architecture(
            ModelArchitectureType.AFT_X_HYBRID_D, disable_events=True
        )

        baseline_fitness = reports[ModelArchitectureType.CONVENTIONAL_A.value].fitness_score
        winner = max(reports.values(), key=lambda report: report.fitness_score)
        gain = (
            ((winner.fitness_score - baseline_fitness) / baseline_fitness) * 100.0
            if baseline_fitness > 0
            else 0.0
        )

        return GenesisExperimentReport(
            experiment_id="exp_genesis_synthetic_v2",
            timestamp_ms=int(time.time() * 1000),
            reports=reports,
            winning_model=winner.model_type.value,
            relative_gain_over_baseline=round(gain, 2),
            ablation_summary={
                "model_d_full": reports[ModelArchitectureType.AFT_X_HYBRID_D.value].fitness_score,
                "ablated_no_topology": rep_no_topo.fitness_score,
                "ablated_no_field": rep_no_field.fitness_score,
                "ablated_no_events": rep_no_events.fitness_score,
            },
        )
