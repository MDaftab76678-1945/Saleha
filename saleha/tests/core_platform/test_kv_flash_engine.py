from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from saleha.agents.base_agent import BaseAgent
from saleha.core.platform.kv_flash_engine import (
    PAGE_SIZE_BYTES,
    LatentKVCompressor,
    MFlashKVPageStore,
    QuantizedKVCache,
    RadixPrefixCache,
    recommend_ollama_flash_profile,
)
from saleha.core.platform.local_backends import discover_local_runtimes
from saleha.core.platform.model_provider import ProviderResponse


def test_quantized_kv_int8_and_int4_fidelity() -> None:
    rng = np.random.default_rng(42)
    kv = rng.normal(0.0, 1.0, size=(32, 128)).astype(np.float32)

    rep8 = QuantizedKVCache.fidelity_report(kv, bits=8, group_size=32)
    assert rep8["compression_ratio"] >= 1.7
    assert rep8["cosine_similarity"] >= 0.999

    rep4 = QuantizedKVCache.fidelity_report(kv, bits=4, group_size=32)
    assert rep4["compression_ratio"] >= 3.0
    assert rep4["cosine_similarity"] >= 0.96


def test_latent_kv_mla_compression() -> None:
    rng = np.random.default_rng(7)
    basis = rng.normal(0.0, 1.0, size=(64, 16)).astype(np.float32)
    proj_k = rng.normal(0.0, 1.0, size=(16, 128)).astype(np.float32)
    proj_v = rng.normal(0.0, 1.0, size=(16, 128)).astype(np.float32)
    k = basis @ proj_k
    v = basis @ proj_v

    state = LatentKVCompressor.compress(k, v, latent_dim=16)
    k_hat, v_hat = LatentKVCompressor.reconstruct(state)

    assert state.sequence_compression_ratio >= 10.0
    assert np.allclose(k, k_hat, atol=0.1)
    assert np.allclose(v, v_hat, atol=0.1)


def test_radix_prefix_cache_hits_and_lru_eviction() -> None:
    cache = RadixPrefixCache(block_tokens=4, capacity_blocks=8)
    sys_prefix = list(range(100, 116))  # 4 blocks of 4 tokens
    turn1 = sys_prefix + [1, 2, 3, 4]
    cache.insert(turn1)

    turn2 = sys_prefix + [9, 10, 11, 12]
    match = cache.match_prefix(turn2)
    assert match["matched_blocks"] == 4
    assert match["total_blocks"] == 5
    assert match["hit_ratio"] == pytest.approx(0.8)

    # Insert another unrelated prompt and verify bounded capacity does not crash
    cache.insert(list(range(200, 240)))
    assert len(cache._block_lru) <= 8


def test_mflashkv_4k_page_store_and_lookahead(tmp_path: Path) -> None:
    store_file = tmp_path / "mflash_kv.bin"
    b0 = b"K0" * 512
    b1 = b"V1" * 512
    b2 = b"KV_LAYER_2_BLOCK" * 64

    with MFlashKVPageStore(store_file, hot_capacity_pages=2) as store:
        p0 = store.write_block("L0:blk0", b0, warm_hot_pool=False)
        p1 = store.write_block("L1:blk0", b1, warm_hot_pool=False)
        p2 = store.write_block("L2:blk0", b2, warm_hot_pool=False)

        assert (p0, p1, p2) == (0, 1, 2)
        assert store_file.stat().st_size % PAGE_SIZE_BYTES == 0

        # Trigger 2-layer lookahead prefetch from layer 0 -> layer 2
        scheduled = store.schedule_lookahead(current_layer=0, predicted_blocks=["L2:blk0"], depth=2)
        assert scheduled == 1

        got_b2 = store.read_block("L2:blk0")
        assert got_b2 == b2
        got_b2_hot = store.read_block("L2:blk0")
        assert got_b2_hot == b2
        got_b0_cold = store.read_block("L0:blk0")
        assert got_b0_cold == b0

        stats = store.stats()
        assert stats["page_size_bytes"] == PAGE_SIZE_BYTES
        assert stats["prefetch_hits"] >= 1
        assert stats["hot_hits"] >= 1
        assert stats["ssd_reads"] >= 1
        assert stats["ssd_bytes_read"] % PAGE_SIZE_BYTES == 0


class _CaptureProvider:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, model: str, prompt: str, options=None, disable_reasoning: bool = False) -> ProviderResponse:
        self.prompts.append(prompt)
        return ProviderResponse(success=True, content="ok", model_used=model, tokens_used=10, response_time=0.01)

    def stream_generate(self, model: str, prompt: str, callback=None, options=None, on_thinking=None) -> ProviderResponse:
        self.prompts.append(prompt)
        return ProviderResponse(success=True, content="ok", model_used=model, tokens_used=10, response_time=0.01)


def test_base_agent_preserves_prefix_and_updates_radix_cache(tmp_path: Path) -> None:
    prov = _CaptureProvider()
    agent = BaseAgent(role="coder", model="mock", provider=prov, pc_workspace_dir=str(tmp_path))
    shared_prefix = "System rules and architecture specs " * 12

    agent.think(shared_prefix + "Turn 1 user prompt")
    agent.think_stream(shared_prefix + "Turn 2 repair delta")

    assert len(prov.prompts) == 2
    assert prov.prompts[0].startswith(shared_prefix)
    assert prov.prompts[1].startswith(shared_prefix)
    assert "[UNIQUE TASK ID:" in prov.prompts[0].splitlines()[-1]
    assert agent.last_prefix_match["matched_blocks"] > 0


def test_mflashkv_lookahead_filters_by_layer_depth(tmp_path: Path) -> None:
    store_file = tmp_path / "layers.bin"
    with MFlashKVPageStore(store_file, hot_capacity_pages=8) as store:
        for layer in range(4):
            store.write_block(f"L{layer}:blk0", f"data-{layer}".encode(), warm_hot_pool=False)
        scheduled = store.schedule_lookahead(
            current_layer=0, predicted_blocks=["L1:blk0", "L2:blk0", "L3:blk0"], depth=2
        )
        assert scheduled == 1
        assert store.read_block("L2:blk0") == b"data-2"
        stats = store.stats()
        assert stats["prefetch_hits"] == 1
        assert stats["ssd_reads"] == 1
        # L1 was not prefetched (wrong target layer), so reading it is a fresh SSD read.
        assert store.read_block("L1:blk0") == b"data-1"
        assert store.stats()["ssd_reads"] == 2


def test_mflashkv_store_persists_page_table_across_reopen(tmp_path: Path) -> None:
    store_file = tmp_path / "persist.bin"
    with MFlashKVPageStore(store_file, hot_capacity_pages=4) as store:
        pid = store.write_block("L0:a", b"persisted-block", warm_hot_pool=False)
        assert pid == 0
    with MFlashKVPageStore(store_file, hot_capacity_pages=4) as reopened:
        assert reopened.read_block("L0:a") == b"persisted-block"
        stats = reopened.stats()
        assert stats["stored_blocks"] == 1
        assert stats["ssd_reads"] == 1


def test_flash_profile_and_runtime_discovery() -> None:
    prof_6g = recommend_ollama_flash_profile(vram_mb=6144, model_size_gb=8.1)
    assert prof_6g["env"]["OLLAMA_FLASH_ATTENTION"] == "1"
    assert prof_6g["env"]["OLLAMA_KV_CACHE_TYPE"] == "q8_0"
    assert prof_6g["options"]["num_ctx"] == 8192

    runtimes = discover_local_runtimes(timeout=0.5)
    assert "kv_flash_profile" in runtimes
