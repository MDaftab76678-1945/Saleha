"""
Saleha Core: Last-Write-Wins (LWW) CRDT State Store.

In-memory conflict-free replicated state for multi-agent swarm convergence.
Each key holds one register; concurrent mutations resolve by a totally-ordered
``MonotonicTimestamp`` (wall clock nanoseconds, then per-core sequence), so two
replicas that observed the same set of mutations always converge to the same
value without a coordinator -- the property the swarm checkpoint and message
bus layers need for cheap state sync.

Adapted from the heapless bare-metal Rust LWW CRDT (``BareMetalStateConvergenceMatrix``)
in the research notebook "Cryptographic Acceleration, RNS-NTT & Bare-Metal CRDT";
this is the CPython implementation for ``saleha.core.swarm``. Timestamp ties
keep the existing value (strictly-greater wins), matching the original
unmanaged-memory invariant.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional


@dataclass(frozen=True, order=True)
class MonotonicTimestamp:
    """Total order: wall-clock nanoseconds first, then a per-core sequence."""

    wall_clock_ns: int
    sequence: int

    def __post_init__(self) -> None:
        if self.wall_clock_ns < 0:
            raise ValueError("wall_clock_ns must be >= 0")
        if self.sequence < 0:
            raise ValueError("sequence must be >= 0")


@dataclass(frozen=True)
class LWWRegister:
    """One key's current value and the timestamp that won."""

    key: bytes
    value: bytes
    timestamp: MonotonicTimestamp


class CRDTStateStore:
    """Bounded (or unbounded) map of ``bytes`` keys to LWW registers.

    ``max_keys`` mirrors the notebook's fixed ``STATE_CAPACITY``: a mutation
    for a *new* key past the limit is rejected; updates to already-present
    keys are always allowed. ``max_keys=None`` is unbounded (dict-backed).
    """

    def __init__(self, max_keys: Optional[int] = None) -> None:
        if max_keys is not None and max_keys < 0:
            raise ValueError("max_keys must be >= 0 or None")
        self._max_keys = max_keys
        self._registers: Dict[bytes, LWWRegister] = {}

    @property
    def max_keys(self) -> Optional[int]:
        return self._max_keys

    def __len__(self) -> int:
        return len(self._registers)

    def __contains__(self, key: object) -> bool:
        return key in self._registers

    def __iter__(self) -> Iterator[bytes]:
        return iter(self._registers)

    def mutate(
        self,
        key: bytes,
        value: bytes,
        timestamp: MonotonicTimestamp,
    ) -> bool:
        """Apply one local mutation. True if it won, False if stale or full."""
        if not isinstance(key, bytes):
            raise TypeError(f"key must be bytes, got {type(key).__name__}")
        if not isinstance(value, bytes):
            raise TypeError(f"value must be bytes, got {type(value).__name__}")
        if not isinstance(timestamp, MonotonicTimestamp):
            raise TypeError(
                f"timestamp must be MonotonicTimestamp, got {type(timestamp).__name__}"
            )

        existing = self._registers.get(key)
        if existing is None:
            if self._max_keys is not None and len(self._registers) >= self._max_keys:
                return False
            self._registers[key] = LWWRegister(key=key, value=value, timestamp=timestamp)
            return True

        # Strictly-greater wins; equal timestamps keep the incumbent.
        if timestamp <= existing.timestamp:
            return False
        self._registers[key] = LWWRegister(key=key, value=value, timestamp=timestamp)
        return True

    def get(self, key: bytes) -> Optional[LWWRegister]:
        """Current register for *key*, or None if absent."""
        return self._registers.get(key)

    def snapshot(self) -> Dict[bytes, LWWRegister]:
        """Shallow copy of all registers (register values are immutable)."""
        return dict(self._registers)

    def merge(self, other: "CRDTStateStore") -> int:
        """Fold every register from *other* into this store (LWW-resolved).

        Returns the number of registers that changed here. Merge is
        commutative and idempotent: ``a.merge(b)`` then ``b.merge(a)`` (or a
        repeat of the same merge) leaves both stores with identical state.
        """
        if not isinstance(other, CRDTStateStore):
            raise TypeError(f"other must be CRDTStateStore, got {type(other).__name__}")
        applied = 0
        for reg in other._registers.values():
            if self.mutate(reg.key, reg.value, reg.timestamp):
                applied += 1
        return applied

    def merge_registers(self, registers: List[LWWRegister]) -> int:
        """Fold an explicit list of registers (e.g. from a wire payload)."""
        applied = 0
        for reg in registers:
            if self.mutate(reg.key, reg.value, reg.timestamp):
                applied += 1
        return applied
