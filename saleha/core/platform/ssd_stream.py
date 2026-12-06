"""Saleha zero-copy GGUF mmap streaming and CPU/VRAM layer planner.

Enables models larger than local VRAM (7B Dense or 30B+ MoE) to run on any
laptop -- including CPU-only machines with zero GPU -- by parsing GGUF
metadata, memory-mapping weights directly from NVMe/SSD via ``mmap``,
managing a bounded LRU hot-block/expert cache in RAM, and computing exact
offload arguments for Ollama and llama.cpp.
"""

from __future__ import annotations

import mmap
import os
import struct
from collections import OrderedDict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, BinaryIO, Dict, Optional, Tuple

_GGUF_MAGIC = b"GGUF"

# GGUF metadata value type codes (ggml GGUF v2/v3 specification)
_SCALAR_STRUCT: Dict[int, str] = {
    0: "<B",   # UINT8
    1: "<b",   # INT8
    2: "<H",   # UINT16
    3: "<h",   # INT16
    4: "<I",   # UINT32
    5: "<i",   # INT32
    6: "<f",   # FLOAT32
    7: "<?",   # BOOL
    10: "<Q",  # UINT64
    11: "<q",  # INT64
    12: "<d",  # FLOAT64
}


@dataclass(frozen=True)
class GGUFHeaderInfo:
    """Metadata parsed from a GGUF file header via mmap."""

    path: str
    file_size_bytes: int
    version: int
    tensor_count: int
    kv_count: int
    architecture: str
    block_count: int
    expert_count: int
    expert_used_count: int
    context_length: int

    @property
    def is_moe(self) -> bool:
        return self.expert_count > 0

    @property
    def file_size_mb(self) -> float:
        return round(self.file_size_bytes / (1024 * 1024), 2)


@dataclass(frozen=True)
class StreamingLaunchPlan:
    """Hardware-aware execution plan for GPU-hybrid or CPU-only SSD streaming."""

    model_path: str
    model_size_mb: float
    architecture: str
    is_moe: bool
    block_count: int
    expert_count: int
    expert_used_count: int
    cpu_only: bool
    vram_free_mb: int
    ram_budget_mb: int
    gpu_layers: int
    cpu_ram_layers: int
    cpu_threads: int
    use_mmap: bool
    ollama_options: Dict[str, Any]
    llama_cpp_args: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["llama_cpp_args"] = list(self.llama_cpp_args)
        return data


def _read_gguf_string(buf: mmap.mmap, offset: int) -> Tuple[str, int]:
    if offset + 8 > len(buf):
        raise ValueError("Truncated GGUF string length")
    (length,) = struct.unpack_from("<Q", buf, offset)
    offset += 8
    if length > len(buf) - offset:
        raise ValueError("Truncated GGUF string payload")
    raw = buf[offset:offset + length]
    return raw.decode("utf-8", errors="replace"), offset + length


def _skip_or_read_value(buf: mmap.mmap, offset: int, val_type: int, keep_value: bool) -> Tuple[Any, int]:
    if val_type in _SCALAR_STRUCT:
        fmt = _SCALAR_STRUCT[val_type]
        sz = struct.calcsize(fmt)
        if offset + sz > len(buf):
            raise ValueError("Truncated GGUF scalar value")
        val = struct.unpack_from(fmt, buf, offset)[0] if keep_value else None
        return val, offset + sz

    if val_type == 8:  # STRING
        if keep_value:
            return _read_gguf_string(buf, offset)
        if offset + 8 > len(buf):
            raise ValueError("Truncated GGUF string header")
        (length,) = struct.unpack_from("<Q", buf, offset)
        end = offset + 8 + length
        if end > len(buf):
            raise ValueError("Truncated GGUF string body")
        return None, end

    if val_type == 9:  # ARRAY (never materialize huge tokenizer arrays)
        if offset + 12 > len(buf):
            raise ValueError("Truncated GGUF array header")
        elem_type, count = struct.unpack_from("<IQ", buf, offset)
        cur = offset + 12
        if elem_type in _SCALAR_STRUCT:
            step = struct.calcsize(_SCALAR_STRUCT[elem_type])
            end = cur + count * step
            if end > len(buf):
                raise ValueError("Truncated GGUF fixed array")
            return None, end
        for _ in range(count):
            _, cur = _skip_or_read_value(buf, cur, elem_type, keep_value=False)
        return None, cur

    raise ValueError(f"Unsupported GGUF value type: {val_type}")


def inspect_gguf_header(gguf_path: str | Path) -> GGUFHeaderInfo:
    """Inspect a GGUF file header using OS mmap without loading tensors into RAM."""
    path = Path(gguf_path)
    if not path.is_file():
        raise FileNotFoundError(f"GGUF file not found: {path}")

    size = path.stat().st_size
    if size < 24:
        raise ValueError(f"GGUF file too small ({size} bytes): {path}")

    wanted_suffixes = (
        ".block_count",
        ".expert_count",
        ".expert_used_count",
        ".context_length",
    )
    kv: Dict[str, Any] = {}

    with open(path, "rb") as fh:
        with mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            magic, version, tensor_count, kv_count = struct.unpack_from("<4sIQQ", mm, 0)
            if magic != _GGUF_MAGIC:
                raise ValueError(f"Not a valid GGUF file (bad magic {magic!r}): {path}")
            if version < 2 or version > 3:
                raise ValueError(f"Unsupported GGUF version {version}: {path}")

            offset = 24
            for _ in range(kv_count):
                key, offset = _read_gguf_string(mm, offset)
                if offset + 4 > len(mm):
                    raise ValueError("Truncated GGUF value type")
                (val_type,) = struct.unpack_from("<I", mm, offset)
                offset += 4
                keep = key == "general.architecture" or key.endswith(wanted_suffixes)
                val, offset = _skip_or_read_value(mm, offset, val_type, keep_value=keep)
                if keep and val is not None:
                    kv[key] = val

    arch = str(kv.get("general.architecture", "unknown"))
    return GGUFHeaderInfo(
        path=str(path),
        file_size_bytes=size,
        version=version,
        tensor_count=tensor_count,
        kv_count=kv_count,
        architecture=arch,
        block_count=int(kv.get(f"{arch}.block_count", kv.get("llama.block_count", 0)) or 0),
        expert_count=int(kv.get(f"{arch}.expert_count", 0) or 0),
        expert_used_count=int(kv.get(f"{arch}.expert_used_count", 0) or 0),
        context_length=int(kv.get(f"{arch}.context_length", 0) or 0),
    )


class HotExpertCache:
    """Bounded LRU cache for hot MoE experts or transformer blocks streamed from SSD."""

    def __init__(self, capacity_bytes: int = 256 * 1024 * 1024) -> None:
        if capacity_bytes <= 0:
            raise ValueError("capacity_bytes must be positive")
        self.capacity_bytes = int(capacity_bytes)
        self._items: OrderedDict[str, bytes] = OrderedDict()
        self.used_bytes = 0
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.bytes_streamed = 0

    def get_or_stream(self, key: str, mm: mmap.mmap, offset: int, length: int) -> bytes:
        """Return cached slice or fault it in from SSD via mmap and track telemetry."""
        cached = self._items.get(key)
        if cached is not None:
            self._items.move_to_end(key)
            self.hits += 1
            return cached

        if offset < 0 or length < 0 or offset + length > len(mm):
            raise ValueError(f"Slice ({offset}, {length}) out of bounds for mmap size {len(mm)}")

        self.misses += 1
        data = mm[offset:offset + length]
        self.bytes_streamed += len(data)

        if len(data) <= self.capacity_bytes:
            while self.used_bytes + len(data) > self.capacity_bytes and self._items:
                _, evicted = self._items.popitem(last=False)
                self.used_bytes -= len(evicted)
                self.evictions += 1
            self._items[key] = data
            self.used_bytes += len(data)

        return data

    def stats(self) -> Dict[str, Any]:
        total = self.hits + self.misses
        hit_rate = round((self.hits / total) * 100.0, 2) if total else 0.0
        return {
            "capacity_bytes": self.capacity_bytes,
            "used_bytes": self.used_bytes,
            "cached_entries": len(self._items),
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "bytes_streamed": self.bytes_streamed,
            "hit_rate_pct": hit_rate,
        }


class MmapGGUFStream:
    """Context-managed zero-copy SSD reader backed by HotExpertCache."""

    def __init__(self, gguf_path: str | Path, cache_mb: int = 256) -> None:
        self.path = Path(gguf_path)
        self.cache = HotExpertCache(capacity_bytes=max(1, cache_mb) * 1024 * 1024)
        self._fh: Optional[BinaryIO] = None
        self._mm: Optional[mmap.mmap] = None

    def __enter__(self) -> "MmapGGUFStream":
        if not self.path.is_file():
            raise FileNotFoundError(f"GGUF file not found: {self.path}")
        self._fh = open(self.path, "rb")
        self._mm = mmap.mmap(self._fh.fileno(), 0, access=mmap.ACCESS_READ)
        return self

    def __exit__(self, *_args: object) -> None:
        if self._mm is not None:
            self._mm.close()
            self._mm = None
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def read_slice(self, key: str, offset: int, length: int) -> bytes:
        if self._mm is None:
            raise RuntimeError("MmapGGUFStream must be entered as a context manager")
        return self.cache.get_or_stream(key, self._mm, offset, length)


def _detect_system_ram_mb() -> int:
    """Return total physical RAM in MiB cleanly on Windows and POSIX."""
    if os.name == "nt":
        try:
            import ctypes

            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return int(stat.ullAvailPhys // (1024 * 1024))
        except Exception:
            pass
    elif hasattr(os, "sysconf"):
        try:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            return int((pages * page_size) // (1024 * 1024))
        except (ValueError, OSError):
            pass
    return 4096


def plan_streaming_execution(
    gguf_path: str | Path,
    cpu_only: bool = False,
    vram_free_mb: Optional[int] = None,
    ram_budget_mb: Optional[int] = None,
) -> StreamingLaunchPlan:
    """Compute a concrete GPU-hybrid or CPU-only NVMe-mmap streaming launch plan."""
    header = inspect_gguf_header(gguf_path)

    detected_vram = 0
    if not cpu_only:
        if vram_free_mb is not None:
            detected_vram = max(0, int(vram_free_mb))
        else:
            from saleha.core.platform.local_backends import probe_gpu_vram

            gpu_info = probe_gpu_vram()
            if gpu_info.get("available") and gpu_info.get("gpus"):
                first = str(gpu_info["gpus"][0])
                parts = [p.strip() for p in first.split(",")]
                if len(parts) >= 3 and "MiB" in parts[2]:
                    try:
                        detected_vram = max(0, int(float(parts[2].replace("MiB", "").strip())))
                    except ValueError:
                        detected_vram = 0

    eff_cpu_only = cpu_only or detected_vram <= 0
    eff_ram_mb = int(ram_budget_mb) if ram_budget_mb is not None else max(1024, int(_detect_system_ram_mb() * 0.65))
    blocks = max(1, header.block_count)
    mb_per_layer = max(1.0, header.file_size_mb / blocks)

    if eff_cpu_only:
        gpu_layers = 0
    else:
        # Reserve 512 MiB for display/KV-cache so laptops do not OOM
        usable_vram = max(0, detected_vram - 512)
        gpu_layers = min(blocks, int(usable_vram // mb_per_layer))

    cpu_ram_layers = max(0, blocks - gpu_layers)
    total_cores = os.cpu_count() or 4
    cpu_threads = max(2, total_cores // 2 if total_cores >= 4 else total_cores)

    ollama_options: Dict[str, Any] = {
        "num_gpu": gpu_layers,
        "use_mmap": True,
        "num_thread": cpu_threads,
        "num_ctx": 4096,
    }
    llama_args = [
        "-m", str(header.path),
        "-ngl", str(gpu_layers),
        "-t", str(cpu_threads),
        "--ctx-size", "4096",
        "--mmap",
    ]
    if header.is_moe and eff_cpu_only:
        llama_args.append("--cpu-moe")

    return StreamingLaunchPlan(
        model_path=header.path,
        model_size_mb=header.file_size_mb,
        architecture=header.architecture,
        is_moe=header.is_moe,
        block_count=header.block_count,
        expert_count=header.expert_count,
        expert_used_count=header.expert_used_count,
        cpu_only=eff_cpu_only,
        vram_free_mb=detected_vram,
        ram_budget_mb=eff_ram_mb,
        gpu_layers=gpu_layers,
        cpu_ram_layers=cpu_ram_layers,
        cpu_threads=cpu_threads,
        use_mmap=True,
        ollama_options=ollama_options,
        llama_cpp_args=tuple(llama_args),
    )
