"""Adaptive Memory with explicit conflict detection for ENRI Core v0.1."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class MemoryConflict:
    """Recorded contradiction when a key receives a conflicting value."""

    key: str
    existing_value: Any
    incoming_value: Any
    existing_confidence: float
    incoming_confidence: float
    event_id: str
    resolved_to: Any


@dataclass
class MemoryEntry:
    """Versioned adaptive memory record."""

    key: str
    value: Any
    confidence: float = 1.0
    event_id: str = ""
    revision: int = 1


class AdaptiveMemory:
    """Deterministic key-value memory that detects and logs value conflicts."""

    def __init__(self) -> None:
        self._entries: Dict[str, MemoryEntry] = {}
        self._conflicts: List[MemoryConflict] = []

    def write(
        self,
        key: str,
        value: Any,
        confidence: float = 1.0,
        event_id: str = "",
    ) -> Optional[MemoryConflict]:
        """Store a value; if it conflicts with an existing value, record a conflict."""
        if not key:
            raise ValueError("Memory key must be non-empty")
        conf = max(0.0, min(1.0, float(confidence)))
        existing = self._entries.get(key)
        if existing is None:
            self._entries[key] = MemoryEntry(
                key=key,
                value=value,
                confidence=conf,
                event_id=event_id,
                revision=1,
            )
            return None

        if existing.value == value:
            existing.confidence = max(existing.confidence, conf)
            existing.event_id = event_id or existing.event_id
            return None

        # Higher or equal confidence wins; otherwise keep existing, but always log conflict.
        if conf >= existing.confidence:
            resolved = value
            self._entries[key] = MemoryEntry(
                key=key,
                value=value,
                confidence=conf,
                event_id=event_id,
                revision=existing.revision + 1,
            )
        else:
            resolved = existing.value

        conflict = MemoryConflict(
            key=key,
            existing_value=existing.value,
            incoming_value=value,
            existing_confidence=existing.confidence,
            incoming_confidence=conf,
            event_id=event_id,
            resolved_to=resolved,
        )
        self._conflicts.append(conflict)
        return conflict

    def read(self, key: str) -> Optional[MemoryEntry]:
        """Retrieve a memory entry by key."""
        return self._entries.get(key)

    def conflicts(self) -> Tuple[MemoryConflict, ...]:
        """Return all recorded memory conflicts."""
        return tuple(self._conflicts)

    def snapshot(self) -> Dict[str, Any]:
        """Return a deterministic serializable snapshot."""
        return {
            "entries": {
                k: {
                    "value": v.value,
                    "confidence": v.confidence,
                    "event_id": v.event_id,
                    "revision": v.revision,
                }
                for k, v in sorted(self._entries.items())
            },
            "conflict_count": len(self._conflicts),
        }
