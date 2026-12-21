from __future__ import annotations

import pytest

pytest.importorskip("torch")

import torch

from saleha.core.cognitive.saleha_x import (
    GatedDeltaNetLayer,
    ManifoldHyperConnection,
    SalehaXConfig,
    SalehaXModel,
    sinkhorn_knopp,
)


def test_sinkhorn_knopp_birkhoff_polytope_invariant() -> None:
    torch.manual_seed(42)
    logits = torch.randn(4, 4)
    mat = sinkhorn_knopp(logits, iters=30)
    assert (mat >= 0.0).all()
    assert torch.allclose(mat.sum(dim=-1), torch.ones(4), atol=1e-4)
    assert torch.allclose(mat.sum(dim=-2), torch.ones(4), atol=1e-4)

    stiff = sinkhorn_knopp(logits * 3.0, iters=200)
    assert torch.allclose(stiff.sum(dim=-1), torch.ones(4), atol=5e-4)
    assert torch.allclose(stiff.sum(dim=-2), torch.ones(4), atol=5e-4)


def test_mhc_preserves_bounded_lane_mix() -> None:
    mhc = ManifoldHyperConnection(d_model=32, n_lanes=4)
    bmat = mhc.doubly_stochastic_matrix()
    assert torch.allclose(bmat.sum(dim=-1), torch.ones(4), atol=1e-4)

    lanes = torch.randn(2, 4, 8, 32)
    sub = torch.zeros(2, 8, 32)
    out = mhc(lanes, sub)
    assert out.shape == lanes.shape


def test_saleha_x_forward_ast_bias_and_early_exit() -> None:
    cfg = SalehaXConfig(d_model=64, n_heads=4, n_lanes=4, latent_kv_dim=16, engram_table_size=512, max_loops=3)
    model = SalehaXModel(cfg)
    raw = b"def add(a, b):\n    return a + b\n"
    byte_ids = torch.tensor([list(raw)], dtype=torch.long)

    seqlen = byte_ids.shape[1]
    ast_bias = torch.zeros(seqlen, seqlen)
    ast_bias[0, 4] = 1.5  # structural edge hint

    out = model(byte_ids, ast_bias=ast_bias, early_exit=False)
    assert out["logits"].shape == (1, seqlen, 256)
    assert out["loops_executed"] == 3
    assert len(out["energies"]) == 3

    # Force early exit by setting threshold above max sigmoid (1.0)
    model.cfg = SalehaXConfig(
        d_model=64, n_heads=4, n_lanes=4, latent_kv_dim=16,
        engram_table_size=512, max_loops=3, halt_energy_threshold=1.01,
    )
    out_early = model(byte_ids, early_exit=True)
    assert out_early["loops_executed"] == 1


def test_saleha_x_ttt_e2e_muon_adaptation() -> None:
    torch.manual_seed(11)
    cfg = SalehaXConfig(d_model=64, n_heads=4, n_lanes=4, latent_kv_dim=16, engram_table_size=512, max_loops=2)
    model = SalehaXModel(cfg)
    snippet = b"for i in range(10):\n    total += i * i\nreturn total\n"
    byte_ids = torch.tensor([list(snippet)], dtype=torch.long)

    report = model.adapt_on_context(byte_ids, steps=6, muon_lr=0.02, adamw_lr=3e-3)
    assert report["steps"] == 6
    assert report["after_loss"] < report["before_loss"]


def test_chunkwise_deltanet_matches_sequential_recurrence() -> None:
    torch.manual_seed(99)
    bsz, seqlen, n_heads, d_head = 2, 37, 3, 8
    q = torch.nn.functional.normalize(torch.randn(bsz, seqlen, n_heads, d_head), dim=-1)
    k = torch.nn.functional.normalize(torch.randn(bsz, seqlen, n_heads, d_head), dim=-1)
    v = torch.randn(bsz, seqlen, n_heads, d_head)
    decay = torch.sigmoid(torch.randn(bsz, seqlen, n_heads))
    beta = torch.sigmoid(torch.randn(bsz, seqlen, n_heads))

    # Reference sequential recurrence
    state = torch.zeros(bsz, n_heads, d_head, d_head)
    seq_outs = []
    for t in range(seqlen):
        pred = torch.einsum("bhij,bhj->bhi", state, k[:, t])
        delta = (v[:, t] - pred) * beta[:, t].unsqueeze(-1)
        state = decay[:, t].unsqueeze(-1).unsqueeze(-1) * state + torch.einsum("bhi,bhj->bhij", delta, k[:, t])
        seq_outs.append(torch.einsum("bhij,bhj->bhi", state, q[:, t]))
    ref = torch.stack(seq_outs, dim=1)

    fast = GatedDeltaNetLayer._scan_inputs(q, k, v, decay, beta, chunk_size=16)
    assert torch.allclose(fast, ref, atol=1e-4)


def test_saleha_x_mtp_speculation_and_ast_diffusion() -> None:
    torch.manual_seed(3)
    cfg = SalehaXConfig(d_model=64, n_heads=4, n_lanes=4, latent_kv_dim=16, engram_table_size=512, max_loops=2)
    model = SalehaXModel(cfg)
    raw = b"def ok(x):\n    return x + 1\n"
    byte_ids = torch.tensor([list(raw)], dtype=torch.long)

    opt = torch.optim.AdamW(model.parameters(), lr=3e-3)
    l0 = float(model.compute_mtp_loss(byte_ids).item())
    for _ in range(5):
        opt.zero_grad()
        loss = model.compute_mtp_loss(byte_ids) + 0.5 * model.compute_diffusion_loss(byte_ids[:, -8:], byte_ids[:, :-8])
        loss.backward()
        opt.step()
    l1 = float(model.compute_mtp_loss(byte_ids).item())
    assert l1 < l0

    spec = model.speculate_verify_bytes(byte_ids[:, :-4])
    assert len(spec["draft_tokens"]) == cfg.mtp_depth
    assert spec["accepted_count"] >= 1

    diff = model.generate_ast_block_diffusion(byte_ids[:, :12], block_len=16, prefix_code="def ok(x):\n")
    assert diff["diffusion_steps"] == cfg.diffusion_steps
    assert len(diff["raw_bytes"]) == 16
