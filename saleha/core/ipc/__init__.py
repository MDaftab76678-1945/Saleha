"""
Saleha Inter-Process Communication (IPC) Subsystem.

High-throughput, ultra-low-latency lock-free IPC primitives backed by native
Rust/C++ engines (SPSC/SPMC ring buffers, shared memory, and fast event buses).
"""

from saleha.core.ipc.native_ring_buffer import (
    NativeRingBuffer,
    RingBufferPacket,
    is_native_ring_buffer_available,
)

__all__ = [
    "NativeRingBuffer",
    "RingBufferPacket",
    "is_native_ring_buffer_available",
]
