"""Deterministic, content-addressed Event Engine for ENRI Core v0.1.

Events are first-class computational objects:
    e_i = (subject, action, obj, tau=(seq, timestamp), context)
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ENRIEvent:
    """Immutable, deterministic ENRI event."""

    subject: str
    action: str
    obj: str
    seq: int
    timestamp: float
    context: Dict[str, Any] = field(default_factory=dict)
    parent_ids: Tuple[str, ...] = ()
    event_id: str = ""

    def __post_init__(self) -> None:
        if not self.subject or not self.action:
            raise ValueError("ENRIEvent requires non-empty subject and action")
        if not self.event_id:
            payload = {
                "subject": self.subject,
                "action": self.action,
                "obj": self.obj,
                "seq": self.seq,
                "timestamp": self.timestamp,
                "context": self.context,
                "parent_ids": list(self.parent_ids),
            }
            digest = hashlib.sha256(
                json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
            ).hexdigest()[:16]
            object.__setattr__(self, "event_id", f"evt-{self.seq:06d}-{digest}")


class EventEngine:
    """Append-only deterministic event log with causal lineage lookup."""

    def __init__(self) -> None:
        self._events: List[ENRIEvent] = []
        self._by_id: Dict[str, ENRIEvent] = {}

    def emit(
        self,
        subject: str,
        action: str,
        obj: str = "",
        timestamp: Optional[float] = None,
        context: Optional[Dict[str, Any]] = None,
        parent_ids: Tuple[str, ...] = (),
    ) -> ENRIEvent:
        """Create, validate, and append a deterministic event."""
        seq = len(self._events)
        ts = float(seq) if timestamp is None else float(timestamp)
        ctx = dict(context) if context is not None else {}
        for pid in parent_ids:
            if pid not in self._by_id:
                raise KeyError(f"Unknown parent event_id: {pid}")
        event = ENRIEvent(
            subject=subject,
            action=action,
            obj=obj,
            seq=seq,
            timestamp=ts,
            context=ctx,
            parent_ids=tuple(parent_ids),
        )
        self._events.append(event)
        self._by_id[event.event_id] = event
        return event

    def history(self) -> Tuple[ENRIEvent, ...]:
        """Return an immutable snapshot of all events in order."""
        return tuple(self._events)

    def get(self, event_id: str) -> Optional[ENRIEvent]:
        """Look up an event by its deterministic ID."""
        return self._by_id.get(event_id)

    def digest(self) -> str:
        """Compute a deterministic hash over the entire event history."""
        ids = [e.event_id for e in self._events]
        return hashlib.sha256(json.dumps(ids).encode("utf-8")).hexdigest()

    def clear(self) -> None:
        """Reset the event log."""
        self._events.clear()
        self._by_id.clear()
