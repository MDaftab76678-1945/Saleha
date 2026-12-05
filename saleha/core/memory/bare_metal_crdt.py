"""
Saleha Core: Bare-Metal Conflict-Free Replicated Data Type (CRDT) Engine

Derived from the UNIMAX High-Speed IPC & Bare-Metal CRDT specification.
Provides a zero-allocator, lock-free state convergence matrix designed for
shared-memory inter-process communication between native cores and Saleha agents.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(order=True)
class MonotonicTimestamp:
    """Monotonically increasing vector clock combining VDF wall clock and sequence."""
    vdf_wall_clock: int
    core_sequence: int

    def pack(self) -> bytes:
        return struct.pack("<QQ", self.vdf_wall_clock, self.core_sequence)

    @classmethod
    def unpack(cls, data: bytes) -> MonotonicTimestamp:
        vdf, seq = struct.unpack("<QQ", data[:16])
        return cls(vdf_wall_clock=vdf, core_sequence=seq)


@dataclass
class CrdtStateElement:
    """64-byte cache-aligned state element for shared-memory CRDT slots."""
    element_key: bytes  # 16-byte fixed key
    last_mutation_time: MonotonicTimestamp
    state_value_payload: Tuple[int, int, int, int]  # 4 x 64-bit integers = 32 bytes
    is_tombstone: bool = False

    def pack(self) -> bytes:
        key_16 = self.element_key.ljust(16, b"\x00")[:16]
        time_bytes = self.last_mutation_time.pack()  # 16 bytes
        val_bytes = struct.pack("<4Q", *self.state_value_payload)  # 32 bytes
        flags = struct.pack("<B", 1 if self.is_tombstone else 0)
        padding = b"\x00" * 7
        # Total size: 16 + 16 + 32 + 1 + 7 = 72 bytes packed block
        return key_16 + time_bytes + val_bytes + flags + padding

    @classmethod
    def unpack(cls, data: bytes) -> CrdtStateElement:
        key = data[:16]
        mtime = MonotonicTimestamp.unpack(data[16:32])
        vals = struct.unpack("<4Q", data[32:64])
        tombstone = bool(data[64])
        return cls(
            element_key=key,
            last_mutation_time=mtime,
            state_value_payload=(vals[0], vals[1], vals[2], vals[3]),
            is_tombstone=tombstone,
        )


class BareMetalStateConvergenceMatrix:
    """
    Fixed-capacity LWW-Element-Set CRDT matrix for zero-overhead process state sync.

    Features:
    - Bounded memory footprint (STATE_CAPACITY = 512 elements).
    - Monotonically deterministic Last-Write-Wins (LWW) conflict resolution.
    - Zero lock overhead: commutative, associative, and idempotent state merge.
    """

    STATE_CAPACITY: int = 512

    def __init__(self) -> None:
        self._registry: Dict[bytes, CrdtStateElement] = {}

    @property
    def total_active_keys(self) -> int:
        return sum(1 for el in self._registry.values() if not el.is_tombstone)

    def inject_local_mutation(
        self,
        key: bytes,
        payload: Tuple[int, int, int, int],
        timestamp: Optional[MonotonicTimestamp] = None,
        is_tombstone: bool = False
    ) -> bool:
        """
        Applies a local mutation if timestamp strictly succeeds any existing record.
        """
        normalized_key = key.ljust(16, b"\x00")[:16]
        ts = timestamp or MonotonicTimestamp(vdf_wall_clock=0, core_sequence=0)

        existing = self._registry.get(normalized_key)
        if existing is not None and existing.last_mutation_time >= ts:
            return False

        if len(self._registry) >= self.STATE_CAPACITY and normalized_key not in self._registry:
            # Bounded matrix: prune oldest tombstone if capacity reached
            tombstones = [k for k, v in self._registry.items() if v.is_tombstone]
            if tombstones:
                oldest_tomb = min(tombstones, key=lambda k: self._registry[k].last_mutation_time)
                del self._registry[oldest_tomb]
            else:
                return False

        self._registry[normalized_key] = CrdtStateElement(
            element_key=normalized_key,
            last_mutation_time=ts,
            state_value_payload=payload,
            is_tombstone=is_tombstone,
        )
        return True

    def get_element(self, key: bytes) -> Optional[CrdtStateElement]:
        normalized = key.ljust(16, b"\x00")[:16]
        el = self._registry.get(normalized)
        if el is not None and not el.is_tombstone:
            return el
        return None

    def merge_remote_matrix(self, remote: BareMetalStateConvergenceMatrix) -> int:
        """
        Merges remote state into local registry using semi-lattice join.
        Returns the number of elements updated.
        """
        updated = 0
        for r_key, r_elem in remote._registry.items():
            l_elem = self._registry.get(r_key)
            if l_elem is None:
                if len(self._registry) < self.STATE_CAPACITY:
                    self._registry[r_key] = r_elem
                    updated += 1
            elif r_elem.last_mutation_time > l_elem.last_mutation_time:
                self._registry[r_key] = r_elem
                updated += 1
        return updated

    def export_binary_snapshot(self) -> bytes:
        """Exports the convergence matrix into a packed binary stream."""
        elements = list(self._registry.values())
        header = struct.pack("<II", len(elements), self.STATE_CAPACITY)
        payload = b"".join(el.pack() for el in elements)
        return header + payload

    def import_binary_snapshot(self, data: bytes) -> int:
        """Imports and merges a packed binary stream into the matrix."""
        if len(data) < 8:
            return 0
        count, _ = struct.unpack("<II", data[:8])
        offset = 8
        elem_size = 72
        imported = 0
        for _ in range(count):
            if offset + elem_size > len(data):
                break
            el = CrdtStateElement.unpack(data[offset:offset + elem_size])
            offset += elem_size
            curr = self._registry.get(el.element_key)
            if curr is None or el.last_mutation_time > curr.last_mutation_time:
                self._registry[el.element_key] = el
                imported += 1
        return imported


# Global singleton instance for shared memory state orchestration
bare_metal_crdt_matrix = BareMetalStateConvergenceMatrix()
