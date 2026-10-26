# `saleha/core/ipc`

High-throughput shared-memory IPC ring buffers and cross-process message passing.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `native_ring_buffer.py`
Saleha Lock-Free Ring Buffer IPC Bridge.

- **Classes**: `CorruptPacketError`, `RingBufferPacket`, `NativeRingBuffer`
- **Key Functions**: `encode_frame()`, `decode_frame()`, `get_native_ipc_dll()`, `is_native_ring_buffer_available()`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.ipc` and registered in the centralized lazy loader `saleha/core/__init__.py`.
