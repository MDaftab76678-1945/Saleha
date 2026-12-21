"""Core contracts for the Adaptive Intelligence Engineering Platform (AIEP / IES v0.1).

Defines model-independent interfaces so LLMs, symbolic solvers, math engines,
search algorithms, and simulators share one uniform contract:
- CognitiveEngine protocol and CognitiveEngineRegistry
- ProblemSpecification and TaskRecord state machine contracts
- Standardized EventEnvelope and DurableEventBus
- VerifiedImprovementMetric
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Protocol, Set, Tuple, runtime_checkable

# ============================================================================
# 1. Task State Machine & Problem Specification Contracts
# ============================================================================


class TaskState(str, Enum):
    CREATED = "Created"
    PLANNED = "Planned"
    READY = "Ready"
    RUNNING = "Running"
    VERIFYING = "Verifying"
    COMPLETED = "Completed"
    FAILED = "Failed"
    RECOVERY = "Recovery"
    ARCHIVED = "Archived"


ALLOWED_TASK_TRANSITIONS: Dict[TaskState, Set[TaskState]] = {
    TaskState.CREATED: {TaskState.PLANNED, TaskState.FAILED},
    TaskState.PLANNED: {TaskState.READY, TaskState.FAILED},
    TaskState.READY: {TaskState.RUNNING, TaskState.FAILED},
    TaskState.RUNNING: {TaskState.VERIFYING, TaskState.FAILED, TaskState.RECOVERY},
    TaskState.VERIFYING: {TaskState.COMPLETED, TaskState.FAILED, TaskState.RECOVERY},
    TaskState.FAILED: {TaskState.RECOVERY, TaskState.ARCHIVED},
    TaskState.RECOVERY: {TaskState.READY, TaskState.FAILED, TaskState.ARCHIVED},
    TaskState.COMPLETED: {TaskState.ARCHIVED},
    TaskState.ARCHIVED: set(),
}


@dataclass(frozen=True)
class ResourceBudget:
    max_ms: int = 30_000
    max_memory_mb: int = 512
    max_tokens: int = 4096
    max_cost_units: float = 10.0


@dataclass(frozen=True)
class ResourceEstimate:
    estimated_ms: int
    estimated_memory_mb: int
    estimated_cost_units: float
    requires_gpu: bool = False


@dataclass
class ProblemSpecification:
    """Formal task specification produced before execution starts."""

    objective: str
    problem_classes: List[str]
    constraints: Dict[str, Any] = field(default_factory=dict)
    success_criteria: List[str] = field(default_factory=list)
    required_evidence: List[str] = field(default_factory=list)
    budget: ResourceBudget = field(default_factory=ResourceBudget)


@dataclass
class TaskRecord:
    task_id: str
    project_id: str
    objective: str
    state: TaskState = TaskState.CREATED
    parent_id: Optional[str] = None
    priority: int = 1
    dependencies: List[str] = field(default_factory=list)
    assigned_engine: Optional[str] = None
    budget: ResourceBudget = field(default_factory=ResourceBudget)
    checkpoint_id: Optional[str] = None
    result_artifact_id: Optional[str] = None
    error_message: str = ""
    updated_at_ms: int = field(default_factory=lambda: int(time.time() * 1000))


# ============================================================================
# 2. CognitiveEngine Protocol & Registry
# ============================================================================


@dataclass
class CognitiveRequest:
    request_id: str
    objective: str
    required_capabilities: Set[str]
    payload: Dict[str, Any] = field(default_factory=dict)
    budget: ResourceBudget = field(default_factory=ResourceBudget)


@dataclass
class CognitiveResult:
    engine_id: str
    request_id: str
    success: bool
    output: Any
    evidence: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    latency_ms: float = 0.0
    cost_units: float = 0.0
    error: str = ""


@runtime_checkable
class CognitiveEngine(Protocol):
    """Uniform contract for neural, symbolic, math, search, and simulation engines."""

    def engine_id(self) -> str: ...

    def capabilities(self) -> Set[str]: ...

    def estimate_cost(self, request: CognitiveRequest) -> ResourceEstimate: ...

    def solve(self, request: CognitiveRequest) -> CognitiveResult: ...


class CognitiveEngineRegistry:
    """Registers heterogeneous cognitive engines and routes requests by capability and cost."""

    def __init__(self) -> None:
        self._engines: Dict[str, CognitiveEngine] = {}

    def register(self, engine: CognitiveEngine) -> None:
        eid = engine.engine_id()
        if not eid.strip():
            raise ValueError("engine_id must be non-empty")
        self._engines[eid] = engine

    def list_ids(self) -> List[str]:
        return sorted(self._engines.keys())

    def get(self, engine_id: str) -> CognitiveEngine:
        engine = self._engines.get(engine_id)
        if engine is None:
            raise KeyError(f"CognitiveEngine '{engine_id}' not registered")
        return engine

    def select_best(
        self,
        request: CognitiveRequest,
        gpu_available: bool = False,
        exclude_ids: Optional[Set[str]] = None,
    ) -> Tuple[CognitiveEngine, ResourceEstimate]:
        """Selects the lowest-cost capable engine within the request resource budget."""
        excluded = exclude_ids or set()
        candidates: List[Tuple[CognitiveEngine, ResourceEstimate]] = []

        for eid, engine in self._engines.items():
            if eid in excluded:
                continue
            if not request.required_capabilities.issubset(engine.capabilities()):
                continue
            est = engine.estimate_cost(request)
            if est.requires_gpu and not gpu_available:
                continue
            if (
                est.estimated_ms > request.budget.max_ms
                or est.estimated_memory_mb > request.budget.max_memory_mb
                or est.estimated_cost_units > request.budget.max_cost_units
            ):
                continue
            candidates.append((engine, est))

        if not candidates:
            raise RuntimeError(
                f"No registered CognitiveEngine satisfies capabilities "
                f"{sorted(request.required_capabilities)} within budget"
            )

        candidates.sort(
            key=lambda pair: (pair[1].estimated_cost_units, pair[1].estimated_ms, pair[0].engine_id())
        )
        return candidates[0]


# ============================================================================
# 3. Standardized Event Protocol & Bus
# ============================================================================


EVENT_FAMILIES = frozenset(
    {"task", "cognition", "knowledge", "execution", "evaluation", "evolution", "resource"}
)


@dataclass(frozen=True)
class EventEnvelope:
    event_id: str
    event_type: str  # "<family>.<subject>.<verb>"
    producer: str
    correlation_id: str
    payload: Dict[str, Any]
    timestamp_ms: int
    task_id: Optional[str] = None

    def __post_init__(self) -> None:
        family = self.event_type.split(".", 1)[0]
        if family not in EVENT_FAMILIES:
            raise ValueError(f"Unknown event family '{family}' in '{self.event_type}'")


EventHandler = Callable[[EventEnvelope], None]


class DurableEventBus:
    """In-process pub/sub event bus with optional durable persistence hook."""

    def __init__(self, persist_fn: Optional[Callable[[EventEnvelope], None]] = None) -> None:
        self._persist_fn = persist_fn
        self._subscribers: Dict[str, List[EventHandler]] = {}
        self._history: List[EventEnvelope] = []

    def subscribe(self, prefix: str, handler: EventHandler) -> None:
        self._subscribers.setdefault(prefix, []).append(handler)

    def publish(
        self,
        event_type: str,
        producer: str,
        correlation_id: str,
        payload: Dict[str, Any],
        task_id: Optional[str] = None,
    ) -> EventEnvelope:
        env = EventEnvelope(
            event_id=f"evt_{uuid.uuid4().hex[:12]}",
            event_type=event_type,
            producer=producer,
            correlation_id=correlation_id,
            payload=dict(payload),
            timestamp_ms=int(time.time() * 1000),
            task_id=task_id,
        )
        if self._persist_fn is not None:
            self._persist_fn(env)
        self._history.append(env)
        for prefix, handlers in self._subscribers.items():
            if prefix == "*" or event_type.startswith(prefix):
                for handler in handlers:
                    handler(env)
        return env

    def history(self, family: Optional[str] = None) -> List[EventEnvelope]:
        if family is None:
            return list(self._history)
        return [e for e in self._history if e.event_type.startswith(f"{family}.")]


# ============================================================================
# 4. Improvement Metric
# ============================================================================


@dataclass
class VerifiedImprovementMetric:
    """Tracks Accepted Improvements / Total Proposed Improvements."""

    total_proposed: int = 0
    accepted: int = 0

    @property
    def ratio(self) -> float:
        if self.total_proposed == 0:
            return 0.0
        return round(self.accepted / self.total_proposed, 4)

    def record(self, was_accepted: bool) -> float:
        self.total_proposed += 1
        if was_accepted:
            self.accepted += 1
        return self.ratio


def make_stable_id(prefix: str, payload: str) -> str:
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"
