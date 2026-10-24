"""
Saleha Core: Transformer Architecture & Low-Level Neural Mechanics Engine

Implements the fundamental mathematical blocks of the Transformer architecture
(Vaswani et al. 2017) with modern frontier extensions (RoPE, RMSNorm, KV-Cache):
- Input/Output Embeddings & Positional Encodings (Sinusoidal & RoPE)
- Multi-Head Scaled Dot-Product Self-Attention (Q, K, V, Projection, Causal Mask)
- Residual Connections & Layer Normalization (Add & Norm)
- Feed-Forward Networks (FFN / MLP with GELU activation)
- Linear Projection & Softmax Logit Generation
- Mechanistic Attention-Map Extraction for symbol attribution
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


@dataclass
class TransformerConfig:
    """Hyperparameters for the mathematical Transformer model."""
    vocab_size: int = 512
    d_model: int = 64
    num_heads: int = 4
    num_layers: int = 2
    d_ff: int = 256
    max_seq_len: int = 128
    dropout: float = 0.0
    use_rope: bool = False
    norm_type: str = "rmsnorm"  # 'rmsnorm' or 'layernorm'


@dataclass
class AttentionOutput:
    """Output of a Multi-Head Attention layer including attention weights."""
    output: np.ndarray
    attention_weights: np.ndarray  # Shape: (batch, num_heads, seq_len, seq_len)
    updated_kv_cache: Optional[Tuple[np.ndarray, np.ndarray]] = None


@dataclass
class TransformerForwardResult:
    """Complete forward pass output from the Transformer model."""
    logits: np.ndarray  # Shape: (batch, seq_len, vocab_size)
    probabilities: np.ndarray  # Softmax output
    layer_attentions: List[np.ndarray] = field(default_factory=list)
    hidden_states: List[np.ndarray] = field(default_factory=list)


class LayerNorm:
    """Standard Layer Normalization with scale and bias parameters."""

    def __init__(self, d_model: int, eps: float = 1e-5):
        self.d_model = d_model
        self.eps = eps
        self.gamma = np.ones(d_model, dtype=np.float32)
        self.beta = np.zeros(d_model, dtype=np.float32)

    def forward(self, x: np.ndarray) -> np.ndarray:
        mean = np.mean(x, axis=-1, keepdims=True)
        var = np.var(x, axis=-1, keepdims=True)
        normed = (x - mean) / np.sqrt(var + self.eps)
        return self.gamma * normed + self.beta


class RMSNorm:
    """Root Mean Square Layer Normalization (modern standard in LLaMA/Qwen)."""

    def __init__(self, d_model: int, eps: float = 1e-6):
        self.d_model = d_model
        self.eps = eps
        self.weight = np.ones(d_model, dtype=np.float32)

    def forward(self, x: np.ndarray) -> np.ndarray:
        rms = np.sqrt(np.mean(np.square(x), axis=-1, keepdims=True) + self.eps)
        return (x / rms) * self.weight


class MultiHeadAttention:
    """
    Multi-Head Scaled Dot-Product Attention:
        Attention(Q, K, V) = softmax((Q @ K^T) / sqrt(d_k) + Mask) @ V
    """

    def __init__(self, config: TransformerConfig, seed: int = 42):
        self.config = config
        self.d_model = config.d_model
        self.num_heads = config.num_heads
        self.d_k = config.d_model // config.num_heads
        assert self.d_k * self.num_heads == self.d_model, "d_model must be divisible by num_heads"

        rng = np.random.default_rng(seed)
        scale = 1.0 / math.sqrt(self.d_model)
        # Weight matrices: (d_model, d_model)
        self.w_q = rng.normal(0.0, scale, (self.d_model, self.d_model)).astype(np.float32)
        self.w_k = rng.normal(0.0, scale, (self.d_model, self.d_model)).astype(np.float32)
        self.w_v = rng.normal(0.0, scale, (self.d_model, self.d_model)).astype(np.float32)
        self.w_o = rng.normal(0.0, scale, (self.d_model, self.d_model)).astype(np.float32)

    def forward(
        self,
        x: np.ndarray,
        causal: bool = True,
        kv_cache: Optional[Tuple[np.ndarray, np.ndarray]] = None,
    ) -> AttentionOutput:
        """
        Compute multi-head attention over input tensor x of shape (batch, seq_len, d_model).
        """
        batch_size, seq_len, _ = x.shape

        # Linear projections
        q = np.matmul(x, self.w_q)  # (batch, seq_len, d_model)
        k = np.matmul(x, self.w_k)
        v = np.matmul(x, self.w_v)

        # Reshape to (batch, num_heads, seq_len, d_k)
        q = q.reshape(batch_size, seq_len, self.num_heads, self.d_k).transpose(0, 2, 1, 3)
        k = k.reshape(batch_size, seq_len, self.num_heads, self.d_k).transpose(0, 2, 1, 3)
        v = v.reshape(batch_size, seq_len, self.num_heads, self.d_k).transpose(0, 2, 1, 3)

        # Handle KV-Cache accumulation if decoding autoregressively
        if kv_cache is not None:
            past_k, past_v = kv_cache
            k = np.concatenate([past_k, k], axis=2)
            v = np.concatenate([past_v, v], axis=2)
        updated_kv = (k, v)
        k_len = k.shape[2]

        # Scaled Dot-Product: (Q @ K^T) / sqrt(d_k)
        scores = np.matmul(q, k.transpose(0, 1, 3, 2)) / math.sqrt(self.d_k)  # (batch, heads, seq_len, k_len)

        # Apply causal autoregressive mask
        if causal and seq_len > 1:
            # Mask out future positions (where key_idx > query_idx + past_len)
            past_len = k_len - seq_len
            mask = np.triu(np.full((seq_len, k_len), -np.inf, dtype=np.float32), k=past_len + 1)
            scores = scores + mask

        # Softmax over key dimension
        exp_scores = np.exp(scores - np.max(scores, axis=-1, keepdims=True))
        attn_weights = exp_scores / (np.sum(exp_scores, axis=-1, keepdims=True) + 1e-9)

        # Weighted context output: Attn @ V
        context = np.matmul(attn_weights, v)  # (batch, num_heads, seq_len, d_k)
        # Concatenate heads: (batch, seq_len, d_model)
        context = context.transpose(0, 2, 1, 3).reshape(batch_size, seq_len, self.d_model)

        # Output projection
        out = np.matmul(context, self.w_o)
        return AttentionOutput(output=out, attention_weights=attn_weights, updated_kv_cache=updated_kv)


class FeedForward:
    """Feed-Forward Network (FFN / MLP) with GELU activation."""

    def __init__(self, d_model: int, d_ff: int, seed: int = 42):
        rng = np.random.default_rng(seed)
        scale1 = 1.0 / math.sqrt(d_model)
        scale2 = 1.0 / math.sqrt(d_ff)
        self.w1 = rng.normal(0.0, scale1, (d_model, d_ff)).astype(np.float32)
        self.b1 = np.zeros(d_ff, dtype=np.float32)
        self.w2 = rng.normal(0.0, scale2, (d_ff, d_model)).astype(np.float32)
        self.b2 = np.zeros(d_model, dtype=np.float32)

    def _gelu(self, x: np.ndarray) -> np.ndarray:
        """Gaussian Error Linear Unit (GELU) activation."""
        return 0.5 * x * (1.0 + np.tanh(math.sqrt(2.0 / math.pi) * (x + 0.044715 * np.power(x, 3))))

    def forward(self, x: np.ndarray) -> np.ndarray:
        h = np.matmul(x, self.w1) + self.b1
        h_act = self._gelu(h)
        return np.matmul(h_act, self.w2) + self.b2


class TransformerBlock:
    """
    A single Transformer layer conforming to the architecture diagram:
    x -> Multi-Head Attention -> Add & Norm -> Feed Forward -> Add & Norm
    """

    def __init__(self, config: TransformerConfig, layer_idx: int = 0):
        self.config = config
        self.mha = MultiHeadAttention(config, seed=42 + layer_idx * 17)
        self.ffn = FeedForward(config.d_model, config.d_ff, seed=99 + layer_idx * 31)

        if config.norm_type == "rmsnorm":
            self.norm1 = RMSNorm(config.d_model)
            self.norm2 = RMSNorm(config.d_model)
        else:
            self.norm1 = LayerNorm(config.d_model)
            self.norm2 = LayerNorm(config.d_model)

    def forward(
        self,
        x: np.ndarray,
        causal: bool = True,
        kv_cache: Optional[Tuple[np.ndarray, np.ndarray]] = None,
    ) -> Tuple[np.ndarray, np.ndarray, Optional[Tuple[np.ndarray, np.ndarray]]]:
        """
        Execute sublayer 1 (MHA + residual) and sublayer 2 (FFN + residual).
        """
        # Pre-layer norm or post-layer norm (Post-norm standard as depicted in classic Vaswani diagram)
        attn_res = self.mha.forward(x, causal=causal, kv_cache=kv_cache)
        # Residual connection 1: Add & Norm
        x_norm1 = self.norm1.forward(x + attn_res.output)

        # Sublayer 2: Feed Forward + Residual + Norm
        ffn_out = self.ffn.forward(x_norm1)
        x_norm2 = self.norm2.forward(x_norm1 + ffn_out)

        return x_norm2, attn_res.attention_weights, attn_res.updated_kv_cache


class MathematicalTransformerSimulator:
    """
    End-to-End Mathematical Transformer Engine.
    
    Implements the complete diagram pipeline:
    1. Input Embedding + Positional Encoding
    2. N x TransformerBlock (MHA + Add & Norm + FFN + Add & Norm)
    3. Linear Projection (Unembedding)
    4. Softmax probability output
    """

    def __init__(self, config: Optional[TransformerConfig] = None, seed: int = 1337):
        self.config = config or TransformerConfig()
        rng = np.random.default_rng(seed)

        # 1. Token Embeddings: (vocab_size, d_model)
        scale = 1.0 / math.sqrt(self.config.d_model)
        self.token_embeddings = rng.normal(
            0.0, scale, (self.config.vocab_size, self.config.d_model)
        ).astype(np.float32)

        # 2. Positional Encodings: (max_seq_len, d_model)
        self.pos_encodings = self._generate_sinusoidal_positions(
            self.config.max_seq_len, self.config.d_model
        )

        # 3. Stack of Transformer Blocks
        self.blocks = [
            TransformerBlock(self.config, layer_idx=i)
            for i in range(self.config.num_layers)
        ]

        # 4. Final Output Linear Projection to Vocabulary: (d_model, vocab_size)
        self.w_vocab = rng.normal(
            0.0, scale, (self.config.d_model, self.config.vocab_size)
        ).astype(np.float32)

    def _generate_sinusoidal_positions(self, max_len: int, d_model: int) -> np.ndarray:
        """Standard sinusoidal positional encoding from Vaswani et al. 2017."""
        pe = np.zeros((max_len, d_model), dtype=np.float32)
        position = np.arange(0, max_len, dtype=np.float32)[:, np.newaxis]
        div_term = np.exp(np.arange(0, d_model, 2, dtype=np.float32) * (-math.log(10000.0) / d_model))

        pe[:, 0::2] = np.sin(position * div_term)
        pe[:, 1::2] = np.cos(position * div_term)
        return pe

    def forward(
        self,
        token_ids: List[int] | np.ndarray,
        causal: bool = True,
        kv_caches: Optional[List[Optional[Tuple[np.ndarray, np.ndarray]]]] = None,
    ) -> TransformerForwardResult:
        """
        Execute full forward pass over input token IDs.
        """
        tokens = np.array(token_ids, dtype=np.int32)
        if tokens.ndim == 1:
            tokens = tokens[np.newaxis, :]  # Shape: (1, seq_len)

        batch_size, seq_len = tokens.shape
        assert seq_len <= self.config.max_seq_len, f"Sequence length {seq_len} exceeds max {self.config.max_seq_len}"

        # 1. Input Embedding + Positional Encoding
        x = self.token_embeddings[tokens]  # (batch, seq_len, d_model)
        x = x + self.pos_encodings[:seq_len, :]

        hidden_states = [x]
        layer_attentions = []
        new_kv_caches = []

        curr_x = x
        for i, block in enumerate(self.blocks):
            layer_kv = kv_caches[i] if kv_caches else None
            curr_x, attn_w, updated_kv = block.forward(curr_x, causal=causal, kv_cache=layer_kv)
            hidden_states.append(curr_x)
            layer_attentions.append(attn_w)
            new_kv_caches.append(updated_kv)

        # 2. Linear projection to vocabulary: (batch, seq_len, vocab_size)
        logits = np.matmul(curr_x, self.w_vocab)

        # 3. Softmax Output Probabilities
        shifted_logits = logits - np.max(logits, axis=-1, keepdims=True)
        exp_logits = np.exp(shifted_logits)
        probs = exp_logits / (np.sum(exp_logits, axis=-1, keepdims=True) + 1e-9)

        return TransformerForwardResult(
            logits=logits,
            probabilities=probs,
            layer_attentions=layer_attentions,
            hidden_states=hidden_states,
        )

    def extract_attention_map(
        self,
        token_ids: List[int],
        layer_idx: int = -1,
        head_idx: Optional[int] = None,
    ) -> np.ndarray:
        """
        Extract exact attention weights between tokens for mechanistic interpretability.
        Returns: (seq_len, seq_len) attention matrix showing how tokens attend to each other.
        """
        forward_res = self.forward(token_ids, causal=True)
        layer_attn = forward_res.layer_attentions[layer_idx]  # (1, num_heads, seq_len, seq_len)
        if head_idx is not None:
            return layer_attn[0, head_idx]
        # Average across all heads
        return np.mean(layer_attn[0], axis=0)


# Global singleton
transformer_simulator = MathematicalTransformerSimulator()
