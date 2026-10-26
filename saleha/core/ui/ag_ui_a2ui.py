"""AG-UI & A2UI Protocol Engine for Saleha.

Implements the Dual-Protocol Frontend Pattern (2026 Blueprint):
1. AG-UI (Event Streaming Layer): Typed streaming of agent actions, tool calls,
   state deltas, and human interrupts over SSE / WebSockets.
2. A2UI (Shared State Schema): Thread-safe collaborative workspace state tree
   synchronized bi-directionally between human canvas and coordinator agents.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class AGUIEventType(str, Enum):
    """AG-UI Event Types for real-time streaming."""

    RUN_STARTED = "RUN_STARTED"
    TEXT_MESSAGE_CONTENT = "TEXT_MESSAGE_CONTENT"
    TOOL_CALL_START = "TOOL_CALL_START"
    TOOL_CALL_DELTA = "TOOL_CALL_DELTA"
    TOOL_CALL_RESULT = "TOOL_CALL_RESULT"
    STATE_DELTA = "STATE_DELTA"
    INTERRUPT_APPROVAL_REQUIRED = "INTERRUPT_APPROVAL_REQUIRED"
    RUN_FINISHED = "RUN_FINISHED"


@dataclass
class AGUIEvent:
    """A typed event streamed from backend agents to the AG-UI canvas."""

    event_type: AGUIEventType
    session_id: str
    task_id: str
    payload: Dict[str, Any]
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.event_type.value,
            "sessionId": self.session_id,
            "taskId": self.task_id,
            "timestamp": round(self.timestamp, 3),
            "payload": self.payload,
        }

    def to_sse(self) -> str:
        """Formats the event as an RFC-compliant Server-Sent Event (SSE) frame."""
        data_json = json.dumps(self.to_dict())
        return f"event: {self.event_type.value}\ndata: {data_json}\n\n"


@dataclass
class PendingHumanApproval:
    """Approval request for high-risk or critical tool calls."""

    action_id: str
    requested_by_agent: str
    tool_name: str
    risk_level: str  # "low" | "medium" | "high" | "critical"
    payload_preview: Dict[str, Any]
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "actionId": self.action_id,
            "requestedByAgent": self.requested_by_agent,
            "toolName": self.tool_name,
            "riskLevel": self.risk_level,
            "payloadPreview": self.payload_preview,
            "createdAt": self.created_at,
        }


@dataclass
class CollaborativeWorkspaceState:
    """Shared state contract between human canvas and agent runtime (A2UI)."""

    session_id: str
    active_goal: str = ""
    task_graph: Dict[str, Any] = field(default_factory=dict)
    pending_human_approvals: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    synthesized_capabilities: List[Dict[str, Any]] = field(default_factory=list)
    shared_data: Dict[str, Any] = field(default_factory=dict)
    version: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sessionId": self.session_id,
            "activeGoal": self.active_goal,
            "taskGraph": self.task_graph,
            "pendingHumanApprovals": self.pending_human_approvals,
            "synthesizedCapabilities": self.synthesized_capabilities,
            "sharedData": self.shared_data,
            "version": self.version,
        }


class A2UIStateStore:
    """Thread-safe persistent state store and AG-UI event emitter."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self._lock = threading.RLock()
        self._state = CollaborativeWorkspaceState(session_id=session_id)
        self.event_log: List[AGUIEvent] = []
        self._subscribers: List[Callable[[AGUIEvent], None]] = []

    @property
    def state(self) -> CollaborativeWorkspaceState:
        with self._lock:
            return self._state

    def subscribe(self, callback: Callable[[AGUIEvent], None]) -> None:
        with self._lock:
            self._subscribers.append(callback)

    def emit(self, event_type: AGUIEventType, task_id: str, payload: Dict[str, Any]) -> AGUIEvent:
        event = AGUIEvent(
            event_type=event_type,
            session_id=self.session_id,
            task_id=task_id,
            payload=payload,
        )
        with self._lock:
            self.event_log.append(event)
            subs = list(self._subscribers)
        for sub in subs:
            try:
                sub(event)
            except Exception:
                pass
        return event

    def set_active_goal(self, goal: str) -> None:
        with self._lock:
            self._state.active_goal = goal
            self._state.version += 1
        self.emit(AGUIEventType.STATE_DELTA, "global", {"activeGoal": goal, "version": self._state.version})

    def update_task_state(self, task_id: str, patch: Dict[str, Any]) -> None:
        with self._lock:
            current = self._state.task_graph.get(task_id, {})
            current.update(patch)
            self._state.task_graph[task_id] = current
            self._state.version += 1
        self.emit(
            AGUIEventType.STATE_DELTA,
            task_id,
            {"taskGraph": {task_id: current}, "version": self._state.version},
        )

    def request_human_approval(
        self,
        task_id: str,
        action_id: str,
        requested_by_agent: str,
        tool_name: str,
        risk_level: str,
        payload_preview: Dict[str, Any],
    ) -> AGUIEvent:
        approval = PendingHumanApproval(
            action_id=action_id,
            requested_by_agent=requested_by_agent,
            tool_name=tool_name,
            risk_level=risk_level,
            payload_preview=payload_preview,
        )
        with self._lock:
            self._state.pending_human_approvals[task_id] = approval.to_dict()
            self._state.version += 1
        return self.emit(
            AGUIEventType.INTERRUPT_APPROVAL_REQUIRED,
            task_id,
            approval.to_dict(),
        )

    def resolve_human_approval(self, task_id: str, approved: bool) -> Optional[Dict[str, Any]]:
        with self._lock:
            approval = self._state.pending_human_approvals.pop(task_id, None)
            if approval:
                self._state.version += 1
        if approval:
            self.emit(
                AGUIEventType.STATE_DELTA,
                task_id,
                {"resolvedApproval": {"taskId": task_id, "approved": approved}},
            )
        return approval

    def update_shared_data(self, key: str, value: Any) -> None:
        with self._lock:
            self._state.shared_data[key] = value
            self._state.version += 1
        self.emit(
            AGUIEventType.STATE_DELTA,
            "global",
            {"sharedData": {key: value}, "version": self._state.version},
        )
