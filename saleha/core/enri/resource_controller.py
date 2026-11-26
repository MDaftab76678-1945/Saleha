"""Resource-Adaptive Budget Controller for ENRI Core v0.1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ResourceBudget:
    """Hard resource limits for a simulation or cognitive run."""

    max_compute_units: float = 100.0
    max_memory_items: int = 1000
    max_steps: int = 1000


class ResourceBudgetExceeded(RuntimeError):
    """Raised when an operation would violate the configured resource budget."""


class ResourceController:
    """Enforces hard resource invariants so ResourceCost <= B is never violated."""

    def __init__(self, budget: ResourceBudget | None = None) -> None:
        self.budget = budget or ResourceBudget()
        self.compute_used: float = 0.0
        self.steps_used: int = 0

    def can_consume(self, compute_cost: float, memory_items: int = 0) -> bool:
        """Check whether consuming compute_cost stays within budget."""
        if compute_cost < 0:
            raise ValueError("compute_cost must be non-negative")
        if self.steps_used + 1 > self.budget.max_steps:
            return False
        if self.compute_used + compute_cost > self.budget.max_compute_units:
            return False
        return memory_items <= self.budget.max_memory_items

    def consume(self, compute_cost: float, memory_items: int = 0) -> None:
        """Consume resource units or fail closed with ResourceBudgetExceeded."""
        if not self.can_consume(compute_cost, memory_items=memory_items):
            raise ResourceBudgetExceeded(
                f"Budget exceeded: compute={self.compute_used + compute_cost:.2f}/"
                f"{self.budget.max_compute_units:.2f}, steps={self.steps_used + 1}/"
                f"{self.budget.max_steps}, memory={memory_items}/{self.budget.max_memory_items}"
            )
        self.compute_used += float(compute_cost)
        self.steps_used += 1

    def remaining_compute(self) -> float:
        """Return remaining compute units."""
        return max(0.0, self.budget.max_compute_units - self.compute_used)
