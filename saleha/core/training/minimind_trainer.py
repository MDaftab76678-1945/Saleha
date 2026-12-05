"""Saleha Core: MiniMind + Saleha Hybrid From-Scratch Micro-LM Pretrainer.

Inspired by jingyaogong/minimind, upgraded with Saleha's Gated-DeltaNet and
LaCT-TTT fast-weight layers so users can train a compact Causal LM from scratch
on a local GPU (RTX 3050 6GB via `.venv_train`) and benchmark Standard
Transformer (RoPE + RMSNorm + SwiGLU) head-to-head against Saleha Hybrid on
exact loss, validation perplexity, tokens/sec, and peak GPU VRAM.
"""

from __future__ import annotations

import math
import time
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class MiniMindPreset:
    name: str
    d_model: int
    n_heads: int
    n_layers: int
    seq_len: int


PRESETS: Dict[str, MiniMindPreset] = {
    "nano": MiniMindPreset("nano", d_model=128, n_heads=4, n_layers=2, seq_len=128),
    "mini": MiniMindPreset("mini", d_model=512, n_heads=8, n_layers=8, seq_len=256),
    "small": MiniMindPreset("small", d_model=768, n_heads=12, n_layers=12, seq_len=512),
}


@dataclass
class PretrainMetrics:
    arch: str
    preset: str
    device: str
    total_params: int
    steps: int
    train_loss_start: float
    train_loss_end: float
    val_loss: float
    val_perplexity: float
    tokens_per_sec: float
    peak_vram_mb: float
    elapsed_sec: float
    checkpoint_path: str = ""


def load_corpus_bytes(corpus_path: Optional[str] = None, fallback_text: str = "") -> bytes:
    """Load training corpus bytes from plain text, zip archive, or fallback text."""
    if corpus_path:
        p = Path(corpus_path)
        if not p.is_file():
            raise FileNotFoundError(f"Corpus file not found: {p}")
        if p.suffix.lower() == ".zip":
            chunks: List[bytes] = []
            with zipfile.ZipFile(p, "r") as zf:
                for name in sorted(zf.namelist()):
                    if name.endswith((".txt", ".md", ".py", ".jsonl")):
                        chunks.append(zf.read(name)[:2_000_000])
                        if sum(len(c) for c in chunks) >= 4_000_000:
                            break
            raw = b"\n".join(chunks)
            if not raw:
                raise ValueError(f"No readable text entries found inside zip: {p}")
            return raw
        return p.read_bytes()
    seed = (fallback_text or (
        "def binary_search(arr, target):\n"
        "    lo, hi = 0, len(arr) - 1\n"
        "    while lo <= hi:\n"
        "        mid = (lo + hi) // 2\n"
        "        if arr[mid] == target:\n"
        "            return mid\n"
        "        if arr[mid] < target:\n"
        "            lo = mid + 1\n"
        "        else:\n"
        "            hi = mid - 1\n"
        "    return -1\n\n"
    ) * 40).encode("utf-8")
    return seed


def _build_models_namespace() -> Any:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class RMSNorm(nn.Module):
        def __init__(self, dim: int, eps: float = 1e-6) -> None:
            super().__init__()
            self.eps = eps
            self.weight = nn.Parameter(torch.ones(dim))

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.weight

    class SwiGLUMLP(nn.Module):
        def __init__(self, dim: int) -> None:
            super().__init__()
            hidden = int((dim * 8) / 3)
            self.w_gate = nn.Linear(dim, hidden, bias=False)
            self.w_up = nn.Linear(dim, hidden, bias=False)
            self.w_down = nn.Linear(hidden, dim, bias=False)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.w_down(F.silu(self.w_gate(x)) * self.w_up(x))

    class RotaryCausalSelfAttention(nn.Module):
        def __init__(self, dim: int, n_heads: int) -> None:
            super().__init__()
            assert dim % n_heads == 0
            self.n_heads = n_heads
            self.head_dim = dim // n_heads
            self.qkv = nn.Linear(dim, dim * 3, bias=False)
            self.o_proj = nn.Linear(dim, dim, bias=False)

        @staticmethod
        def _apply_rope(x: torch.Tensor) -> torch.Tensor:
            _, _, seq_len, hd = x.shape
            half = hd // 2
            pos = torch.arange(seq_len, device=x.device, dtype=x.dtype)
            freqs = torch.exp(-math.log(10000.0) * torch.arange(0, half, device=x.device, dtype=x.dtype) / max(1, half))
            angles = pos[:, None] * freqs[None, :]
            cos, sin = angles.cos()[None, None], angles.sin()[None, None]
            x1, x2 = x[..., :half], x[..., half:half * 2]
            rot = torch.cat([x1 * cos - x2 * sin, x1 * sin + x2 * cos], dim=-1)
            return torch.cat([rot, x[..., half * 2:]], dim=-1) if hd > half * 2 else rot

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            bsz, seq_len, dim = x.shape
            q, k, v = self.qkv(x).chunk(3, dim=-1)
            q = self._apply_rope(q.view(bsz, seq_len, self.n_heads, self.head_dim).transpose(1, 2))
            k = self._apply_rope(k.view(bsz, seq_len, self.n_heads, self.head_dim).transpose(1, 2))
            v = v.view(bsz, seq_len, self.n_heads, self.head_dim).transpose(1, 2)
            out = F.scaled_dot_product_attention(q, k, v, is_causal=True)
            return self.o_proj(out.transpose(1, 2).contiguous().view(bsz, seq_len, dim))

    class TransformerBlock(nn.Module):
        def __init__(self, dim: int, n_heads: int) -> None:
            super().__init__()
            self.norm1 = RMSNorm(dim)
            self.attn = RotaryCausalSelfAttention(dim, n_heads)
            self.norm2 = RMSNorm(dim)
            self.mlp = SwiGLUMLP(dim)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = x + self.attn(self.norm1(x))
            return x + self.mlp(self.norm2(x))

    class HybridDeltaLaCTBlock(nn.Module):
        """Alternates Gated-DeltaNet constant-state mixer with LaCT fast-weight TTT + RoPE."""

        def __init__(self, dim: int, n_heads: int, use_attention: bool) -> None:
            super().__init__()
            self.norm1 = RMSNorm(dim)
            if use_attention:
                self.mixer = RotaryCausalSelfAttention(dim, n_heads)
            else:
                from saleha.core.memory.gated_deltanet_memory import build_pytorch_deltanet_kernel

                delta_cls = build_pytorch_deltanet_kernel()
                self.mixer = delta_cls(d_model=dim, n_heads=n_heads, head_dim=dim // n_heads)
            self.norm2 = RMSNorm(dim)
            self.use_lact = not use_attention
            if self.use_lact:
                from saleha.core.training.lact_fast_weight import build_pytorch_lact_layer

                lact_cls = build_pytorch_lact_layer()
                self.ffn = lact_cls(d_model=dim, fast_rank=max(32, dim // 2), chunk_size=32)
            else:
                self.ffn = SwiGLUMLP(dim)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = x + self.mixer(self.norm1(x))
            return x + self.ffn(self.norm2(x))

    class MiniMindLM(nn.Module):
        def __init__(self, preset: MiniMindPreset, arch: str = "transformer", vocab_size: int = 256) -> None:
            super().__init__()
            self.embed = nn.Embedding(vocab_size, preset.d_model)
            if arch == "hybrid":
                self.blocks = nn.ModuleList([
                    HybridDeltaLaCTBlock(
                        preset.d_model,
                        preset.n_heads,
                        use_attention=(i == preset.n_layers - 1),
                    )
                    for i in range(preset.n_layers)
                ])
            elif arch == "transformer":
                self.blocks = nn.ModuleList([
                    TransformerBlock(preset.d_model, preset.n_heads)
                    for _ in range(preset.n_layers)
                ])
            else:
                raise ValueError(f"Unsupported architecture '{arch}'. Use 'transformer' or 'hybrid'.")
            self.norm_f = RMSNorm(preset.d_model)
            self.lm_head = nn.Linear(preset.d_model, vocab_size, bias=False)
            self.lm_head.weight = self.embed.weight

        def forward(self, idx: torch.Tensor) -> torch.Tensor:
            x = self.embed(idx)
            for blk in self.blocks:
                x = blk(x)
            return self.lm_head(self.norm_f(x))

    return torch, F, MiniMindLM


def train_minimind(
    arch: str = "transformer",
    preset_name: str = "nano",
    steps: int = 20,
    batch_size: int = 8,
    lr: float = 3e-3,
    corpus_path: Optional[str] = None,
    checkpoint_out: Optional[str] = None,
    device: Optional[str] = None,
) -> PretrainMetrics:
    """Pretrain a byte-level MiniMind Transformer or Saleha Hybrid LM from scratch."""
    if preset_name not in PRESETS:
        raise ValueError(f"Unknown preset '{preset_name}'. Valid: {sorted(PRESETS)}")
    preset = PRESETS[preset_name]

    try:
        torch, F, MiniMindLM = _build_models_namespace()
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch is required to run MiniMind training (use .venv_train on this machine)."
        ) from exc

    chosen_device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    raw = load_corpus_bytes(corpus_path)
    split_idx = max(preset.seq_len + 2, int(len(raw) * 0.9))
    train_data = torch.tensor(list(raw[:split_idx]), dtype=torch.long)
    val_data = torch.tensor(list(raw[split_idx:] if len(raw) - split_idx > preset.seq_len + 2 else raw), dtype=torch.long)

    torch.manual_seed(7)
    model = MiniMindLM(preset=preset, arch=arch).to(chosen_device)
    total_params = sum(p.numel() for p in model.parameters())
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)

    if chosen_device.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats()

    def _sample_batch(buf: Any) -> Tuple[Any, Any]:
        max_start = max(1, len(buf) - preset.seq_len - 1)
        starts = torch.randint(0, max_start, (batch_size,))
        x = torch.stack([buf[s:s + preset.seq_len] for s in starts]).to(chosen_device)
        y = torch.stack([buf[s + 1:s + 1 + preset.seq_len] for s in starts]).to(chosen_device)
        return x, y

    started = time.perf_counter()
    losses: List[float] = []
    model.train()
    for _ in range(max(1, steps)):
        xb, yb = _sample_batch(train_data)
        logits = model(xb)
        loss = F.cross_entropy(logits.view(-1, 256), yb.view(-1))
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        losses.append(float(loss.item()))

    model.eval()
    with torch.no_grad():
        vx, vy = _sample_batch(val_data)
        vlogits = model(vx)
        val_loss = float(F.cross_entropy(vlogits.view(-1, 256), vy.view(-1)).item())

    elapsed = max(1e-6, time.perf_counter() - started)
    total_tokens = max(1, steps) * batch_size * preset.seq_len
    peak_vram = (
        round(torch.cuda.max_memory_allocated() / (1024 * 1024), 2)
        if chosen_device.startswith("cuda")
        else 0.0
    )

    ckpt_str = ""
    if checkpoint_out:
        ckpt_path = Path(checkpoint_out)
        ckpt_path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"arch": arch, "preset": asdict(preset), "state_dict": model.state_dict()}, ckpt_path)
        ckpt_str = str(ckpt_path)

    return PretrainMetrics(
        arch=arch,
        preset=preset_name,
        device=chosen_device,
        total_params=total_params,
        steps=steps,
        train_loss_start=round(losses[0], 4),
        train_loss_end=round(losses[-1], 4),
        val_loss=round(val_loss, 4),
        val_perplexity=round(math.exp(min(20.0, val_loss)), 2),
        tokens_per_sec=round(total_tokens / elapsed, 1),
        peak_vram_mb=peak_vram,
        elapsed_sec=round(elapsed, 3),
        checkpoint_path=ckpt_str,
    )


def compare_architectures(
    preset_name: str = "nano",
    steps: int = 20,
    batch_size: int = 8,
    corpus_path: Optional[str] = None,
) -> Dict[str, PretrainMetrics]:
    """Benchmark Standard RoPE Transformer vs Saleha DeltaNet+LaCT Hybrid head-to-head."""
    return {
        "transformer": train_minimind(
            arch="transformer",
            preset_name=preset_name,
            steps=steps,
            batch_size=batch_size,
            corpus_path=corpus_path,
        ),
        "hybrid": train_minimind(
            arch="hybrid",
            preset_name=preset_name,
            steps=steps,
            batch_size=batch_size,
            corpus_path=corpus_path,
        ),
    }
