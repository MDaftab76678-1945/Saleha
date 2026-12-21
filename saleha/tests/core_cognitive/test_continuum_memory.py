from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("z3")

import torch

from saleha.core.cognitive.continuum_memory import (
    ThreeClockContinuumMemory,
    coconut_latent_bfs,
    measure_sequence_surprise,
)
from saleha.core.cognitive.saleha_x import SalehaXConfig, SalehaXModel


def test_continuum_memory_three_clocks_and_verification_gate(tmp_path: Path) -> None:
    torch.manual_seed(14)
    cfg = SalehaXConfig(d_model=64, n_heads=4, n_lanes=4, latent_kv_dim=16, engram_table_size=512, max_loops=2)
    model = SalehaXModel(cfg)
    cms = ThreeClockContinuumMemory(model, ssd_bank_path=tmp_path / "slow_mem.bin", surprise_threshold=1.5)

    prefix = "System kernel rules and repository invariants " * 6
    code_bytes = torch.tensor([[ord(c) % 256 for c in (prefix + "def solve(x): return x + 1\n")[:96]]], dtype=torch.long)

    s_before = measure_sequence_surprise(model, code_bytes, threshold=1.5)
    assert s_before.should_memorize is True

    turn1 = cms.step_fast_and_medium(prefix + "turn 1", code_bytes, ttt_steps=4)
    assert turn1["medium_adapted"] is True
    assert cms.medium_updates == 1

    turn2 = cms.step_fast_and_medium(prefix + "turn 2", code_bytes, ttt_steps=2)
    assert turn2["fast_prefix_hit_ratio"] >= 0.7

    # Unverified / non-discriminating repair MUST be rejected from Slow Memory
    rejected = cms.consolidate_verified_skill(
        cartridge_id="bad_fix",
        domain="parser_compiler",
        broken_code="def f(x): return x + 1\n",
        repaired_code="def f(x): return x + 1\n",
        test_suite="assert f(2) == 3\n",
    )
    assert rejected.promoted is False
    assert cms.slow_promotions == 0

    # Real discriminated fix MUST promote to 4 KiB SSD cartridge
    promoted = cms.consolidate_verified_skill(
        cartridge_id="unary_fix",
        domain="parser_compiler",
        broken_code="def f(x): return x\n",
        repaired_code="def f(x): return -x if x < 0 else x\n",
        test_suite="assert f(-3) == 3\nassert f(2) == 2\n",
        rank=4,
    )
    assert promoted.promoted is True
    assert promoted.compression_ratio > 1.5
    assert len(promoted.pages) >= 1
    assert cms.slow_promotions == 1


def test_consolidation_rejects_when_no_adapted_weight_delta(tmp_path: Path) -> None:
    torch.manual_seed(3)
    cfg = SalehaXConfig(d_model=64, n_heads=4, n_lanes=4, latent_kv_dim=16, engram_table_size=512, max_loops=2)
    model = SalehaXModel(cfg)
    cms = ThreeClockContinuumMemory(model, ssd_bank_path=tmp_path / "fresh.bin", surprise_threshold=1.5)
    result = cms.consolidate_verified_skill(
        cartridge_id="no_delta",
        domain="parser_compiler",
        broken_code="def f(x): return x\n",
        repaired_code="def f(x): return -x if x < 0 else x\n",
        test_suite="assert f(-3) == 3\nassert f(2) == 2\n",
        rank=4,
    )
    assert result.promoted is False
    assert "no adapted FFN weight delta" in result.reason
    assert cms.slow_promotions == 0


def test_coconut_latent_bfs_beam_rollout() -> None:
    torch.manual_seed(8)
    cfg = SalehaXConfig(d_model=64, n_heads=4, n_lanes=4, latent_kv_dim=16, engram_table_size=512, max_loops=2)
    model = SalehaXModel(cfg)
    ids = torch.tensor([[ord(c) % 256 for c in "def ok(): return "]], dtype=torch.long)

    res = coconut_latent_bfs(model, ids, branch_k=3, depth=3)
    assert res["beam_width"] == 3
    assert res["latent_steps"] == 3
    assert len(res["predicted_bytes"]) == 3
