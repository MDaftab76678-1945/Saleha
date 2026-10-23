"""
Saleha Inter-Process Communication (IPC) Subsystem.

High-throughput, ultra-low-latency lock-free IPC primitives backed by native
Rust/C++ engines (SPSC/SPMC ring buffers, shared memory, and fast event buses).
"""

from saleha.core.ipc.native_ring_buffer import (
    ECC_MAX_PAYLOAD,
    CorruptPacketError,
    NativeRingBuffer,
    RingBufferPacket,
    decode_frame,
    encode_frame,
    is_native_ring_buffer_available,
)

__all__ = [
    "CorruptPacketError",
    "ECC_MAX_PAYLOAD",
    "NativeRingBuffer",
    "RingBufferPacket",
    "decode_frame",
    "encode_frame",
    "is_native_ring_buffer_available",
]
