"""Configuration and presets for Saleha's frontier transformer architectures.

Torch-free spec module so configs, presets and KV-cache cost estimates can be
inspected without loading PyTorch. The module implementations live in
``saleha.core.training.transformer_arch``.

Supported architectural choices (composable):
- Grouped-Query Attention (GQA) with rotary positional embeddings (RoPE);
- Multi-head Latent Attention (MLA, DeepSeek-style compressed KV cache);
- RMSNorm with optional QK-normalization;
- SwiGLU dense feed-forward or top-k Mixture-of-Experts (MoE) with shared
  experts and a load-balancing auxiliary loss;
- optional sliding-window attention and tied input/output embeddings.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List

ATTENTION_TYPES = ("gqa", "mla")


@dataclass(frozen=True)
class TransformerArchConfig:
    """Hyperparameters for one decoder-only transformer architecture."""

    vocab_size: int = 256
    d_model: int = 128
    n_layers: int = 2
    n_heads: int = 4
    n_kv_heads: int = 4
    head_dim: int = 0
    ffn_dim: int = 0
    max_seq_len: int = 256
    rope_theta: float = 10000.0
    norm_eps: float = 1e-6
    dropout: float = 0.0
    tie_embeddings: bool = True
    use_qk_norm: bool = True
    sliding_window: int = 0
    attention_type: str = "gqa"
    mla_q_latent_dim: int = 0
    mla_kv_latent_dim: int = 0
    mla_rope_dim: int = 0
    num_experts: int = 0
    top_k_experts: int = 1
    shared_experts: int = 0
    moe_ffn_dim: int = 0
    router_aux_loss_coef: float = 0.01

    def __post_init__(self) -> None:
        if self.vocab_size < 2:
            raise ValueError("vocab_size must be at least 2")
        if self.d_model < 1:
            raise ValueError("d_model must be positive")
        if self.n_layers < 1:
            raise ValueError("n_layers must be positive")
        if self.n_heads < 1:
            raise ValueError("n_heads must be positive")
        if self.max_seq_len < 2:
            raise ValueError("max_seq_len must be at least 2")
        if self.dropout < 0.0 or self.dropout >= 1.0:
            raise ValueError("dropout must be in [0, 1)")
        if self.rope_theta <= 0.0:
            raise ValueError("rope_theta must be positive")
        if self.attention_type not in ATTENTION_TYPES:
            raise ValueError(
                f"unknown attention_type '{self.attention_type}'; "
                f"choose one of: {', '.join(ATTENTION_TYPES)}")
        if self.sliding_window < 0:
            raise ValueError("sliding_window must be >= 0 (0 disables it)")
        if self.num_experts < 0:
            raise ValueError("num_experts must be >= 0 (0/1 means dense)")
        if self.shared_experts < 0:
            raise ValueError("shared_experts must be >= 0")
        if self.router_aux_loss_coef < 0.0:
            raise ValueError("router_aux_loss_coef must be >= 0")
        if self.num_experts > 1:
            if self.top_k_experts < 1 or self.top_k_experts > self.num_experts:
                raise ValueError("top_k_experts must be between 1 and num_experts")
        elif self.top_k_experts != 1:
            raise ValueError("top_k_experts only applies when num_experts > 1")

        if self.head_dim > 0:
            head_dim = self.head_dim
        else:
            if self.d_model % self.n_heads != 0:
                raise ValueError("d_model must be divisible by n_heads when head_dim is auto")
            head_dim = self.d_model // self.n_heads
        if head_dim % 2 != 0:
            raise ValueError("head_dim must be even for rotary embeddings")
        if self.n_kv_heads < 1 or self.n_kv_heads > self.n_heads:
            raise ValueError("n_kv_heads must be between 1 and n_heads")
        if self.n_heads % self.n_kv_heads != 0:
            raise ValueError("n_heads must be divisible by n_kv_heads")
        if self.attention_type == "mla":
            if head_dim < 4:
                raise ValueError("MLA requires head_dim >= 4")
            rope_dim = self.resolved_mla_rope_dim
            if rope_dim <= 0 or rope_dim >= head_dim or rope_dim % 2 != 0:
                raise ValueError(
                    "mla_rope_dim must be even and strictly between 0 and head_dim")
            nope_dim = head_dim - rope_dim
            if self.resolved_mla_q_latent_dim < 1 or self.resolved_mla_kv_latent_dim < 1:
                raise ValueError("MLA latent dimensions must be positive")
            if nope_dim < 1:
                raise ValueError("MLA needs a positive non-RoPE head dimension")

    @property
    def resolved_head_dim(self) -> int:
        if self.head_dim > 0:
            return self.head_dim
        return self.d_model // self.n_heads

    @property
    def resolved_ffn_dim(self) -> int:
        if self.ffn_dim > 0:
            return self.ffn_dim
        return max(8, int(self.d_model * 8 / 3))

    @property
    def resolved_moe_ffn_dim(self) -> int:
        if self.moe_ffn_dim > 0:
            return self.moe_ffn_dim
        return max(8, (self.resolved_ffn_dim // 2) // 8 * 8)

    @property
    def resolved_mla_rope_dim(self) -> int:
        if self.mla_rope_dim > 0:
            return self.mla_rope_dim
        half = self.resolved_head_dim // 2
        return max(2, (half // 2) * 2)

    @property
    def resolved_mla_q_latent_dim(self) -> int:
        return self.mla_q_latent_dim if self.mla_q_latent_dim > 0 else max(1, self.d_model // 2)

    @property
    def resolved_mla_kv_latent_dim(self) -> int:
        return self.mla_kv_latent_dim if self.mla_kv_latent_dim > 0 else max(1, self.d_model // 4)

    @property
    def is_moe(self) -> bool:
        return self.num_experts >= 2


PRESETS: Dict[str, TransformerArchConfig] = {
    "gqa-tiny": TransformerArchConfig(
        vocab_size=320, d_model=32, n_layers=1, n_heads=4, n_kv_heads=2,
        ffn_dim=64, max_seq_len=64, use_qk_norm=True),
    "gqa-nano": TransformerArchConfig(
        vocab_size=256, d_model=128, n_layers=2, n_heads=4, n_kv_heads=2,
        ffn_dim=256, max_seq_len=256, use_qk_norm=True),
    "mla-nano": TransformerArchConfig(
        vocab_size=256, d_model=128, n_layers=2, n_heads=4,
        attention_type="mla", mla_q_latent_dim=64, mla_kv_latent_dim=32,
        mla_rope_dim=16, ffn_dim=256, max_seq_len=256, use_qk_norm=True),
    "moe-nano": TransformerArchConfig(
        vocab_size=256, d_model=128, n_layers=2, n_heads=4, n_kv_heads=2,
        num_experts=4, top_k_experts=2, shared_experts=1, moe_ffn_dim=128,
        max_seq_len=256, use_qk_norm=True),
    "gqa-small": TransformerArchConfig(
        vocab_size=1024, d_model=256, n_layers=4, n_heads=8, n_kv_heads=2,
        ffn_dim=512, max_seq_len=512, use_qk_norm=True),
}


def list_presets() -> List[str]:
    return list(PRESETS)


def preset_config(name: str) -> TransformerArchConfig:
    key = (name or "").strip().lower()
    if key not in PRESETS:
        raise ValueError(
            f"unknown transformer preset '{name}'; available: {', '.join(list_presets())}")
    return PRESETS[key]


def cache_bytes_per_token(config: TransformerArchConfig, dtype_bytes: int = 2) -> int:
    """KV-cache bytes for one token across all layers (K+V or compressed MLA)."""
    if dtype_bytes < 1:
        raise ValueError("dtype_bytes must be positive")
    if config.attention_type == "mla":
        per_layer = config.resolved_mla_kv_latent_dim + config.resolved_mla_rope_dim
    else:
        per_layer = 2 * config.n_kv_heads * config.resolved_head_dim
    return per_layer * dtype_bytes * config.n_layers


def config_report(config: TransformerArchConfig) -> Dict[str, Any]:
    """Derived dimensions and cache cost for a config (no torch import)."""
    report = asdict(config)
    report.update({
        "resolved_head_dim": config.resolved_head_dim,
        "resolved_ffn_dim": config.resolved_ffn_dim,
        "resolved_moe_ffn_dim": config.resolved_moe_ffn_dim,
        "resolved_mla_rope_dim": config.resolved_mla_rope_dim,
        "resolved_mla_q_latent_dim": config.resolved_mla_q_latent_dim,
        "resolved_mla_kv_latent_dim": config.resolved_mla_kv_latent_dim,
        "is_moe": config.is_moe,
        "kv_cache_bytes_per_token_fp16": cache_bytes_per_token(config, 2),
    })
    return report
