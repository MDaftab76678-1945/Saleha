"""Saleha Services: Distributed Task Broker Protocol & Schema.

Defines task message payloads, priority levels, execution states,
and serialization contracts for distributed multi-agent task execution.
"""

from __future__ import annotations

import enum
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


class TaskPriority(enum.IntEnum):
    """Execution priority order: Lower integer value = Higher priority (0 is highest)."""
    CRITICAL = 0
    HIGH = 10
    NORMAL = 20
    BACKGROUND = 30


class TaskState(str, enum.Enum):
    """Lifecycle states of an orchestrated task."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


@dataclass
class TaskMessage:
    """Canonical task payload routed through the broker."""
    task_id: str
    topic: str
    payload: Dict[str, Any]
    priority: int = TaskPriority.NORMAL
    max_retries: int = 3
    retry_count: int = 0
    state: str = TaskState.PENDING.value
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    worker_id: Optional[str] = None

    @classmethod
    def create(
        cls,
        topic: str,
        payload: Dict[str, Any],
        priority: int = TaskPriority.NORMAL,
        max_retries: int = 3,
        task_id: Optional[str] = None,
    ) -> TaskMessage:
        t_id = task_id or f"task_{uuid.uuid4().hex[:12]}"
        now = time.time()
        return cls(
            task_id=t_id,
            topic=topic,
            payload=payload,
            priority=priority,
            max_retries=max_retries,
            retry_count=0,
            state=TaskState.PENDING.value,
            created_at=now,
            updated_at=now,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> TaskMessage:
        return cls(**data)


@dataclass
class BrokerStats:
    """Aggregate operational metrics of the task broker."""
    total_submitted: int = 0
    total_completed: int = 0
    total_failed: int = 0
    total_dead_letter: int = 0
    pending_depth: int = 0
    active_workers: int = 0
    uptime_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
