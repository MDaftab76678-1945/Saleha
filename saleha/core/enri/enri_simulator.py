"""Deterministic ENRI Core v0.1 Simulator.

Executes closed-loop state transitions:
    I_{t+1} = Phi(I_t, e_t, theta_t)
with zero LLM dependencies, reproducible event logs, conflict detection,
topology structural cost tracking, reversible DNA mutations, and strict
resource budget enforcement.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from saleha.core.enri.adaptive_memory import AdaptiveMemory, MemoryConflict
from saleha.core.enri.digital_dna import ENRIDNAManager, ENRIGenome
from saleha.core.enri.event_engine import ENRIEvent, EventEngine
from saleha.core.enri.recursive_evaluator import (
    ErrorClass,
    EvaluationMetrics,
    GateDecision,
    RecursiveEvaluator,
)
from saleha.core.enri.resource_controller import ResourceBudget, ResourceController
from saleha.core.enri.topology_engine import TopologyEngine, TopologyMetrics


@dataclass(frozen=True)
class StepResult:
    """Observable result of processing a single ENRI event."""

    event: ENRIEvent
    conflict: Optional[MemoryConflict]
    error_class: ErrorClass
    topology_metrics: TopologyMetrics
    compute_used: float
    active_genome_hash: str


def default_enri_genome() -> ENRIGenome:
    """Return the canonical genesis genome for ENRI Core v0.1."""
    return ENRIGenome(
        modules=(
            "event_engine",
            "topology_engine",
            "adaptive_memory",
            "recursive_evaluator",
            "resource_controller",
        ),
        connections=(
            ("event_engine", "adaptive_memory"),
            ("event_engine", "topology_engine"),
            ("adaptive_memory", "recursive_evaluator"),
            ("topology_engine", "recursive_evaluator"),
        ),
        parameters={"prune_threshold": 0.2, "prediction_loss": 0.0},
        capabilities=("event_replay", "conflict_detection", "topology_pruning", "dna_rollback"),
        resource_limits={"max_compute_units": 100.0},
    )


class ENRISimulator:
    """Deterministic simulator for ENRI Core v0.1."""

    def __init__(
        self,
        budget: Optional[ResourceBudget] = None,
        genome: Optional[ENRIGenome] = None,
        min_safety: float = 0.8,
    ) -> None:
        self.events = EventEngine()
        self.topology = TopologyEngine()
        self.memory = AdaptiveMemory()
        self.resources = ResourceController(budget=budget)
        self.dna = ENRIDNAManager(genome or default_enri_genome())
        self.evaluator = RecursiveEvaluator(
            min_safety=min_safety,
            max_resource_cost=self.resources.budget.max_compute_units,
        )
        self._consecutive_failures: int = 0

    def step(
        self,
        subject: str,
        action: str,
        obj: str = "",
        context: Optional[Dict[str, Any]] = None,
        compute_cost: float = 1.0,
        timestamp: Optional[float] = None,
    ) -> StepResult:
        """Advance state I_t -> I_{t+1} on one event, failing closed on budget violation."""
        ctx = dict(context) if context is not None else {}
        mem_count = len(self.memory.snapshot()["entries"])
        self.resources.consume(compute_cost=compute_cost, memory_items=mem_count)

        event = self.events.emit(
            subject=subject,
            action=action,
            obj=obj,
            timestamp=timestamp,
            context=ctx,
        )

        conflict: Optional[MemoryConflict] = None
        if "memory_key" in ctx and "memory_value" in ctx:
            conflict = self.memory.write(
                key=str(ctx["memory_key"]),
                value=ctx["memory_value"],
                confidence=float(ctx.get("confidence", 1.0)),
                event_id=event.event_id,
            )

        if "relation" in ctx and obj:
            self.topology.upsert_edge(
                source=subject,
                target=obj,
                relation=str(ctx["relation"]),
                weight=float(ctx.get("weight", 1.0)),
            )
        else:
            self.topology.add_node(subject)

        error_class = ErrorClass.NONE
        if "predicted" in ctx and "observed" in ctx:
            error_class = self.evaluator.classify_error(
                predicted=ctx["predicted"],
                observed=ctx["observed"],
                has_memory_conflict=conflict is not None,
                repeated_failures=self._consecutive_failures + (1 if ctx["predicted"] != ctx["observed"] else 0),
            )
            if error_class == ErrorClass.NONE:
                self._consecutive_failures = 0
            else:
                self._consecutive_failures += 1

        pred_loss = float(ctx.get("prediction_loss", 1.0 if error_class != ErrorClass.NONE else 0.0))
        metrics = self.topology.measure(prediction_loss=pred_loss)

        return StepResult(
            event=event,
            conflict=conflict,
            error_class=error_class,
            topology_metrics=metrics,
            compute_used=self.resources.compute_used,
            active_genome_hash=self.dna.active.version_hash,
        )

    def try_evolve(
        self,
        param_key: str,
        new_value: Any,
        baseline: EvaluationMetrics,
        candidate_metrics: EvaluationMetrics,
        extra_module: Optional[str] = None,
    ) -> Tuple[GateDecision, ENRIGenome]:
        """Attempt a gated genome mutation; keep active genome unchanged on rejection."""
        candidate = self.dna.propose_parameter_mutation(
            param_key=param_key,
            new_value=new_value,
            extra_module=extra_module,
        )
        decision = self.evaluator.evaluate_candidate(
            baseline=baseline,
            candidate=candidate_metrics,
            budget_limit=self.resources.budget.max_compute_units,
        )
        if decision.accepted:
            self.dna.commit(candidate)
            self.events.emit(
                subject="enri_dna",
                action="mutation_accepted",
                obj=candidate.version_hash,
                context={"param_key": param_key, "reason": decision.reason},
            )
        else:
            self.events.emit(
                subject="enri_dna",
                action="mutation_rejected",
                obj=candidate.version_hash,
                context={"param_key": param_key, "reason": decision.reason},
            )
        return decision, self.dna.active

    def state_digest(self) -> Dict[str, Any]:
        """Return a deterministic summary of the full simulator state."""
        return {
            "event_digest": self.events.digest(),
            "event_count": len(self.events.history()),
            "topology": self.topology.snapshot(),
            "memory": self.memory.snapshot(),
            "compute_used": self.resources.compute_used,
            "active_genome_hash": self.dna.active.version_hash,
            "lineage_length": len(self.dna.lineage),
        }
