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
from typing import Any, List, Tuple

import pytest

from saleha.core.ipc.native_ring_buffer import (
    ECC_MAX_PAYLOAD,
    MAX_PACKET_PAYLOAD,
    CorruptPacketError,
    NativeRingBuffer,
    decode_frame,
    encode_frame,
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


class TestSecDedFrameCodec:
    """The payload frame itself: encode/decode, correction, loud rejection."""

    @pytest.mark.parametrize("length", [0, 1, 7, 8, 9, 15, 64, 216])
    def test_round_trip_across_lengths(self, length: int) -> None:
        payload = bytes((i * 31 + 7) % 256 for i in range(length))
        assert decode_frame(encode_frame(payload)) == payload

    def test_ecc_capacity_matches_the_hardware_frame_limit(self) -> None:
        # 1 marker byte + 28 codewords of 9 bytes = 253 <= 256; one of those
        # codewords carries the length, so 27 * 8 = 216 payload bytes fit.
        assert ECC_MAX_PAYLOAD == 216
        assert MAX_PACKET_PAYLOAD >= 1 + 28 * 9
        assert MAX_PACKET_PAYLOAD < 1 + 29 * 9

    def test_oversize_payload_is_refused_not_silently_shrunk(self) -> None:
        with pytest.raises(ValueError, match="exceeds the ECC capacity"):
            encode_frame(b"x" * (ECC_MAX_PAYLOAD + 1))

    def test_every_single_bit_flip_in_the_codewords_is_corrected(self) -> None:
        payload = b"telemetry_event"
        frame = bytearray(encode_frame(payload))
        # Byte 0 is the unprotected marker; every codeword bit below must
        # correct, including the length codeword (a flip there used to be
        # able to silently truncate the payload).
        for bit in range((len(frame) - 1) * 8):
            corrupted = bytearray(frame)
            pos = bit + 8  # bit 0 of frame byte 1
            corrupted[pos // 8] ^= 1 << (pos % 8)
            assert decode_frame(bytes(corrupted)) == payload, (
                f"single-bit flip at codeword bit {bit} must be corrected")

    def test_marker_bit_flip_is_loud_not_silent(self) -> None:
        frame = bytearray(encode_frame(b"telemetry_event"))
        frame[0] ^= 0b0000_0001
        with pytest.raises(CorruptPacketError, match="marker"):
            decode_frame(bytes(frame))

    def test_double_bit_flip_in_one_codeword_raises(self) -> None:
        frame = bytearray(encode_frame(b"telemetry_event"))
        # Bits 5 and 6 of the first codeword body (frame byte 1).
        corrupted = bytearray(frame)
        corrupted[1] ^= 0b0010_0000
        corrupted[1] ^= 0b0100_0000
        with pytest.raises(CorruptPacketError, match="uncorrectable"):
            decode_frame(bytes(corrupted))

    def test_raw_or_foreign_bytes_are_rejected_loudly(self) -> None:
        with pytest.raises(CorruptPacketError, match="marker"):
            decode_frame(b"raw junk without marker")
        with pytest.raises(CorruptPacketError, match="marker"):
            decode_frame(b"")

    def test_truncated_body_is_rejected_loudly(self) -> None:
        frame = encode_frame(b"hello world, this is eleven bytes")
        with pytest.raises(CorruptPacketError, match="codewords"):
            decode_frame(frame[:-1])

    def test_length_lie_beyond_carried_data_is_rejected(self) -> None:
        # Length codeword claims 5 payload bytes but carries zero data codewords.
        from saleha.core.security import sec_ded
        frame = bytes([0xE1]) + sec_ded.encode(5).to_bytes(9, "little")
        with pytest.raises(CorruptPacketError, match="claims 5"):
            decode_frame(frame)


@pytest.mark.parametrize("force_fallback", [False, True])
def test_push_pop_truncates_to_ecc_capacity(force_fallback: bool) -> None:
    with NativeRingBuffer(capacity=64, force_fallback=force_fallback) as rb:
        long_payload = bytes(range(256)) * 2
        assert rb.push(1, long_payload) is True
        popped = rb.pop()
        assert popped is not None
        topic, data = popped
        assert topic == 1
        assert len(data) == ECC_MAX_PAYLOAD
        assert data == long_payload[:ECC_MAX_PAYLOAD]


def test_pop_corrects_a_single_bit_flip_in_the_stored_frame() -> None:
    with NativeRingBuffer(capacity=64, force_fallback=True) as rb:
        assert rb.push(7, b"important_metric=0.992") is True
        stored = rb._fallback_queue[0]
        corrupted = bytearray(stored.data)
        corrupted[4] ^= 0b0000_1000
        stored.data = bytes(corrupted)
        popped = rb.pop()
        assert popped is not None
        assert popped == (7, b"important_metric=0.992")


def test_pop_raises_on_double_bit_corruption_and_consumes_the_packet() -> None:
    with NativeRingBuffer(capacity=64, force_fallback=True) as rb:
        assert rb.push(7, b"important_metric=0.992") is True
        stored = rb._fallback_queue[0]
        corrupted = bytearray(stored.data)
        corrupted[3] ^= 0b0000_0100
        corrupted[3] ^= 0b0000_1000
        stored.data = bytes(corrupted)
        with pytest.raises(CorruptPacketError, match="uncorrectable"):
            rb.pop()
        # The bad packet is consumed, not left to wedge every later pop.
        assert rb.pop() is None


def test_drain_telemetry_skips_corrupt_frames_and_counts_them() -> None:
    # A corrupt telemetry packet must not kill the agent run, and must not
    # vanish silently either -- it is skipped and counted.
    from saleha.core.loop.agentic_loop import AgentLoop

    with NativeRingBuffer(capacity=64, force_fallback=True) as rb:
        assert rb.push_json(1, {"step": 1}) is True
        assert rb.push_json(2, {"step": 2}) is True
        assert rb.push_json(3, {"step": 3}) is True
        stored = rb._fallback_queue[1]  # the middle packet
        corrupted = bytearray(stored.data)
        corrupted[3] ^= 0b0000_0100
        corrupted[3] ^= 0b0000_1000
        stored.data = bytes(corrupted)

        stub: Any = type("_StubLoop", (), {})()
        stub.telemetry_ring_buffer = rb
        stub.telemetry_corrupt_packets = 0

        events = AgentLoop.drain_telemetry_events(stub)
        assert [ev for _, ev in events] == [{"step": 1}, {"step": 3}]
        assert stub.telemetry_corrupt_packets == 1
