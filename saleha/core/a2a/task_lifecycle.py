"""Task lifecycle state machine conforming to the A2A v1.0 protocol specification.

States:
  submitted -> working -> input_required / auth_required -> completed / failed / canceled
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set


class TaskState(str, Enum):
    """A2A Standard Task Lifecycle States."""

    SUBMITTED = "submitted"
    WORKING = "working"
    INPUT_REQUIRED = "input_required"
    AUTH_REQUIRED = "auth_required"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


class A2AInvalidStateTransitionError(ValueError):
    """Raised when an illegal lifecycle transition is attempted."""


# Legal state transitions mapping
_VALID_TRANSITIONS: Dict[TaskState, Set[TaskState]] = {
    TaskState.SUBMITTED: {TaskState.WORKING, TaskState.CANCELED, TaskState.FAILED},
    TaskState.WORKING: {
        TaskState.INPUT_REQUIRED,
        TaskState.AUTH_REQUIRED,
        TaskState.COMPLETED,
        TaskState.FAILED,
        TaskState.CANCELED,
    },
    TaskState.INPUT_REQUIRED: {
        TaskState.WORKING,
        TaskState.FAILED,
        TaskState.CANCELED,
    },
    TaskState.AUTH_REQUIRED: {
        TaskState.WORKING,
        TaskState.FAILED,
        TaskState.CANCELED,
    },
    TaskState.COMPLETED: set(),
    TaskState.FAILED: set(),
    TaskState.CANCELED: set(),
}


@dataclass
class TaskArtifact:
    """Artifact produced during task execution."""

    id: str
    mime_type: str
    uri: str
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "mimeType": self.mime_type,
            "uri": self.uri,
            "description": self.description,
        }


@dataclass
class A2ATask:
    """Represents an A2A task instance with complete state transition audit."""

    task_id: str
    initiator_agent_id: str
    assigned_agent_url: str
    skill_id: str
    input_payload: Dict[str, Any]
    state: TaskState = TaskState.SUBMITTED
    output_payload: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    artifacts: List[TaskArtifact] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    history: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.history:
            self.history.append({
                "from_state": None,
                "to_state": self.state.value,
                "timestamp": self.created_at,
                "reason": "Task initialized",
            })

    def transition_to(self, new_state: TaskState, reason: str = "") -> None:
        """Transitions task to new state with strict legal transition validation."""
        allowed = _VALID_TRANSITIONS.get(self.state, set())
        if new_state not in allowed:
            raise A2AInvalidStateTransitionError(
                f"Cannot transition task '{self.task_id}' from '{self.state.value}' to '{new_state.value}'."
            )
        old_state = self.state
        self.state = new_state
        self.updated_at = time.time()
        self.history.append({
            "from_state": old_state.value,
            "to_state": new_state.value,
            "timestamp": self.updated_at,
            "reason": reason,
        })

    def is_terminal(self) -> bool:
        """Returns True if the task has reached a terminal state."""
        return self.state in {TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELED}

    def add_artifact(self, artifact_id: str, mime_type: str, uri: str, description: str = "") -> TaskArtifact:
        art = TaskArtifact(id=artifact_id, mime_type=mime_type, uri=uri, description=description)
        self.artifacts.append(art)
        return art

    def to_dict(self) -> Dict[str, Any]:
        return {
            "taskId": self.task_id,
            "initiatorAgentId": self.initiator_agent_id,
            "assignedAgentUrl": self.assigned_agent_url,
            "skillId": self.skill_id,
            "state": self.state.value,
            "inputPayload": self.input_payload,
            "outputPayload": self.output_payload,
            "errorMessage": self.error_message,
            "artifacts": [a.to_dict() for a in self.artifacts],
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "history": self.history,
        }


class TaskLifecycleManager:
    """In-memory coordinator for A2A task lifecycles with state transition listeners."""

    def __init__(self) -> None:
        self._tasks: Dict[str, A2ATask] = {}
        self._listeners: List[Callable[[A2ATask, TaskState, TaskState], None]] = []

    def create_task(
        self,
        initiator_agent_id: str,
        assigned_agent_url: str,
        skill_id: str,
        input_payload: Dict[str, Any],
        task_id: Optional[str] = None,
    ) -> A2ATask:
        tid = task_id or f"task_{uuid.uuid4().hex[:12]}"
        task = A2ATask(
            task_id=tid,
            initiator_agent_id=initiator_agent_id,
            assigned_agent_url=assigned_agent_url,
            skill_id=skill_id,
            input_payload=input_payload,
        )
        self._tasks[tid] = task
        return task

    def get_task(self, task_id: str) -> Optional[A2ATask]:
        return self._tasks.get(task_id)

    def transition_task(self, task_id: str, new_state: TaskState, reason: str = "") -> A2ATask:
        task = self._tasks.get(task_id)
        if not task:
            raise KeyError(f"Task with ID '{task_id}' not found.")
        old_state = task.state
        task.transition_to(new_state, reason=reason)
        for listener in self._listeners:
            try:
                listener(task, old_state, new_state)
            except Exception:
                pass
        return task

    def add_listener(self, callback: Callable[[A2ATask, TaskState, TaskState], None]) -> None:
        self._listeners.append(callback)

    def list_tasks(self, state: Optional[TaskState] = None) -> List[A2ATask]:
        if state is None:
            return list(self._tasks.values())
        return [t for t in self._tasks.values() if t.state == state]
