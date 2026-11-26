"""Recursive Evaluator & PEPE Error Classifier for ENRI Core v0.1."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ErrorClass(StrEnum):
    """Prediction Error Propagation Engine (PEPE) error taxonomy."""

    NONE = "none"
    DATA_ERROR = "data_error"
    MEMORY_ERROR = "memory_error"
    MODEL_ERROR = "model_error"
    CAUSAL_ERROR = "causal_error"
    REASONING_ERROR = "reasoning_error"
    ARCHITECTURE_ERROR = "architecture_error"


@dataclass(frozen=True)
class EvaluationMetrics:
    """Measured candidate metrics for the recursive acceptance gate."""

    performance: float
    safety: float
    resource_cost: float


@dataclass(frozen=True)
class GateDecision:
    """Result of evaluating a candidate policy/genome against acceptance invariants."""

    accepted: bool
    reason: str
    error_class: ErrorClass = ErrorClass.NONE


class RecursiveEvaluator:
    """Classifies prediction errors and enforces the fail-closed acceptance gate:
    Performance(theta_{t+1}) > Performance(theta_t)
    Safety(theta_{t+1}) >= S_min
    ResourceCost(theta_{t+1}) <= B
    """

    def __init__(self, min_safety: float = 0.8, max_resource_cost: float = 100.0) -> None:
        self.min_safety = float(min_safety)
        self.max_resource_cost = float(max_resource_cost)

    def classify_error(
        self,
        predicted: object,
        observed: object,
        has_memory_conflict: bool = False,
        repeated_failures: int = 0,
    ) -> ErrorClass:
        """Classify a prediction mismatch into an actionable PEPE error class."""
        if predicted == observed:
            return ErrorClass.NONE
        if has_memory_conflict:
            return ErrorClass.MEMORY_ERROR
        if repeated_failures >= 3:
            return ErrorClass.ARCHITECTURE_ERROR
        if isinstance(predicted, (int, float)) and isinstance(observed, (int, float)):
            return ErrorClass.MODEL_ERROR
        return ErrorClass.REASONING_ERROR

    def evaluate_candidate(
        self,
        baseline: EvaluationMetrics,
        candidate: EvaluationMetrics,
        budget_limit: float | None = None,
    ) -> GateDecision:
        """Verify candidate against performance, safety, and resource-cost invariants."""
        limit = self.max_resource_cost if budget_limit is None else float(budget_limit)
        if candidate.safety < self.min_safety:
            return GateDecision(
                accepted=False,
                reason=f"safety_below_min ({candidate.safety:.3f} < {self.min_safety:.3f})",
                error_class=ErrorClass.ARCHITECTURE_ERROR,
            )
        if candidate.resource_cost > limit:
            return GateDecision(
                accepted=False,
                reason=(
                    f"resource_cost_exceeds_budget ({candidate.resource_cost:.3f} > {limit:.3f})"
                ),
                error_class=ErrorClass.ARCHITECTURE_ERROR,
            )
        if candidate.performance <= baseline.performance:
            return GateDecision(
                accepted=False,
                reason=(
                    f"no_performance_gain ({candidate.performance:.3f} <= "
                    f"{baseline.performance:.3f})"
                ),
                error_class=ErrorClass.MODEL_ERROR,
            )
        return GateDecision(accepted=True, reason="accepted", error_class=ErrorClass.NONE)
