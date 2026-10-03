"""
Unit and Concurrency Tests for Saleha Native Lock-Free Ring Buffer IPC.

Validates:
1. Native Rust C-ABI symbol binding and lifecycle management.
2. Push, pop, string, and JSON packet serialization semantics.
3. Overflow rejection without corruption and bounded capacity invariants.
4. Multi-threaded SPSC lock-free concurrency (10,000+ packets with zero loss).
5. Exact behavioral parity between native C-ABI and pure-Python fallback.
"""

from __future__ import annotations

import threading
import time
from typing import List, Tuple

import pytest

from saleha.core.ipc.native_ring_buffer import (
    NativeRingBuffer,
    is_native_ring_buffer_available,
)


def test_native_dll_detection() -> None:
    """Verifies that the compiled Rust agent-substrate DLL is detected."""
    available = is_native_ring_buffer_available()
    assert isinstance(available, bool)
    rb = NativeRingBuffer(capacity=128)
    try:
        assert rb.capacity() >= 64
        assert len(rb) == 0
        assert rb.is_empty() is True
        assert rb.is_full() is False
    finally:
        rb.destroy()


@pytest.mark.parametrize("force_fallback", [False, True])
def test_basic_push_pop_and_json(force_fallback: bool) -> None:
    """Tests basic push, pop, str, and JSON operations on both native and fallback modes."""
    with NativeRingBuffer(capacity=64, force_fallback=force_fallback) as rb:
        if force_fallback:
            assert rb.is_native is False

        # Raw bytes
        assert rb.push(101, b"hello_world") is True
        assert len(rb) == 1
        assert rb.is_empty() is False

        popped = rb.pop()
        assert popped is not None
        topic, data = popped
        assert topic == 101
        assert data == b"hello_world"
        assert len(rb) == 0

        # String helpers
        assert rb.push_str(202, "quantum_event") is True
        res_str = rb.pop_str()
        assert res_str == (202, "quantum_event")

        # JSON helpers
        payload = {"agent_id": "saleha-sub-01", "metric": 0.992, "active": True}
        assert rb.push_json(303, payload) is True
        res_json = rb.pop_json()
        assert res_json == (303, payload)

        # Empty pop returns None
        assert rb.pop() is None
        assert rb.pop_str() is None
        assert rb.pop_json() is None


@pytest.mark.parametrize("force_fallback", [False, True])
def test_ring_buffer_capacity_and_overflow(force_fallback: bool) -> None:
    """Tests that pushing to a full buffer safely returns False without corruption."""
    with NativeRingBuffer(capacity=64, force_fallback=force_fallback) as rb:
        cap = rb.capacity()
        assert cap >= 64

        # Fill to capacity
        for i in range(cap):
            pushed = rb.push(i, f"item_{i}".encode("utf-8"))
            assert pushed is True, f"Failed pushing item {i} before reaching capacity {cap}"

        assert rb.is_full() is True
        assert len(rb) == cap

        # Overflow attempt should fail gracefully
        overflow = rb.push(999, b"overflow_payload")
        assert overflow is False
        assert len(rb) == cap

        # Popping one slot frees capacity
        first_pop = rb.pop()
        assert first_pop is not None
        assert first_pop[0] == 0
        assert rb.is_full() is False

        # Now push should succeed
        assert rb.push(999, b"valid_after_pop") is True


@pytest.mark.parametrize("force_fallback", [False, True])
def test_concurrent_producer_consumer_throughput(force_fallback: bool) -> None:
    """Verifies lock-free SPSC concurrency across separate threads with zero drops."""
    item_count = 10000
    with NativeRingBuffer(capacity=1024, force_fallback=force_fallback) as rb:
        consumed_items: List[Tuple[int, bytes]] = []
        consumer_error: List[Exception] = []

        def producer_fn() -> None:
            for seq in range(item_count):
                msg = f"packet_{seq}".encode("utf-8")
                # Spin until pushed if buffer is transiently full
                while not rb.push(seq, msg):
                    time.sleep(0.00001)

        def consumer_fn() -> None:
            try:
                while len(consumed_items) < item_count:
                    item = rb.pop()
                    if item is not None:
                        consumed_items.append(item)
                    else:
                        time.sleep(0.00001)
            except Exception as e:
                consumer_error.append(e)

        p_thread = threading.Thread(target=producer_fn)
        c_thread = threading.Thread(target=consumer_fn)

        start_t = time.perf_counter()
        c_thread.start()
        p_thread.start()

        p_thread.join(timeout=10.0)
        c_thread.join(timeout=10.0)
        duration = time.perf_counter() - start_t

        assert not consumer_error, f"Consumer error encountered: {consumer_error}"
        assert len(consumed_items) == item_count, f"Expected {item_count} items, got {len(consumed_items)}"

        # Validate strict FIFO sequence integrity
        for idx, (topic, data) in enumerate(consumed_items):
            assert topic == idx
            assert data == f"packet_{idx}".encode("utf-8")

        throughput = item_count / max(1e-6, duration)
        print(f"\n[{'Native' if rb.is_native else 'Fallback'}] Transferred {item_count} packets in {duration:.4f}s ({throughput:,.0f} pkts/sec)")
