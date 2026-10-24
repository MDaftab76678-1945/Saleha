"""Unit tests for Transformer Architecture & Neural Mechanics Simulator."""

from __future__ import annotations

import numpy as np
import pytest

from saleha.core.cognitive.transformer_state_engine import (
    LayerNorm,
    MultiHeadAttention,
    RMSNorm,
    TransformerConfig,
    MathematicalTransformerSimulator,
)


def test_layernorm_and_rmsnorm():
    x = np.array([[1.0, 2.0, 3.0, 4.0], [5.0, 6.0, 7.0, 8.0]], dtype=np.float32)

    ln = LayerNorm(d_model=4)
    out_ln = ln.forward(x)
    assert out_ln.shape == x.shape
    # LayerNorm output mean should be ~0.0
    assert np.allclose(np.mean(out_ln, axis=-1), 0.0, atol=1e-5)

    rms = RMSNorm(d_model=4)
    out_rms = rms.forward(x)
    assert out_rms.shape == x.shape


def test_multi_head_attention_shapes_and_mask():
    config = TransformerConfig(d_model=16, num_heads=2, max_seq_len=8)
    mha = MultiHeadAttention(config)

    x = np.random.randn(1, 4, 16).astype(np.float32)
    res = mha.forward(x, causal=True)

    assert res.output.shape == (1, 4, 16)
    assert res.attention_weights.shape == (1, 2, 4, 4)

    # In causal attention, weights for future tokens (upper triangle) must be zero
    weights = res.attention_weights[0, 0]
    assert weights[0, 1] == 0.0
    assert weights[0, 2] == 0.0
    assert weights[0, 3] == 0.0
    # Softmax rows should sum to ~1.0
    row_sums = np.sum(weights, axis=-1)
    assert np.allclose(row_sums, 1.0, atol=1e-5)


def test_kv_cache_accumulation():
    config = TransformerConfig(d_model=16, num_heads=2, max_seq_len=8)
    mha = MultiHeadAttention(config)

    # Step 1: prompt of 2 tokens
    x1 = np.random.randn(1, 2, 16).astype(np.float32)
    out1 = mha.forward(x1, causal=True)
    kv1 = out1.updated_kv_cache
    assert kv1 is not None
    assert kv1[0].shape == (1, 2, 2, 8)  # (batch, heads, seq_len, d_k)

    # Step 2: generate 1 new token with past kv cache
    x2 = np.random.randn(1, 1, 16).astype(np.float32)
    out2 = mha.forward(x2, causal=True, kv_cache=kv1)
    kv2 = out2.updated_kv_cache
    assert kv2 is not None
    assert kv2[0].shape == (1, 2, 3, 8)  # sequence length accumulated to 3


def test_transformer_full_forward_pass():
    config = TransformerConfig(
        vocab_size=32, d_model=16, num_heads=2, num_layers=2, d_ff=32, max_seq_len=16
    )
    model = MathematicalTransformerSimulator(config)

    token_ids = [3, 14, 15, 9, 26]
    res = model.forward(token_ids)

    assert res.logits.shape == (1, 5, 32)
    assert res.probabilities.shape == (1, 5, 32)
    assert len(res.layer_attentions) == 2
    assert len(res.hidden_states) == 3  # initial embeddings + 2 layers

    # Probabilities must sum to ~1.0 across vocab dimension
    prob_sums = np.sum(res.probabilities, axis=-1)
    assert np.allclose(prob_sums, 1.0, atol=1e-5)


def test_extract_attention_map():
    config = TransformerConfig(vocab_size=16, d_model=8, num_heads=2, num_layers=1, max_seq_len=8)
    model = MathematicalTransformerSimulator(config)

    tokens = [1, 2, 3, 4]
    attn_map = model.extract_attention_map(tokens)
    assert attn_map.shape == (4, 4)
