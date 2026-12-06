"""Unit tests for Saleha GGUF SSD-mmap streaming and CPU/VRAM planning."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from saleha.core.platform.ssd_stream import (
    HotExpertCache,
    MmapGGUFStream,
    inspect_gguf_header,
    plan_streaming_execution,
)
from saleha.tools.local_runtime_tool import LocalInferenceInfraTool


def _pack_gguf_kv_str(key: str, value: str) -> bytes:
    kb = key.encode("utf-8")
    vb = value.encode("utf-8")
    return struct.pack("<Q", len(kb)) + kb + struct.pack("<IQ", 8, len(vb)) + vb


def _pack_gguf_kv_u32(key: str, value: int) -> bytes:
    kb = key.encode("utf-8")
    return struct.pack("<Q", len(kb)) + kb + struct.pack("<II", 4, value)


def _write_synthetic_gguf(path: Path, arch: str = "qwen2moe", blocks: int = 48, experts: int = 128, used: int = 8) -> None:
    kvs = [
        _pack_gguf_kv_str("general.architecture", arch),
        _pack_gguf_kv_u32(f"{arch}.block_count", blocks),
        _pack_gguf_kv_u32(f"{arch}.context_length", 32768),
    ]
    if experts > 0:
        kvs.append(_pack_gguf_kv_u32(f"{arch}.expert_count", experts))
        kvs.append(_pack_gguf_kv_u32(f"{arch}.expert_used_count", used))
    header = struct.pack("<4sIQQ", b"GGUF", 3, 0, len(kvs))
    payload = b"\x01\x02\x03\x04" * 256
    path.write_bytes(header + b"".join(kvs) + payload)


def test_inspect_gguf_header_and_cpu_only_moe_plan(tmp_path: Path) -> None:
    gguf_file = tmp_path / "moe_30b.gguf"
    _write_synthetic_gguf(gguf_file, arch="qwen3moe", blocks=48, experts=128, used=8)

    info = inspect_gguf_header(gguf_file)
    assert info.architecture == "qwen3moe"
    assert info.is_moe is True
    assert info.block_count == 48
    assert info.expert_count == 128
    assert info.expert_used_count == 8
    assert info.context_length == 32768

    plan = plan_streaming_execution(gguf_file, cpu_only=True, vram_free_mb=6000, ram_budget_mb=8192)
    assert plan.cpu_only is True
    assert plan.gpu_layers == 0
    assert plan.cpu_ram_layers == 48
    assert plan.ollama_options["num_gpu"] == 0
    assert plan.ollama_options["use_mmap"] is True
    assert "--mmap" in plan.llama_cpp_args
    assert "--cpu-moe" in plan.llama_cpp_args


def test_mmap_gguf_stream_and_lru_eviction(tmp_path: Path) -> None:
    gguf_file = tmp_path / "dense.gguf"
    _write_synthetic_gguf(gguf_file, arch="qwen2", blocks=36, experts=0, used=0)

    with MmapGGUFStream(gguf_file, cache_mb=1) as stream:
        stream.cache = HotExpertCache(capacity_bytes=64)
        s1 = stream.read_slice("blk.0.attn", 0, 32)
        s2 = stream.read_slice("blk.0.attn", 0, 32)  # cache hit
        assert s1 == s2
        assert s1[:4] == b"GGUF"
        stream.read_slice("blk.1.ffn", 32, 32)
        stream.read_slice("blk.2.ffn", 64, 32)  # triggers eviction
        stats = stream.cache.stats()
        assert stats["hits"] == 1
        assert stats["misses"] == 3
        assert stats["evictions"] >= 1


def test_local_runtime_tool_plan_streaming_and_errors(tmp_path: Path) -> None:
    tool = LocalInferenceInfraTool()
    missing = tool.execute(action="plan_streaming", gguf_path=str(tmp_path / "missing.gguf"))
    assert missing.success is False

    bad_file = tmp_path / "bad.gguf"
    bad_file.write_bytes(b"NOT_A_GGUF_HEADER_AT_ALL_123456")
    invalid = tool.execute(action="plan_streaming", gguf_path=str(bad_file))
    assert invalid.success is False

    good_file = tmp_path / "ok.gguf"
    _write_synthetic_gguf(good_file, arch="qwen2", blocks=36, experts=0, used=0)
    ok = tool.execute(action="plan_streaming", gguf_path=str(good_file), cpu_only=True)
    assert ok.success is True
    assert ok.data["cpu_only"] is True
    assert ok.data["gpu_layers"] == 0
    assert ok.data["use_mmap"] is True

    with pytest.raises(FileNotFoundError):
        inspect_gguf_header(tmp_path / "missing.gguf")
