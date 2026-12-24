"""PyTorch implementations of Saleha's frontier transformer blocks.

The module is imported only where PyTorch is available (the training extra);
the torch-free config surface lives in ``transformer_spec``. Architecture
features are composable per ``TransformerArchConfig``:

- GQA attention with RoPE, causal mask, optional sliding window, optional QK
  RMSNorm and incremental KV-cache decoding;
- MLA attention (DeepSeek-style) with compressed latent KV cache;
- SwiGLU dense FFN or top-k Mixture-of-Experts with shared experts and a
  Switch-style load-balancing auxiliary loss;
- tied/untied embeddings, checkpoint round-trip, greedy and nucleus sampling,
  and greedy speculative decoding verified against the target model.
"""

from __future__ import annotations

import math
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from saleha.core.training.transformer_spec import (
    TransformerArchConfig,
    cache_bytes_per_token,
    config_report,
)

CHECKPOINT_FORMAT = "saleha-transformer-v1"


class RMSNorm(nn.Module):
    """Root-mean-square layer norm computed in float32 for stability."""

    def __init__(self, dim: int, eps: float = 1e-6) -> None:
        super().__init__()
        self.eps = eps
        self.weight = nn.Parameter(torch.ones(dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        dtype = x.dtype
        xf = x.float()
        normed = xf * torch.rsqrt(xf.pow(2).mean(dim=-1, keepdim=True) + self.eps)
        return (normed * self.weight.float()).to(dtype)


class RotaryEmbedding(nn.Module):
    """RoPE frequencies; forward returns cos/sin for a position window."""

    def __init__(self, dim: int, max_seq_len: int, theta: float) -> None:
        super().__init__()
        if dim % 2 != 0:
            raise ValueError("rotary dimension must be even")
        self.dim = dim
        self.max_seq_len = max_seq_len
        self.theta = theta
        inv_freq = 1.0 / (theta ** (
            torch.arange(0, dim, 2, dtype=torch.float32) / float(dim)))
        self.register_buffer("inv_freq", inv_freq, persistent=False)

    def forward(self, seq_len: int, device: torch.device, dtype: torch.dtype,
                offset: int = 0) -> Tuple[torch.Tensor, torch.Tensor]:
        if offset < 0 or offset + seq_len > self.max_seq_len:
            raise ValueError(
                f"RoPE positions {offset}..{offset + seq_len - 1} exceed max_seq_len {self.max_seq_len}")
        positions = torch.arange(offset, offset + seq_len, device=device, dtype=torch.float32)
        freqs = torch.outer(positions, self.inv_freq.to(device))
        return freqs.cos().to(dtype=dtype), freqs.sin().to(dtype=dtype)


def apply_rotary(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    """Apply RoPE to x of shape [batch, heads, seq, dim] with cos/sin [seq, dim/2]."""
    half = x.shape[-1] // 2
    x1 = x[..., :half]
    x2 = x[..., half:]
    cos_b = cos.unsqueeze(0).unsqueeze(0)
    sin_b = sin.unsqueeze(0).unsqueeze(0)
    return torch.cat([x1 * cos_b - x2 * sin_b, x1 * sin_b + x2 * cos_b], dim=-1)


def _allowed_positions(query_len: int, key_len: int, past_len: int,
                       window: int, device: torch.device) -> torch.Tensor:
    q_pos = torch.arange(past_len, past_len + query_len, device=device).unsqueeze(1)
    k_pos = torch.arange(key_len, device=device).unsqueeze(0)
    allowed = k_pos <= q_pos
    if window > 0:
        allowed = allowed & (k_pos >= q_pos - window + 1)
    return allowed


def _masked_attention(scores: torch.Tensor, allowed: torch.Tensor,
                      dropout: nn.Dropout) -> torch.Tensor:
    masked = scores.masked_fill(~allowed.unsqueeze(0).unsqueeze(0),
                                torch.finfo(scores.dtype).min)
    weights = torch.softmax(masked.float(), dim=-1).to(scores.dtype)
    return dropout(weights)


class GroupedQueryAttention(nn.Module):
    """Causal GQA with RoPE, QK-norm, sliding window and incremental cache."""

    def __init__(self, config: TransformerArchConfig) -> None:
        super().__init__()
        self.config = config
        self.n_heads = config.n_heads
        self.n_kv_heads = config.n_kv_heads
        self.head_dim = config.resolved_head_dim
        self.n_rep = self.n_heads // self.n_kv_heads
        self.q_proj = nn.Linear(config.d_model, self.n_heads * self.head_dim, bias=False)
        self.k_proj = nn.Linear(config.d_model, self.n_kv_heads * self.head_dim, bias=False)
        self.v_proj = nn.Linear(config.d_model, self.n_kv_heads * self.head_dim, bias=False)
        self.o_proj = nn.Linear(self.n_heads * self.head_dim, config.d_model, bias=False)
        if config.use_qk_norm:
            self.q_norm: nn.Module = RMSNorm(self.head_dim, config.norm_eps)
            self.k_norm: nn.Module = RMSNorm(self.head_dim, config.norm_eps)
        else:
            self.q_norm = nn.Identity()
            self.k_norm = nn.Identity()
        self.rotary = RotaryEmbedding(self.head_dim, config.max_seq_len, config.rope_theta)
        self.dropout = nn.Dropout(config.dropout)

    def forward(self, x: torch.Tensor, past_kv: Optional[Tuple[torch.Tensor, torch.Tensor]] = None,
                use_cache: bool = False, return_attn: bool = False
                ) -> Tuple[torch.Tensor, Optional[Tuple[torch.Tensor, torch.Tensor]], Optional[torch.Tensor]]:
        batch, seq, _ = x.shape
        past_len = int(past_kv[0].shape[2]) if past_kv is not None else 0
        if past_len + seq > self.config.max_seq_len:
            raise ValueError(
                f"sequence length {past_len + seq} exceeds max_seq_len {self.config.max_seq_len}")
        q = self.q_proj(x).view(batch, seq, self.n_heads, self.head_dim).transpose(1, 2)
        k = self.k_proj(x).view(batch, seq, self.n_kv_heads, self.head_dim).transpose(1, 2)
        v = self.v_proj(x).view(batch, seq, self.n_kv_heads, self.head_dim).transpose(1, 2)
        q = self.q_norm(q)
        k = self.k_norm(k)
        cos, sin = self.rotary(seq, x.device, q.dtype, offset=past_len)
        q = apply_rotary(q, cos, sin)
        k = apply_rotary(k, cos, sin)
        if past_kv is not None:
            k = torch.cat([past_kv[0], k], dim=2)
            v = torch.cat([past_kv[1], v], dim=2)
        present = (k, v) if use_cache else None
        k_rep = k.repeat_interleave(self.n_rep, dim=1)
        v_rep = v.repeat_interleave(self.n_rep, dim=1)
        scores = torch.matmul(q, k_rep.transpose(-2, -1)) / math.sqrt(self.head_dim)
        allowed = _allowed_positions(seq, k.shape[2], past_len,
                                     self.config.sliding_window, x.device)
        weights = _masked_attention(scores, allowed, self.dropout)
        out = torch.matmul(weights, v_rep).transpose(1, 2).contiguous()
        out = out.view(batch, seq, self.n_heads * self.head_dim)
        return self.o_proj(out), present, (weights if return_attn else None)


class MultiHeadLatentAttention(nn.Module):
    """MLA with low-rank Q and a compressed latent KV cache.

    The cache stores the down-projected latent c_KV plus the shared RoPE key,
    not per-head K/V tensors, so cache cost is independent of ``n_heads``.
    """

    def __init__(self, config: TransformerArchConfig) -> None:
        super().__init__()
        self.config = config
        self.n_heads = config.n_heads
        self.head_dim = config.resolved_head_dim
        self.rope_dim = config.resolved_mla_rope_dim
        self.nope_dim = self.head_dim - self.rope_dim
        self.q_latent_dim = config.resolved_mla_q_latent_dim
        self.kv_latent_dim = config.resolved_mla_kv_latent_dim
        self.q_down = nn.Linear(config.d_model, self.q_latent_dim, bias=False)
        self.q_up = nn.Linear(self.q_latent_dim, self.n_heads * self.head_dim, bias=False)
        self.kv_down = nn.Linear(config.d_model, self.kv_latent_dim, bias=False)
        self.k_up = nn.Linear(self.kv_latent_dim, self.n_heads * self.nope_dim, bias=False)
        self.v_up = nn.Linear(self.kv_latent_dim, self.n_heads * self.head_dim, bias=False)
        self.k_pe = nn.Linear(config.d_model, self.rope_dim, bias=False)
        self.o_proj = nn.Linear(self.n_heads * self.head_dim, config.d_model, bias=False)
        self.q_norm = (RMSNorm(self.q_latent_dim, config.norm_eps)
                       if config.use_qk_norm else nn.Identity())
        self.kv_norm = RMSNorm(self.kv_latent_dim, config.norm_eps)
        self.rotary = RotaryEmbedding(
            self.rope_dim, config.max_seq_len, config.rope_theta)
        self.dropout = nn.Dropout(config.dropout)

    def forward(self, x: torch.Tensor,
                past_kv: Optional[Tuple[torch.Tensor, torch.Tensor]] = None,
                use_cache: bool = False, return_attn: bool = False
                ) -> Tuple[torch.Tensor, Optional[Tuple[torch.Tensor, torch.Tensor]], Optional[torch.Tensor]]:
        batch, seq, _ = x.shape
        past_len = int(past_kv[0].shape[1]) if past_kv is not None else 0
        if past_len + seq > self.config.max_seq_len:
            raise ValueError(
                f"sequence length {past_len + seq} exceeds max_seq_len {self.config.max_seq_len}")
        q = self.q_up(self.q_norm(self.q_down(x)))
        q = q.view(batch, seq, self.n_heads, self.head_dim).transpose(1, 2)
        q_nope = q[..., :self.nope_dim]
        q_pe = q[..., self.nope_dim:]
        c_kv = self.kv_norm(self.kv_down(x))
        k_pe = self.k_pe(x).view(batch, seq, 1, self.rope_dim).transpose(1, 2)
        cos, sin = self.rotary(seq, x.device, q_pe.dtype, offset=past_len)
        q_pe = apply_rotary(q_pe, cos, sin)
        k_pe = apply_rotary(k_pe, cos, sin)
        if past_kv is not None:
            c_kv = torch.cat([past_kv[0], c_kv], dim=1)
            k_pe = torch.cat([past_kv[1].unsqueeze(1), k_pe], dim=2)
        present = (c_kv, k_pe.squeeze(1)) if use_cache else None
        total = c_kv.shape[1]
        k_nope = self.k_up(c_kv).view(batch, total, self.n_heads, self.nope_dim).transpose(1, 2)
        v = self.v_up(c_kv).view(batch, total, self.n_heads, self.head_dim).transpose(1, 2)
        k_expanded = torch.cat([k_nope, k_pe.expand(batch, self.n_heads, total, self.rope_dim)], dim=-1)
        q_full = torch.cat([q_nope, q_pe], dim=-1)
        scores = torch.matmul(q_full, k_expanded.transpose(-2, -1)) / math.sqrt(self.head_dim)
        allowed = _allowed_positions(seq, total, past_len,
                                     self.config.sliding_window, x.device)
        weights = _masked_attention(scores, allowed, self.dropout)
        out = torch.matmul(weights, v).transpose(1, 2).contiguous()
        out = out.view(batch, seq, self.n_heads * self.head_dim)
        return self.o_proj(out), present, (weights if return_attn else None)


class SwiGLU(nn.Module):
    """Llama-style gated feed-forward network."""

    def __init__(self, d_model: int, hidden_dim: int) -> None:
        super().__init__()
        self.gate_proj = nn.Linear(d_model, hidden_dim, bias=False)
        self.up_proj = nn.Linear(d_model, hidden_dim, bias=False)
        self.down_proj = nn.Linear(hidden_dim, d_model, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.down_proj(F.silu(self.gate_proj(x)) * self.up_proj(x))


class MixtureOfExperts(nn.Module):
    """Top-k routed MoE with optional always-on shared experts."""

    def __init__(self, config: TransformerArchConfig) -> None:
        super().__init__()
        self.num_experts = config.num_experts
        self.top_k = config.top_k_experts
        hidden = config.resolved_moe_ffn_dim
        self.router = nn.Linear(config.d_model, self.num_experts, bias=False)
        self.experts = nn.ModuleList([
            SwiGLU(config.d_model, hidden) for _ in range(self.num_experts)])
        self.shared_experts = nn.ModuleList([
            SwiGLU(config.d_model, hidden) for _ in range(config.shared_experts)])

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        batch, seq, dim = x.shape
        flat = x.reshape(-1, dim)
        router_probs = torch.softmax(self.router(flat).float(), dim=-1)
        topk_w, topk_idx = torch.topk(router_probs, self.top_k, dim=-1)
        topk_w = topk_w / topk_w.sum(dim=-1, keepdim=True).clamp_min(1e-9)
        out = torch.zeros_like(flat)
        for expert_idx, expert in enumerate(self.experts):
            token_idx, slot_idx = torch.nonzero(topk_idx == expert_idx, as_tuple=True)
            if token_idx.numel() == 0:
                continue
            expert_out = expert(flat[token_idx])
            weights = topk_w[token_idx, slot_idx].to(expert_out.dtype).unsqueeze(-1)
            out = out.index_add(0, token_idx, expert_out * weights)
        for shared in self.shared_experts:
            out = out + shared(flat)
        with torch.no_grad():
            one_hot = torch.zeros_like(router_probs).scatter_(1, topk_idx, 1.0)
            fraction = one_hot.sum(dim=0) / float(flat.shape[0] * self.top_k)
        aux_loss = self.num_experts * torch.sum(fraction * router_probs.mean(dim=0))
        return out.view(batch, seq, dim), aux_loss.to(x.dtype)


class TransformerBlock(nn.Module):
    """Pre-norm encoder block with attention mixer and dense/MoE FFN."""

    def __init__(self, config: TransformerArchConfig) -> None:
        super().__init__()
        self.config = config
        self.norm1 = RMSNorm(config.d_model, config.norm_eps)
        if config.attention_type == "mla":
            self.attn: nn.Module = MultiHeadLatentAttention(config)
        else:
            self.attn = GroupedQueryAttention(config)
        self.norm2 = RMSNorm(config.d_model, config.norm_eps)
        self.is_moe = config.is_moe
        if self.is_moe:
            self.ffn: nn.Module = MixtureOfExperts(config)
        else:
            self.ffn = SwiGLU(config.d_model, config.resolved_ffn_dim)
        self.dropout = nn.Dropout(config.dropout)

    def forward(self, x: torch.Tensor, past_kv: Optional[Any] = None,
                use_cache: bool = False, return_attn: bool = False
                ) -> Tuple[torch.Tensor, Optional[Any], Optional[torch.Tensor], Optional[torch.Tensor]]:
        attn_out, present, weights = self.attn(
            self.norm1(x), past_kv=past_kv, use_cache=use_cache,
            return_attn=return_attn)
        x = x + self.dropout(attn_out)
        ff_in = self.norm2(x)
        aux_loss: Optional[torch.Tensor] = None
        if self.is_moe:
            ff_out, aux_loss = self.ffn(ff_in)
        else:
            ff_out = self.ffn(ff_in)
        x = x + self.dropout(ff_out)
        return x, present, aux_loss, weights


@dataclass
class TransformerOutput:
    logits: torch.Tensor
    past_kv: Optional[Any] = None
    aux_loss: Optional[torch.Tensor] = None
    attentions: Optional[List[torch.Tensor]] = None


@dataclass
class SpeculativeResult:
    tokens: torch.Tensor
    iterations: int = 0
    proposed_tokens: int = 0
    accepted_tokens: int = 0


class TransformerArchitecture(nn.Module):
    """Decoder-only transformer assembled from the configured modern blocks."""

    def __init__(self, config: TransformerArchConfig) -> None:
        super().__init__()
        if not isinstance(config, TransformerArchConfig):
            raise TypeError("config must be a TransformerArchConfig")
        self.config = config
        self.token_embedding = nn.Embedding(config.vocab_size, config.d_model)
        self.dropout = nn.Dropout(config.dropout)
        self.blocks = nn.ModuleList([
            TransformerBlock(config) for _ in range(config.n_layers)])
        self.norm_f = RMSNorm(config.d_model, config.norm_eps)
        self.lm_head = nn.Linear(config.d_model, config.vocab_size, bias=False)
        self.apply(self._init_weights)
        if config.tie_embeddings:
            self.lm_head.weight = self.token_embedding.weight

    @staticmethod
    def _init_weights(module: nn.Module) -> None:
        if isinstance(module, (nn.Linear, nn.Embedding)):
            nn.init.normal_(module.weight, mean=0.0, std=0.02)
            if isinstance(module, nn.Linear) and module.bias is not None:
                nn.init.zeros_(module.bias)

    def _past_len(self, past_kv: Optional[Any]) -> int:
        if past_kv is None:
            return 0
        if not isinstance(past_kv, (tuple, list)) or len(past_kv) != self.config.n_layers:
            raise ValueError(
                f"past_kv must contain {self.config.n_layers} layer caches")
        first = past_kv[0]
        if not isinstance(first, (tuple, list)) or len(first) != 2:
            raise ValueError("each layer cache must be a 2-tuple of tensors")
        if self.config.attention_type == "mla":
            return int(first[0].shape[1])
        return int(first[0].shape[2])

    def forward(self, input_ids: torch.Tensor, past_kv: Optional[Any] = None,
                use_cache: bool = False, return_attn: bool = False) -> TransformerOutput:
        if input_ids.dim() != 2:
            raise ValueError("input_ids must have shape [batch, seq]")
        batch, seq = input_ids.shape
        if seq == 0:
            raise ValueError("input_ids must not be empty")
        past_len = self._past_len(past_kv)
        if past_len + seq > self.config.max_seq_len:
            raise ValueError(
                f"sequence length {past_len + seq} exceeds max_seq_len {self.config.max_seq_len}")
        x = self.dropout(self.token_embedding(input_ids))
        present_caches: List[Any] = []
        aux_total: Optional[torch.Tensor] = None
        attentions: List[torch.Tensor] = []
        for layer_idx, block in enumerate(self.blocks):
            layer_past = past_kv[layer_idx] if past_kv is not None else None
            x, present, aux_loss, weights = block(
                x, past_kv=layer_past, use_cache=use_cache, return_attn=return_attn)
            if use_cache:
                present_caches.append(present)
            if aux_loss is not None:
                aux_total = aux_loss if aux_total is None else aux_total + aux_loss
            if return_attn and weights is not None:
                attentions.append(weights)
        logits = self.lm_head(self.norm_f(x))
        total_aux = (aux_total * self.config.router_aux_loss_coef
                     if aux_total is not None else None)
        return TransformerOutput(
            logits=logits,
            past_kv=tuple(present_caches) if use_cache else None,
            aux_loss=total_aux,
            attentions=attentions if return_attn else None,
        )

    def num_parameters(self, trainable_only: bool = True) -> int:
        return sum(p.numel() for p in self.parameters()
                   if not trainable_only or p.requires_grad)

    def describe(self) -> Dict[str, Any]:
        return {
            "config": config_report(self.config),
            "parameters": self.num_parameters(True),
            "all_parameters": self.num_parameters(False),
            "kv_cache_bytes_per_token_fp16": cache_bytes_per_token(self.config, 2),
        }

    @torch.no_grad()
    def generate(self, input_ids: torch.Tensor, max_new_tokens: int = 16,
                 temperature: float = 0.0, top_k: int = 0, top_p: float = 0.0,
                 generator: Optional[torch.Generator] = None) -> torch.Tensor:
        """Autoregressive generation with KV cache; temperature 0 = greedy."""
        if max_new_tokens < 0:
            raise ValueError("max_new_tokens must be >= 0")
        if input_ids.shape[1] + max_new_tokens > self.config.max_seq_len:
            raise ValueError(
                f"prompt length {input_ids.shape[1]} + max_new_tokens {max_new_tokens} "
                f"exceeds max_seq_len {self.config.max_seq_len}")
        out_ids = input_ids
        if max_new_tokens == 0:
            return out_ids.clone()
        past: Optional[Any] = None
        cur = input_ids
        for _ in range(max_new_tokens):
            out = self.forward(cur, past_kv=past, use_cache=True)
            past = out.past_kv
            next_id = sample_next_token(
                out.logits[:, -1, :], temperature=temperature, top_k=top_k,
                top_p=top_p, generator=generator)
            out_ids = torch.cat([out_ids, next_id.unsqueeze(-1)], dim=1)
            cur = next_id.unsqueeze(-1)
        return out_ids


def _sample_from_logits(logits: torch.Tensor, generator: Optional[torch.Generator]) -> torch.Tensor:
    return torch.multinomial(logits, num_samples=1, generator=generator).squeeze(-1)


def sample_next_token(logits: torch.Tensor, temperature: float = 1.0,
                      top_k: int = 0, top_p: float = 0.0,
                      generator: Optional[torch.Generator] = None) -> torch.Tensor:
    """Sample one token per row from [batch, vocab] logits.

    ``temperature <= 0`` is greedy. ``top_k`` and ``top_p`` are applied in that
    order; ``top_p`` is ignored when it is 0 or >= 1.
    """
    if logits.dim() == 1:
        return sample_next_token(logits.unsqueeze(0), temperature=temperature,
                                 top_k=top_k, top_p=top_p,
                                 generator=generator).squeeze(0)
    if logits.dim() != 2:
        raise ValueError("logits must have shape [batch, vocab] or [vocab]")
    if temperature <= 0:
        return torch.argmax(logits, dim=-1)
    scaled = logits.float() / float(temperature)
    if top_k > 0:
        k = min(int(top_k), scaled.shape[-1])
        threshold = torch.topk(scaled, k, dim=-1).values[..., -1:]
        scaled = scaled.masked_fill(scaled < threshold, float("-inf"))
    probs = torch.softmax(scaled, dim=-1)
    if 0.0 < top_p < 1.0:
        sorted_probs, sorted_indices = torch.sort(probs, dim=-1, descending=True)
        cumulative = torch.cumsum(sorted_probs, dim=-1)
        drop = cumulative > top_p
        drop[..., 0] = False
        kept_probs = sorted_probs.masked_fill(drop, 0.0)
        kept_probs = kept_probs / kept_probs.sum(dim=-1, keepdim=True).clamp_min(1e-12)
        chosen = torch.multinomial(kept_probs, 1, generator=generator)
        return sorted_indices.gather(-1, chosen).squeeze(-1)
    return _sample_from_logits(probs, generator)


def save_checkpoint(model: TransformerArchitecture, path: str | Path) -> Path:
    """Atomically save config + weights as a CPU-safe checkpoint."""
    if not isinstance(model, TransformerArchitecture):
        raise TypeError("model must be a TransformerArchitecture")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": CHECKPOINT_FORMAT,
        "config": asdict(model.config),
        "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
    }
    tmp = target.with_name(target.name + ".tmp")
    torch.save(payload, tmp)
    os.replace(tmp, target)
    return target


def load_checkpoint(path: str | Path, map_location: Any = "cpu"
                    ) -> Tuple[TransformerArchitecture, TransformerArchConfig]:
    """Load a checkpoint with strict key/shape checks and validate its config."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"checkpoint not found: {source}")
    payload = torch.load(source, map_location=map_location, weights_only=True)
    if not isinstance(payload, dict) or payload.get("format") != CHECKPOINT_FORMAT:
        raise ValueError(f"not a {CHECKPOINT_FORMAT} checkpoint: {source}")
    cfg_data = payload.get("config")
    if not isinstance(cfg_data, dict):
        raise ValueError("checkpoint has no config mapping")
    unknown = sorted(set(cfg_data) - set(TransformerArchConfig.__dataclass_fields__))
    if unknown:
        raise ValueError(f"checkpoint config has unknown fields: {', '.join(unknown)}")
    config = TransformerArchConfig(**cfg_data)
    model = TransformerArchitecture(config)
    state_dict = payload.get("state_dict")
    if not isinstance(state_dict, dict):
        raise ValueError("checkpoint has no state_dict mapping")
    model.load_state_dict(state_dict, strict=True)
    model.eval()
    return model, config


def _truncate_past(config: TransformerArchConfig, past_kv: Any, keep: int) -> Any:
    if config.attention_type == "mla":
        return tuple((c[:, :keep, :], kp[:, :keep, :]) for c, kp in past_kv)
    return tuple((k[:, :, :keep, :], v[:, :, :keep, :]) for k, v in past_kv)


@torch.no_grad()
def speculative_decode(target: TransformerArchitecture, draft: TransformerArchitecture,
                       input_ids: torch.Tensor, max_new_tokens: int,
                       draft_steps: int = 4) -> SpeculativeResult:
    """Greedy speculative decoding: draft proposes, target verifies.

    Output tokens are exactly those of greedy target decoding (verified by
    construction: a draft token is accepted only when it equals the target's
    argmax). Supports batch size 1. Stats report how many proposals the target
    actually accepted so speed claims can be measured instead of assumed.
    """
    if not isinstance(target, TransformerArchitecture) or not isinstance(draft, TransformerArchitecture):
        raise TypeError("target and draft must be TransformerArchitecture instances")
    if input_ids.dim() != 2 or input_ids.shape[0] != 1:
        raise ValueError("speculative_decode expects input_ids with shape [1, seq]")
    if target.config.vocab_size != draft.config.vocab_size:
        raise ValueError("target and draft must share vocab_size")
    if max_new_tokens < 0:
        raise ValueError("max_new_tokens must be >= 0")
    if draft_steps < 1:
        raise ValueError("draft_steps must be >= 1")
    if input_ids.shape[1] + max_new_tokens > target.config.max_seq_len:
        raise ValueError("prompt length + max_new_tokens exceeds target max_seq_len")

    sequence = input_ids
    if max_new_tokens == 0:
        return SpeculativeResult(tokens=sequence.clone())

    target_prefill = target(sequence, use_cache=True)
    target_past = target_prefill.past_kv
    target_last_logits = target_prefill.logits[:, -1, :]
    stats = SpeculativeResult(tokens=sequence.clone())

    while sequence.shape[1] - input_ids.shape[1] < max_new_tokens:
        remaining = max_new_tokens - (sequence.shape[1] - input_ids.shape[1])
        gamma = min(int(draft_steps), remaining)
        draft_prefill = draft(sequence, use_cache=True)
        draft_past = draft_prefill.past_kv
        draft_logits = draft_prefill.logits[:, -1, :]
        proposals: List[torch.Tensor] = []
        for step in range(gamma):
            draft_token = draft_logits.argmax(dim=-1, keepdim=True)
            proposals.append(draft_token)
            if step + 1 < gamma:
                draft_step = draft(draft_token, past_kv=draft_past, use_cache=True)
                draft_past = draft_step.past_kv
                draft_logits = draft_step.logits[:, -1, :]
        proposed = torch.cat(proposals, dim=1)
        past_len = sequence.shape[1]
        verify = target(proposed, past_kv=target_past, use_cache=True)
        target_preds = torch.cat([target_last_logits.unsqueeze(1), verify.logits[:, :-1, :]], dim=1)
        expected = target_preds.argmax(dim=-1)
        matches = (proposed == expected).squeeze(0).tolist()
        mismatch = next((i for i, ok in enumerate(matches) if not ok), gamma)
        stats.iterations += 1
        stats.proposed_tokens += gamma
        stats.accepted_tokens += mismatch
        if mismatch == gamma:
            emitted = proposed
            target_past = verify.past_kv
            target_last_logits = verify.logits[:, -1, :]
        else:
            replacement = expected[:, mismatch:mismatch + 1]
            base_past = target_past if mismatch == 0 else _truncate_past(
                target.config, verify.past_kv, past_len + mismatch)
            step_out = target(replacement, past_kv=base_past, use_cache=True)
            target_past = step_out.past_kv
            target_last_logits = step_out.logits[:, -1, :]
            if mismatch == 0:
                emitted = replacement
            else:
                emitted = torch.cat([proposed[:, :mismatch], replacement], dim=1)
        sequence = torch.cat([sequence, emitted], dim=1)
    stats.tokens = sequence
    return stats


def build_model(config: TransformerArchConfig) -> TransformerArchitecture:
    return TransformerArchitecture(config)
