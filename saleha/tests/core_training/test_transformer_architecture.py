"""Tests for the frontier transformer architecture stack (PyTorch, CPU)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, List

import pytest

pytest.importorskip("torch")

import torch  # noqa: E402

from saleha.core.training.transformer_arch import (  # noqa: E402
    MixtureOfExperts,
    MultiHeadLatentAttention,
    TransformerArchitecture,
    build_model,
    load_checkpoint,
    sample_next_token,
    save_checkpoint,
    speculative_decode,
)
from saleha.core.training.transformer_spec import (  # noqa: E402
    TransformerArchConfig,
    cache_bytes_per_token,
    config_report,
    list_presets,
    preset_config,
)


def _tiny(**overrides: Any) -> TransformerArchConfig:
    base: dict[str, Any] = {
        "vocab_size": 32,
        "d_model": 16,
        "n_layers": 2,
        "n_heads": 4,
        "n_kv_heads": 2,
        "ffn_dim": 32,
        "max_seq_len": 32,
        "dropout": 0.0,
    }
    base.update(overrides)
    return TransformerArchConfig(**base)


def _fixed_model(config: TransformerArchConfig, seed: int = 0) -> TransformerArchitecture:
    torch.manual_seed(seed)
    model = build_model(config)
    model.eval()
    return model


def _cache_len(model: TransformerArchitecture, past_kv: Any) -> int:
    if model.config.attention_type == "mla":
        return int(past_kv[0][0].shape[1])
    return int(past_kv[0][0].shape[2])


# ---------------------------------------------------------------------------
# Config and presets
# ---------------------------------------------------------------------------

def test_config_validation_rejects_bad_shapes() -> None:
    with pytest.raises(ValueError, match="divisible by n_heads"):
        TransformerArchConfig(d_model=10, n_heads=4)
    with pytest.raises(ValueError, match="even for rotary"):
        TransformerArchConfig(d_model=12, n_heads=4, head_dim=3)
    with pytest.raises(ValueError, match="n_kv_heads"):
        TransformerArchConfig(d_model=16, n_heads=4, n_kv_heads=8)
    with pytest.raises(ValueError, match="divisible by n_kv_heads"):
        TransformerArchConfig(d_model=24, n_heads=6, n_kv_heads=4)
    with pytest.raises(ValueError, match="attention_type"):
        _tiny(attention_type="linear")
    with pytest.raises(ValueError, match="mla_rope_dim"):
        _tiny(attention_type="mla", mla_rope_dim=5)
    with pytest.raises(ValueError, match="mla_rope_dim"):
        _tiny(attention_type="mla", mla_rope_dim=4, head_dim=4, d_model=16, n_heads=4)
    with pytest.raises(ValueError, match="top_k_experts"):
        _tiny(num_experts=2, top_k_experts=3)
    with pytest.raises(ValueError, match="top_k_experts"):
        _tiny(num_experts=0, top_k_experts=2)
    with pytest.raises(ValueError, match="dropout"):
        _tiny(dropout=1.0)


def test_presets_and_reports_are_consistent() -> None:
    names = list_presets()
    assert {"gqa-nano", "mla-nano", "moe-nano"} <= set(names)
    for name in names:
        cfg = preset_config(name)
        report = config_report(cfg)
        assert report["kv_cache_bytes_per_token_fp16"] == cache_bytes_per_token(cfg, 2)
        assert report["kv_cache_bytes_per_token_fp16"] > 0
        model = build_model(cfg)
        assert model.num_parameters() == sum(
            p.numel() for p in model.parameters() if p.requires_grad)
        assert model.num_parameters() > 1000
    with pytest.raises(ValueError, match="unknown transformer preset"):
        preset_config("does-not-exist")


def test_mla_cache_is_smaller_than_gqa() -> None:
    gqa = _tiny()
    mla = _tiny(attention_type="mla", mla_q_latent_dim=8,
                mla_kv_latent_dim=4, mla_rope_dim=2)
    assert cache_bytes_per_token(mla, 2) < cache_bytes_per_token(gqa, 2)
    assert mla.resolved_mla_rope_dim == 2
    assert mla.resolved_head_dim - mla.resolved_mla_rope_dim == 2


# ---------------------------------------------------------------------------
# Forward pass, causality, cache equivalence
# ---------------------------------------------------------------------------

def test_forward_shapes_and_causality() -> None:
    model = _fixed_model(_tiny())
    ids = torch.randint(0, 32, (2, 6))
    out = model(ids, return_attn=True)
    assert out.logits.shape == (2, 6, 32)
    assert out.aux_loss is None
    assert out.attentions is not None and len(out.attentions) == 2
    assert out.attentions[0].shape == (2, 4, 6, 6)
    assert torch.isfinite(out.logits).all()

    changed = ids.clone()
    changed[:, 4:] = (changed[:, 4:] + 7) % 32
    out_changed = model(changed)
    assert torch.allclose(out.logits[:, :4], out_changed.logits[:, :4], atol=1e-5)


def test_gqa_kv_cache_matches_full_forward() -> None:
    config = _tiny(use_qk_norm=True)
    model = _fixed_model(config)
    ids = torch.randint(0, 32, (1, 9))
    with torch.no_grad():
        full = model(ids).logits
        prefill = model(ids[:, :4], use_cache=True)
        past = prefill.past_kv
        assert past is not None
        assert past[0][0].shape == (1, config.n_kv_heads, 4, config.resolved_head_dim)
        pieces: List[torch.Tensor] = [prefill.logits]
        for index in range(4, 9):
            step = model(ids[:, index:index + 1], past_kv=past, use_cache=True)
            past = step.past_kv
            pieces.append(step.logits)
        assert _cache_len(model, past) == 9
        cached = torch.cat(pieces, dim=1)
    assert torch.allclose(cached, full, atol=1e-5)


def test_sliding_window_masks_old_and_future_tokens() -> None:
    model = _fixed_model(_tiny(sliding_window=2))
    ids = torch.randint(0, 32, (1, 6))
    out = model(ids, return_attn=True)
    assert out.attentions is not None
    weights = out.attentions[0][0, 0].detach()
    # Row 4 may attend only to columns 3 and 4.
    assert float(weights[4, 3]) > 0 and float(weights[4, 4]) > 0
    assert torch.count_nonzero(weights[4, :3]) == 0
    assert torch.count_nonzero(weights[4, 5:]) == 0
    # Row 0 may attend only to itself.
    assert torch.count_nonzero(weights[0, 1:]) == 0
    assert math.isclose(float(weights[4].sum()), 1.0, rel_tol=1e-5)


def test_mla_forward_and_compressed_cache_equivalence() -> None:
    config = _tiny(
        attention_type="mla", mla_q_latent_dim=8, mla_kv_latent_dim=4,
        mla_rope_dim=2, use_qk_norm=True,
    )
    model = _fixed_model(config)
    assert isinstance(model.blocks[0].attn, MultiHeadLatentAttention)
    ids = torch.randint(0, 32, (1, 8))
    with torch.no_grad():
        full = model(ids).logits
        prefill = model(ids[:, :5], use_cache=True)
        past = prefill.past_kv
        assert past[0][0].shape == (1, 5, 4)   # compressed c_KV
        assert past[0][1].shape == (1, 5, 2)   # shared RoPE key
        pieces: List[torch.Tensor] = [prefill.logits]
        for index in range(5, 8):
            step = model(ids[:, index:index + 1], past_kv=past, use_cache=True)
            past = step.past_kv
            pieces.append(step.logits)
        cached = torch.cat(pieces, dim=1)
    assert torch.allclose(cached, full, atol=1e-5)


def test_attention_cache_invalid_past_is_rejected() -> None:
    model = _fixed_model(_tiny())
    ids = torch.randint(0, 32, (1, 3))
    out = model(ids, use_cache=True)
    with pytest.raises(ValueError, match="layer caches"):
        model(ids[:, :1], past_kv=out.past_kv[:1])
    with pytest.raises(ValueError, match="exceeds max_seq_len"):
        model(torch.randint(0, 32, (1, 30)), past_kv=out.past_kv)
    with pytest.raises(ValueError, match="shape"):
        model(torch.randint(0, 32, (2, 3, 1)))


def test_rmsnorm_identity_input_and_tying() -> None:
    tied = _fixed_model(_tiny(tie_embeddings=True))
    assert tied.lm_head.weight is tied.token_embedding.weight
    untied = _fixed_model(_tiny(tie_embeddings=False))
    assert untied.lm_head.weight is not untied.token_embedding.weight
    x = torch.ones(2, 3, 16)
    y = tied.norm_f(x)
    assert torch.allclose(y, torch.ones_like(y), atol=1e-5)


# ---------------------------------------------------------------------------
# MoE
# ---------------------------------------------------------------------------

def test_moe_forward_aux_loss_and_parameters() -> None:
    dense_cfg = _tiny(num_experts=0)
    moe_cfg = _tiny(num_experts=4, top_k_experts=2, shared_experts=1, moe_ffn_dim=16)
    dense = _fixed_model(dense_cfg)
    moe = _fixed_model(moe_cfg)
    assert isinstance(moe.blocks[0].ffn, MixtureOfExperts)
    assert moe.num_parameters() > dense.num_parameters()
    ids = torch.randint(0, 32, (2, 5))
    out = moe(ids)
    assert out.logits.shape == (2, 5, 32)
    assert out.aux_loss is not None
    assert out.aux_loss.dim() == 0
    assert float(out.aux_loss.item()) >= 0.0
    assert torch.isfinite(out.logits).all()


def test_moe_only_selected_experts_contribute() -> None:
    config = _tiny(num_experts=3, top_k_experts=1, shared_experts=0, moe_ffn_dim=8)
    torch.manual_seed(1)
    block = MixtureOfExperts(config)
    block.eval()
    x = torch.randn(1, 4, config.d_model)
    before = block(x)[0]
    chosen = torch.argmax(torch.softmax(block.router(x.reshape(-1, 16)), dim=-1), dim=-1)
    used = set(int(i) for i in chosen.tolist())
    for expert_idx, expert in enumerate(block.experts):
        if expert_idx not in used:
            with torch.no_grad():
                for param in expert.parameters():
                    param.zero_()
    after = block(x)[0]
    # Zeroing only the experts that were not selected must not change output.
    assert torch.allclose(before, after, atol=1e-6)
    with torch.no_grad():
        block.router.weight.zero_()
    baseline = block(x)[0]
    routed = torch.argmax(torch.softmax(block.router(x.reshape(-1, 16)), dim=-1), dim=-1)
    assert int(routed[0].item()) == 0 and torch.count_nonzero(routed) == 0
    with torch.no_grad():
        for expert in list(block.experts)[1:]:
            for param in expert.parameters():
                param.fill_(10.0)
    assert torch.allclose(baseline, block(x)[0], atol=1e-6)


# ---------------------------------------------------------------------------
# Checkpoints, sampling, generation
# ---------------------------------------------------------------------------

def test_checkpoint_roundtrip_and_honest_errors(tmp_path: Path) -> None:
    config = _tiny(tie_embeddings=False)
    model = _fixed_model(config, seed=3)
    path = save_checkpoint(model, tmp_path / "nested" / "model.pt")
    assert path.is_file()
    loaded, loaded_cfg = load_checkpoint(path)
    assert loaded_cfg == config
    ids = torch.randint(0, 32, (2, 4))
    with torch.no_grad():
        assert torch.allclose(model(ids).logits, loaded(ids).logits, atol=1e-6)

    with pytest.raises(FileNotFoundError):
        load_checkpoint(tmp_path / "missing.pt")

    bad = tmp_path / "bad.pt"
    torch.save({"format": "not-saleha"}, bad)
    with pytest.raises(ValueError, match="not a saleha-transformer-v1"):
        load_checkpoint(bad)

    unknown = tmp_path / "unknown.pt"
    torch.save({"format": "saleha-transformer-v1",
                "config": {"vocab_size": 8, "mystery": 1},
                "state_dict": {}}, unknown)
    with pytest.raises(ValueError, match="unknown fields"):
        load_checkpoint(unknown)

    missing_state = tmp_path / "nostate.pt"
    torch.save({"format": "saleha-transformer-v1",
                "config": {"vocab_size": 32, "d_model": 16, "n_heads": 4},
                "state_dict": {}}, missing_state)
    with pytest.raises(RuntimeError):
        load_checkpoint(missing_state)


def test_sample_next_token_modes() -> None:
    logits = torch.tensor([[0.0, 0.0, 10.0, 0.0]])
    assert int(sample_next_token(logits, temperature=0.0).item()) == 2
    assert int(sample_next_token(logits.squeeze(0), temperature=0.0).item()) == 2
    assert int(sample_next_token(logits, temperature=1.0, top_k=1).item()) == 2
    gen = torch.Generator().manual_seed(5)
    sample = sample_next_token(logits, temperature=1.0, top_p=0.5, generator=gen)
    assert int(sample.item()) == 2
    uniform = torch.zeros(1, 8)
    gen_a = torch.Generator().manual_seed(11)
    gen_b = torch.Generator().manual_seed(11)
    assert torch.equal(sample_next_token(uniform, generator=gen_a),
                       sample_next_token(uniform, generator=gen_b))
    with pytest.raises(ValueError):
        sample_next_token(torch.zeros(2, 2, 2))


def test_generate_greedy_matches_manual_and_respects_limits() -> None:
    model = _fixed_model(_tiny(), seed=4)
    ids = torch.randint(0, 32, (1, 3))
    out = model.generate(ids, max_new_tokens=4, temperature=0.0)
    assert out.shape == (1, 7)
    assert torch.equal(out[:, :3], ids)
    prefix = ids
    for step in range(4):
        with torch.no_grad():
            expected = int(torch.argmax(model(prefix).logits[:, -1, :], dim=-1).item())
        assert int(out[0, 3 + step].item()) == expected
        prefix = out[:, :4 + step]

    top1 = model.generate(ids, max_new_tokens=3, temperature=1.0, top_k=1)
    greedy = model.generate(ids, max_new_tokens=3, temperature=0.0)
    assert torch.equal(top1, greedy)
    assert torch.equal(model.generate(ids, max_new_tokens=0), ids)

    gen = torch.Generator().manual_seed(9)
    sampled_a = model.generate(ids, max_new_tokens=3, temperature=0.8, top_p=0.9, generator=gen)
    gen = torch.Generator().manual_seed(9)
    sampled_b = model.generate(ids, max_new_tokens=3, temperature=0.8, top_p=0.9, generator=gen)
    assert torch.equal(sampled_a, sampled_b)
    with pytest.raises(ValueError, match="exceeds max_seq_len"):
        model.generate(ids, max_new_tokens=30)
    with pytest.raises(ValueError, match="max_new_tokens"):
        model.generate(ids, max_new_tokens=-1)


# ---------------------------------------------------------------------------
# Speculative decoding and training gradient flow
# ---------------------------------------------------------------------------

def test_speculative_decode_identical_draft_matches_greedy() -> None:
    target = _fixed_model(_tiny(), seed=6)
    draft = _fixed_model(_tiny(), seed=99)
    draft.load_state_dict(target.state_dict())
    draft.eval()
    ids = torch.randint(0, 32, (1, 3))
    expected = target.generate(ids, max_new_tokens=5, temperature=0.0)
    result = speculative_decode(target, draft, ids, max_new_tokens=5, draft_steps=3)
    assert torch.equal(result.tokens, expected)
    assert result.proposed_tokens == 5
    assert result.accepted_tokens == 5
    assert result.iterations == 2
    assert torch.equal(speculative_decode(target, draft, ids, 0).tokens, ids)


def test_speculative_decode_mismatch_still_matches_target_greedy() -> None:
    target = _fixed_model(_tiny(tie_embeddings=False), seed=7)
    draft = _fixed_model(_tiny(tie_embeddings=False), seed=7)
    draft.load_state_dict(target.state_dict())
    with torch.no_grad():
        # Rolling lm_head rows shifts draft argmax by +1, guaranteeing a
        # mismatch on the first proposal of the first iteration.
        draft.lm_head.weight.copy_(torch.roll(target.lm_head.weight, 1, dims=0))
    draft.eval()
    ids = torch.randint(0, 32, (1, 2))
    expected = target.generate(ids, max_new_tokens=4, temperature=0.0)
    result = speculative_decode(target, draft, ids, max_new_tokens=4, draft_steps=3)
    assert torch.equal(result.tokens, expected)
    assert result.accepted_tokens < result.proposed_tokens

    with pytest.raises(ValueError, match="shape \\[1, seq\\]"):
        speculative_decode(target, draft, ids.repeat(2, 1), max_new_tokens=1)
    with pytest.raises(ValueError, match="draft_steps"):
        speculative_decode(target, draft, ids, max_new_tokens=1, draft_steps=0)
    with pytest.raises(ValueError, match="exceeds target max_seq_len"):
        speculative_decode(target, draft, ids, max_new_tokens=40)


def test_training_step_backpropagates_all_parameters() -> None:
    config = _tiny(use_qk_norm=True)
    torch.manual_seed(2)
    model = build_model(config)
    model.train()
    ids = torch.randint(0, 32, (2, 6))
    targets = torch.randint(0, 32, (2, 6))
    out = model(ids)
    loss = torch.nn.functional.cross_entropy(
        out.logits.reshape(-1, config.vocab_size), targets.reshape(-1))
    loss.backward()
    missing = [name for name, p in model.named_parameters()
               if p.requires_grad and (p.grad is None or not torch.isfinite(p.grad).all())]
    assert missing == []
    assert float(loss.item()) > 0.0

    moe_cfg = _tiny(num_experts=3, top_k_experts=2, shared_experts=1, moe_ffn_dim=8)
    torch.manual_seed(3)
    moe = build_model(moe_cfg)
    moe_out = moe(ids)
    assert moe_out.aux_loss is not None
    moe_loss = moe_out.logits.square().mean() + moe_out.aux_loss
    moe_loss.backward()
    missing_moe = [name for name, p in moe.named_parameters()
                   if p.requires_grad and (p.grad is None or not torch.isfinite(p.grad).all())]
    assert missing_moe == []
