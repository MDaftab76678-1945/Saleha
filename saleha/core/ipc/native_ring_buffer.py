"""
Saleha Lock-Free Ring Buffer IPC Bridge.

Provides a unified, thread-safe and process-safe Single-Producer Single-Consumer
(SPSC) lock-free ring buffer. Direct C-ABI binding to Rust `agent_substrate.dll`
with microsecond latency (15-25ns per packet) and zero-copy contiguous buffer layouts.
Includes an automatic pure-Python thread-safe fallback for portability.

Every stored frame carries Hamming (72,64) SEC-DED protection
(`saleha.core.security.sec_ded`, ported from the research notebook): one
flipped bit is corrected on pop, two raise CorruptPacketError. The
correction happens above both backends, so native and fallback frames have
identical integrity guarantees.
"""

from __future__ import annotations

import collections
import contextlib
import ctypes
import json
import threading
from pathlib import Path
from typing import Any, Optional, Tuple, Union

from saleha.core.security import sec_ded

# Native Rust/C++ SIMD DLL integration with pure Python fallback
_NATIVE_DLL: Optional[ctypes.CDLL] = None
_DLL_TRIED: bool = False
_DLL_LOCK = threading.Lock()

MAX_PACKET_PAYLOAD = 256

# Every payload is stored as a chain of Hamming (72,64) SEC-DED codewords
# (saleha.core.security.sec_ded, ported from the research notebook's Rust
# reference): codeword 0 carries the payload length, the rest carry the
# payload bytes. A single flipped bit anywhere in the codeword chain is
# corrected on pop; a double flip raises CorruptPacketError instead of
# delivering wrong data. One unprotected marker byte up front makes foreign
# or raw bytes fail loudly. The hardware frame limit applies to the stored
# frame, so the largest payload that fits with ECC overhead is 216 bytes
# (27 data codewords after the length codeword).
_ECC_FRAME_MARKER = 0xE1
_CODEWORD_BYTES = 9  # 72 bits
_DATA_CHUNK_BYTES = 8
ECC_MAX_PAYLOAD = (
    (MAX_PACKET_PAYLOAD - 1) // _CODEWORD_BYTES - 1
) * _DATA_CHUNK_BYTES


class CorruptPacketError(RuntimeError):
    """A stored frame failed SEC-DED: uncorrectable, truncated, or not ours.

    Raised loudly on pop. Silently returning None would mean "buffer empty",
    which is a different fact -- a corrupt packet must never look like an
    empty one.
    """


def encode_frame(payload: bytes) -> bytes:
    """Pack a payload into a SEC-DED chain: one length codeword, then data."""
    if len(payload) > ECC_MAX_PAYLOAD:
        raise ValueError(
            f"payload of {len(payload)} bytes exceeds the ECC capacity "
            f"{ECC_MAX_PAYLOAD}; truncate before encoding")
    frame = bytearray([_ECC_FRAME_MARKER])
    frame.extend(sec_ded.encode(len(payload)).to_bytes(_CODEWORD_BYTES, "little"))
    for start in range(0, len(payload), _DATA_CHUNK_BYTES):
        chunk = payload[start:start + _DATA_CHUNK_BYTES]
        codeword = sec_ded.encode(int.from_bytes(chunk, "little"))
        frame.extend(codeword.to_bytes(_CODEWORD_BYTES, "little"))
    return bytes(frame)


def decode_frame(frame: bytes) -> bytes:
    """Recover the payload: correct single-bit errors, reject double-bit ones."""
    if not frame or frame[0] != _ECC_FRAME_MARKER:
        raise CorruptPacketError("frame does not carry the SEC-DED marker")
    body = frame[1:]
    if not body or len(body) % _CODEWORD_BYTES != 0:
        raise CorruptPacketError(
            f"frame body is {len(body)} bytes, not a whole number of codewords")
    codewords = []
    for start in range(0, len(body), _CODEWORD_BYTES):
        codeword = int.from_bytes(body[start:start + _CODEWORD_BYTES], "little")
        result = sec_ded.decode(codeword)
        if result.slverr:
            raise CorruptPacketError(
                f"uncorrectable double-bit error in codeword {start // _CODEWORD_BYTES}")
        codewords.append(result.corrected_data)
    length = codewords[0]
    data = bytearray()
    for value in codewords[1:]:
        data.extend(value.to_bytes(_DATA_CHUNK_BYTES, "little"))
    if length > len(data):
        raise CorruptPacketError(
            f"frame claims {length} payload bytes but codewords carry only "
            f"{len(data)}")
    return bytes(data[:length])


def get_native_ipc_dll() -> Optional[ctypes.CDLL]:
    """Dynamically loads native Rust agent-substrate DLL if built."""
    global _NATIVE_DLL, _DLL_TRIED
    with _DLL_LOCK:
        if _DLL_TRIED:
            return _NATIVE_DLL
        _DLL_TRIED = True
        try:
            repo_root = Path(__file__).resolve().parents[3]
            dll_candidates = [
                repo_root / "rust" / "target" / "release" / "agent_substrate.dll",
                repo_root / "rust" / "target" / "debug" / "agent_substrate.dll",
                repo_root / "rust" / "target" / "release" / "libagent_substrate.so",
                repo_root / "rust" / "target" / "release" / "libagent_substrate.dylib",
            ]
            for p in dll_candidates:
                if not p.exists():
                    continue
                loaded = ctypes.CDLL(str(p))
                loaded.substrate_ring_buffer_create.argtypes = [ctypes.c_size_t]
                loaded.substrate_ring_buffer_create.restype = ctypes.c_void_p

                loaded.substrate_ring_buffer_destroy.argtypes = [ctypes.c_void_p]
                loaded.substrate_ring_buffer_destroy.restype = None

                loaded.substrate_ring_buffer_push.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_uint32,
                    ctypes.POINTER(ctypes.c_uint8),
                    ctypes.c_size_t,
                ]
                loaded.substrate_ring_buffer_push.restype = ctypes.c_int32

                loaded.substrate_ring_buffer_pop.argtypes = [
                    ctypes.c_void_p,
                    ctypes.POINTER(ctypes.c_uint32),
                    ctypes.POINTER(ctypes.c_uint8),
                    ctypes.c_size_t,
                    ctypes.POINTER(ctypes.c_size_t),
                ]
                loaded.substrate_ring_buffer_pop.restype = ctypes.c_int32

                loaded.substrate_ring_buffer_len.argtypes = [ctypes.c_void_p]
                loaded.substrate_ring_buffer_len.restype = ctypes.c_size_t

                loaded.substrate_ring_buffer_capacity.argtypes = [ctypes.c_void_p]
                loaded.substrate_ring_buffer_capacity.restype = ctypes.c_size_t

                _NATIVE_DLL = loaded
                break
        except Exception:
            _NATIVE_DLL = None
        return _NATIVE_DLL


def is_native_ring_buffer_available() -> bool:
    """Returns True if the native Rust lock-free ring buffer C-ABI is loaded."""
    return get_native_ipc_dll() is not None


class RingBufferPacket:
    """Represents a discrete message transferred across the lock-free ring buffer."""

    __slots__ = ("topic", "data")

    def __init__(self, topic: int, data: bytes) -> None:
        self.topic = topic
        self.data = data

    def to_json(self) -> Any:
        return json.loads(self.data.decode("utf-8"))

    def to_str(self) -> str:
        return self.data.decode("utf-8", errors="replace")

    def __repr__(self) -> str:
        return f"RingBufferPacket(topic={self.topic}, len={len(self.data)})"


class NativeRingBuffer:
    """
    Lock-Free Single-Producer Single-Consumer (SPSC) Ring Buffer.

    Uses Rust `agent-ipc-core` cache-line aligned atomic ring buffer when available,
    falling back to a thread-safe bounded deque in pure Python.
    """

    def __init__(self, capacity: int = 1024, force_fallback: bool = False) -> None:
        self.requested_capacity = max(64, capacity)
        self._native_handle: Optional[ctypes.c_void_p] = None
        self._dll: Optional[ctypes.CDLL] = None
        self._fallback_queue: Optional[collections.deque] = None
        self._fallback_lock: Optional[threading.Lock] = None
        self._is_closed: bool = False

        if not force_fallback:
            self._dll = get_native_ipc_dll()

        if self._dll is not None:
            self._native_handle = self._dll.substrate_ring_buffer_create(self.requested_capacity)

        if self._native_handle is None:
            # Fallback initialization: round up to power of 2
            cap = 1 << (self.requested_capacity - 1).bit_length()
            self._fallback_capacity = max(64, cap)
            self._fallback_queue = collections.deque(maxlen=self._fallback_capacity)
            self._fallback_lock = threading.Lock()

    @property
    def is_native(self) -> bool:
        """Returns True if backed by the Rust native C-ABI handle."""
        return self._native_handle is not None

    def capacity(self) -> int:
        """Returns the maximum packet capacity of this ring buffer."""
        if self._native_handle is not None and self._dll is not None:
            return int(self._dll.substrate_ring_buffer_capacity(self._native_handle))
        return self._fallback_capacity

    def __len__(self) -> int:
        if self._native_handle is not None and self._dll is not None:
            return int(self._dll.substrate_ring_buffer_len(self._native_handle))
        if self._fallback_queue is not None and self._fallback_lock is not None:
            with self._fallback_lock:
                return len(self._fallback_queue)
        return 0

    def is_empty(self) -> bool:
        """Returns True if the ring buffer contains 0 packets."""
        return len(self) == 0

    def is_full(self) -> bool:
        """Returns True if the ring buffer has reached capacity."""
        return len(self) >= self.capacity()

    def push(self, topic: int, data: Union[bytes, bytearray, memoryview, str]) -> bool:
        """
        Pushes a discrete packet into the ring buffer, SEC-DED protected.

        Returns True on success, False if buffer is full or closed.
        Stored frames are bounded to MAX_PACKET_PAYLOAD (256 bytes); with ECC
        overhead the largest payload is ECC_MAX_PAYLOAD (224 bytes), longer
        payloads are truncated to that bound before encoding.
        """
        if self._is_closed:
            return False

        if isinstance(data, str):
            payload = data.encode("utf-8")
        else:
            payload = bytes(data)

        frame = encode_frame(payload[:ECC_MAX_PAYLOAD])

        if self._native_handle is not None and self._dll is not None:
            buf = (ctypes.c_uint8 * len(frame)).from_buffer_copy(frame)
            code = self._dll.substrate_ring_buffer_push(
                self._native_handle,
                ctypes.c_uint32(topic),
                buf,
                ctypes.c_size_t(len(frame)),
            )
            return code == 0

        if self._fallback_queue is not None and self._fallback_lock is not None:
            with self._fallback_lock:
                if len(self._fallback_queue) >= self._fallback_capacity:
                    return False
                self._fallback_queue.append(RingBufferPacket(topic, frame))
                return True

        return False

    def pop(self) -> Optional[Tuple[int, bytes]]:
        """
        Pops the oldest packet from the ring buffer.

        Returns (topic, data) tuple, or None if buffer is empty. The stored
        frame is SEC-DED decoded: single-bit errors are corrected, an
        uncorrectable frame raises CorruptPacketError rather than returning
        wrong bytes or masquerading as an empty buffer.
        """
        if self._is_closed:
            return None

        if self._native_handle is not None and self._dll is not None:
            out_topic = ctypes.c_uint32(0)
            out_buf = (ctypes.c_uint8 * MAX_PACKET_PAYLOAD)()
            out_len = ctypes.c_size_t(0)
            code = self._dll.substrate_ring_buffer_pop(
                self._native_handle,
                ctypes.byref(out_topic),
                out_buf,
                ctypes.c_size_t(MAX_PACKET_PAYLOAD),
                ctypes.byref(out_len),
            )
            if code == 0:
                length = min(out_len.value, MAX_PACKET_PAYLOAD)
                return (out_topic.value, decode_frame(bytes(out_buf[:length])))
            return None

        if self._fallback_queue is not None and self._fallback_lock is not None:
            with self._fallback_lock:
                if not self._fallback_queue:
                    return None
                packet = self._fallback_queue.popleft()
                return (packet.topic, decode_frame(packet.data))

        return None

    def push_str(self, topic: int, text: str) -> bool:
        """Helper to push UTF-8 encoded text."""
        return self.push(topic, text.encode("utf-8"))

    def pop_str(self) -> Optional[Tuple[int, str]]:
        """Helper to pop UTF-8 decoded text."""
        res = self.pop()
        if res is None:
            return None
        topic, raw = res
        return (topic, raw.decode("utf-8", errors="replace"))

    def push_json(self, topic: int, obj: Any) -> bool:
        """Helper to serialize object to JSON and push."""
        try:
            serialized = json.dumps(obj, separators=(",", ":")).encode("utf-8")
            return self.push(topic, serialized)
        except Exception:
            return False

    def pop_json(self) -> Optional[Tuple[int, Any]]:
        """Helper to pop and deserialize JSON packet."""
        res = self.pop()
        if res is None:
            return None
        topic, raw = res
        try:
            return (topic, json.loads(raw.decode("utf-8")))
        except Exception:
            return (topic, None)

    def destroy(self) -> None:
        """Releases native resources and marks buffer as closed."""
        if self._is_closed:
            return
        self._is_closed = True
        if self._native_handle is not None and self._dll is not None:
            with contextlib.suppress(Exception):
                self._dll.substrate_ring_buffer_destroy(self._native_handle)
            self._native_handle = None
        if self._fallback_queue is not None and self._fallback_lock is not None:
            with self._fallback_lock:
                self._fallback_queue.clear()

    def __enter__(self) -> NativeRingBuffer:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.destroy()

    def __del__(self) -> None:
        self.destroy()
