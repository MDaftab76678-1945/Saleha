"""Saleha-X: Experimental Next-Generation Sovereign Coding Architecture.

A clean-room PyTorch implementation combining six frontier architectural mechanisms
specifically designed for small local coding models (6 GB VRAM + NVMe SSD):

1. Tokenizer-Free Byte Stem + AST/CPG Graph Attention Bias (H-Net / BLT inspired).
2. Manifold-Constrained Hyper-Connections (mHC, arXiv:2512.24880) projecting
   multi-lane residual mixing onto the Birkhoff Polytope via Sinkhorn-Knopp.
3. Hybrid Sequence Backbone: Gated DeltaNet linear-state layers interleaved with
   Multi-Head Latent Attention (MLA, DeepSeek-style low-rank KV compression).
4. Conditional O(1) N-Gram Engram Lookup Module (arXiv:2601.07372) offloading
   boilerplate/API recall from compute layers.
5. COCONUT + Recurrent-Depth Continuous Latent Thinking Loop with an internal
   CWM Execution-Energy Halt Gate and parallel block-refinement logits.
6. Test-Time Training (`TTT-E2E`) fast-weight adaptation using Muon updates.
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from saleha.core.training.muon_optimizer import HybridMuonAdamW


def sinkhorn_knopp(logits: torch.Tensor, iters: int = 25) -> torch.Tensor:
    """Project an unconstrained square matrix onto the Birkhoff Polytope (doubly stochastic)."""
    mat = torch.exp(logits - logits.amax(dim=(-2, -1), keepdim=True))
    for _ in range(max(1, iters)):
        mat = mat / mat.sum(dim=-1, keepdim=True).clamp_min(1e-8)
        mat = mat / mat.sum(dim=-2, keepdim=True).clamp_min(1e-8)
    return mat


class ManifoldHyperConnection(nn.Module):
    """Birkhoff-constrained n-lane residual mixing (mHC, arXiv:2512.24880)."""

    def __init__(self, d_model: int, n_lanes: int = 4, sinkhorn_iters: int = 25) -> None:
        super().__init__()
        self.d_model = d_model
        self.n_lanes = n_lanes
        self.sinkhorn_iters = sinkhorn_iters
        # Initialize near identity so early training preserves residual flow
        init = torch.full((n_lanes, n_lanes), -2.0)
        init.fill_diagonal_(2.0)
        self.h_res_logits = nn.Parameter(init)
        self.h_in = nn.Parameter(torch.full((n_lanes,), 1.0 / n_lanes))
        self.h_out = nn.Parameter(torch.full((n_lanes,), 1.0))

    def doubly_stochastic_matrix(self) -> torch.Tensor:
        return sinkhorn_knopp(self.h_res_logits, iters=self.sinkhorn_iters)

    def combine_lanes(self, lanes: torch.Tensor) -> torch.Tensor:
        """Merge [B, L, T, D] lanes into [B, T, D] input for a sub-layer."""
        w = torch.softmax(self.h_in, dim=0).view(1, self.n_lanes, 1, 1)
        return (lanes * w).sum(dim=1)

    def forward(self, lanes: torch.Tensor, sublayer_out: torch.Tensor) -> torch.Tensor:
        """Mix persistent lanes via Birkhoff matrix and inject sub-layer output."""
        b_mat = self.doubly_stochastic_matrix()
        # lanes: [B, L, T, D] -> permute to [B, T, D, L] @ b_mat.T -> back
        mixed = torch.einsum("ij,bjtd->bitd", b_mat, lanes)
        out_w = torch.sigmoid(self.h_out).view(1, self.n_lanes, 1, 1)
        return mixed + out_w * sublayer_out.unsqueeze(1)


class EngramLookup(nn.Module):
    """Conditional O(1) multi-head N-gram hash memory (arXiv:2601.07372)."""

    def __init__(self, d_model: int, table_size: int = 4096, n_heads: int = 2) -> None:
        super().__init__()
        self.table_size = table_size
        self.n_heads = n_heads
        self.head_dim = max(8, d_model // n_heads)
        self.tables = nn.ModuleList(
            [nn.Embedding(table_size, self.head_dim) for _ in range(n_heads)]
        )
        self.proj = nn.Linear(n_heads * self.head_dim, d_model, bias=False)
        self.gate = nn.Linear(d_model, 1)

    def _ngram_hashes(self, byte_ids: torch.Tensor, head_idx: int) -> torch.Tensor:
        # Compute vectorized bigram + trigram polynomial rolling hash mod table_size
        b_cur = byte_ids.long()
        b_prev1 = F.pad(b_cur[:, :-1], (1, 0), value=0)
        b_prev2 = F.pad(b_cur[:, :-2], (2, 0), value=0)
        p1 = 131 + head_idx * 17
        p2 = 257 + head_idx * 31
        h = (b_cur + b_prev1 * p1 + b_prev2 * p2) % self.table_size
        return h

    def forward(self, hidden: torch.Tensor, byte_ids: torch.Tensor) -> torch.Tensor:
        parts = [
            tbl(self._ngram_hashes(byte_ids, idx))
            for idx, tbl in enumerate(self.tables)
        ]
        mem = self.proj(torch.cat(parts, dim=-1))
        alpha = torch.sigmoid(self.gate(hidden))
        return alpha * mem


class GatedDeltaNetLayer(nn.Module):
    """Chunkwise parallel Gated DeltaNet mixer (Yang et al.) with O(d^2) constant state."""

    def __init__(self, d_model: int, n_heads: int = 4, chunk_size: int = 16) -> None:
        super().__init__()
        self.d_model = d_model
        self.n_heads = n_heads
        self.d_head = d_model // n_heads
        self.chunk_size = max(4, int(chunk_size))
        self.norm = nn.RMSNorm(d_model)
        self.qkv = nn.Linear(d_model, 3 * d_model, bias=False)
        self.alpha_gate = nn.Linear(d_model, n_heads)
        self.beta_gate = nn.Linear(d_model, n_heads)
        self.out_proj = nn.Linear(d_model, d_model, bias=False)

    @staticmethod
    def _scan_inputs(
        q: torch.Tensor,
        k: torch.Tensor,
        v: torch.Tensor,
        decay: torch.Tensor,
        beta: torch.Tensor,
        chunk_size: int = 16,
    ) -> torch.Tensor:
        """Exact chunkwise parallel WY scan matching token-by-token recurrence."""
        bsz, seqlen, n_heads, d_head = q.shape
        work_dtype = torch.float32
        qf, kf, vf = q.to(work_dtype), k.to(work_dtype), v.to(work_dtype)
        af = decay.to(work_dtype).clamp(min=1e-4, max=1.0)
        bf = beta.to(work_dtype)

        state = torch.zeros(bsz, n_heads, d_head, d_head, device=q.device, dtype=work_dtype)
        chunks_out: List[torch.Tensor] = []

        for start in range(0, seqlen, chunk_size):
            end = min(seqlen, start + chunk_size)
            c_len = end - start
            # [B, H, C, D]
            qc = qf[:, start:end].permute(0, 2, 1, 3)
            kc = kf[:, start:end].permute(0, 2, 1, 3)
            vc = vf[:, start:end].permute(0, 2, 1, 3)
            ac = af[:, start:end].permute(0, 2, 1)  # [B, H, C]
            bc = bf[:, start:end].permute(0, 2, 1)  # [B, H, C]

            # Prefix log-decay g[i] = sum_{r=0..i} log(alpha_r)
            log_a = torch.log(ac)
            g = torch.cumsum(log_a, dim=-1)  # [B, H, C]
            # Decay from j+1..i: exp(g[i] - g[j]) for lower triangle i >= j
            diff_ij = g.unsqueeze(-1) - g.unsqueeze(-2)  # [B, H, C, C]
            tril_mask = torch.tril(torch.ones(c_len, c_len, device=q.device, dtype=torch.bool), diagonal=0)
            strict_tril = torch.tril(torch.ones(c_len, c_len, device=q.device, dtype=torch.bool), diagonal=-1)

            # Strictly lower triangle coefficient for S_{i-1} k_i expansion:
            # coeff_{i,j} = beta_i * exp(g[i-1] - g[j]) * (k_i . k_j) for j < i
            g_prev = F.pad(g[:, :, :-1], (1, 0), value=0.0)
            decay_prev_ij = torch.exp((g_prev.unsqueeze(-1) - g.unsqueeze(-2)).clamp(max=20.0))
            kk = kc @ kc.transpose(-2, -1)  # [B, H, C, C]
            t_mat = bc.unsqueeze(-1) * decay_prev_ij * kk
            t_mat = t_mat.masked_fill(~strict_tril.unsqueeze(0).unsqueeze(0), 0.0)
            eye = torch.eye(c_len, device=q.device, dtype=work_dtype).unsqueeze(0).unsqueeze(0)
            t_full = eye + t_mat

            # RHS_i = beta_i * (v_i - exp(g[i-1]) * (S_chunk @ k_i))
            state_k = torch.einsum("bhij,bhcj->bhci", state, kc)
            rhs = bc.unsqueeze(-1) * (vc - torch.exp(g_prev).unsqueeze(-1) * state_k)
            # Solve T @ U = RHS -> [B, H, C, D]
            u = torch.linalg.solve_triangular(t_full, rhs, upper=False, unitriangular=True)

            # Intra-chunk outputs + carry contribution:
            # O_i = exp(g[i]) * S_chunk @ q_i + sum_{j<=i} exp(g[i] - g[j]) * (k_j . q_i) * u_j
            decay_ij = torch.exp(diff_ij.clamp(max=20.0)).masked_fill(~tril_mask.unsqueeze(0).unsqueeze(0), 0.0)
            qk = qc @ kc.transpose(-2, -1)  # [B, H, C, C]
            intra = (qk * decay_ij) @ u
            carry = torch.exp(g).unsqueeze(-1) * torch.einsum("bhij,bhcj->bhci", state, qc)
            chunks_out.append((carry + intra).permute(0, 2, 1, 3))

            # Advance inter-chunk recurrent state to end of chunk
            g_end = g[:, :, -1]
            tail_decay = torch.exp((g_end.unsqueeze(-1) - g).clamp(max=20.0))  # [B, H, C]
            u_scaled = u * tail_decay.unsqueeze(-1)
            state = torch.exp(g_end).unsqueeze(-1).unsqueeze(-1) * state + torch.einsum("bhci,bhcj->bhij", u_scaled, kc)

        return torch.cat(chunks_out, dim=1).to(dtype=q.dtype)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        bsz, seqlen, _ = x.shape
        h = self.norm(x)
        qkv = self.qkv(h).view(bsz, seqlen, 3, self.n_heads, self.d_head)
        q, k, v = qkv[:, :, 0], qkv[:, :, 1], qkv[:, :, 2]
        k = F.normalize(k, dim=-1)
        q = F.normalize(q, dim=-1)

        decay = torch.sigmoid(self.alpha_gate(h))  # [B, T, H]
        beta = torch.sigmoid(self.beta_gate(h))    # [B, T, H]

        y = self._scan_inputs(q, k, v, decay, beta, chunk_size=self.chunk_size)
        return self.out_proj(y.reshape(bsz, seqlen, self.d_model))


class MultiHeadLatentAttention(nn.Module):
    """DeepSeek MLA-style low-rank KV compression with optional AST graph attention bias."""

    def __init__(self, d_model: int, n_heads: int = 4, latent_dim: int = 32) -> None:
        super().__init__()
        self.d_model = d_model
        self.n_heads = n_heads
        self.d_head = d_model // n_heads
        self.latent_dim = latent_dim
        self.norm = nn.RMSNorm(d_model)
        self.w_q = nn.Linear(d_model, d_model, bias=False)
        self.w_dkv = nn.Linear(d_model, latent_dim, bias=False)
        self.w_uk = nn.Linear(latent_dim, d_model, bias=False)
        self.w_uv = nn.Linear(latent_dim, d_model, bias=False)
        self.w_o = nn.Linear(d_model, d_model, bias=False)

    def forward(self, x: torch.Tensor, ast_bias: Optional[torch.Tensor] = None) -> torch.Tensor:
        bsz, seqlen, _ = x.shape
        h = self.norm(x)
        q = self.w_q(h).view(bsz, seqlen, self.n_heads, self.d_head).transpose(1, 2)
        c_kv = self.w_dkv(h)  # compressed latent KV [B, T, latent_dim]
        k = self.w_uk(c_kv).view(bsz, seqlen, self.n_heads, self.d_head).transpose(1, 2)
        v = self.w_uv(c_kv).view(bsz, seqlen, self.n_heads, self.d_head).transpose(1, 2)

        scores = (q @ k.transpose(-2, -1)) / math.sqrt(self.d_head)
        causal = torch.triu(torch.full((seqlen, seqlen), float("-inf"), device=x.device), diagonal=1)
        scores = scores + causal.unsqueeze(0).unsqueeze(0)
        if ast_bias is not None:
            scores = scores + ast_bias.unsqueeze(0).unsqueeze(0)
        attn = torch.softmax(scores, dim=-1)
        out = (attn @ v).transpose(1, 2).contiguous().reshape(bsz, seqlen, self.d_model)
        return self.w_o(out)


class HNetByteStem(nn.Module):
    """Tokenizer-free byte embedding + learned boundary gate (H-Net / BLT inspired)."""

    def __init__(self, d_model: int, vocab_size: int = 256) -> None:
        super().__init__()
        self.byte_embed = nn.Embedding(vocab_size, d_model)
        self.local_conv = nn.Conv1d(d_model, d_model, kernel_size=3, padding=1, groups=1)
        self.boundary_gate = nn.Linear(d_model, 1)

    def forward(self, byte_ids: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        emb = self.byte_embed(byte_ids.long())
        ctx = F.silu(self.local_conv(emb.transpose(1, 2)).transpose(1, 2))
        boundaries = torch.sigmoid(self.boundary_gate(ctx))
        # Modulate embeddings with smooth local boundary emphasis without losing token resolution
        return emb + 0.5 * boundaries * ctx, boundaries


@dataclass(frozen=True)
class SalehaXConfig:
    d_model: int = 128
    n_heads: int = 4
    n_lanes: int = 4
    latent_kv_dim: int = 32
    engram_table_size: int = 4096
    max_loops: int = 4
    halt_energy_threshold: float = 0.25
    vocab_size: int = 256
    mtp_depth: int = 4
    diffusion_steps: int = 4


class MTPBlockHead(nn.Module):
    """Single-model K-token speculative head (predicts t+1..t+K in one pass)."""

    def __init__(self, d_model: int, depth: int = 4) -> None:
        super().__init__()
        self.depth = max(2, int(depth))
        self.heads = nn.ModuleList(
            [
                nn.Sequential(nn.RMSNorm(d_model), nn.Linear(d_model, d_model, bias=False))
                for _ in range(self.depth - 1)
            ]
        )

    def project_states(self, hidden: torch.Tensor) -> List[torch.Tensor]:
        """Return hidden states for offsets +1 .. +depth."""
        states = [hidden]
        cur = hidden
        for head in self.heads:
            cur = cur + head(cur)
            states.append(cur)
        return states


class ASTDiffusionDecoder(nn.Module):
    """4-step continuous latent block denoiser with AST structural guidance."""

    def __init__(self, d_model: int, max_block_len: int = 64) -> None:
        super().__init__()
        self.d_model = d_model
        self.max_block_len = max_block_len
        self.pos_emb = nn.Embedding(max_block_len, d_model)
        self.step_emb = nn.Embedding(16, d_model)
        self.denoiser = nn.Sequential(
            nn.RMSNorm(d_model),
            nn.Linear(d_model, 2 * d_model, bias=False),
            nn.SiLU(),
            nn.Linear(2 * d_model, d_model, bias=False),
        )

    def denoise_step(
        self, z_t: torch.Tensor, cond_h: torch.Tensor, step_idx: int
    ) -> torch.Tensor:
        bsz, blen, _ = z_t.shape
        pos = torch.arange(blen, device=z_t.device).unsqueeze(0).expand(bsz, -1)
        s_idx = torch.full((bsz, blen), min(15, max(0, step_idx)), device=z_t.device, dtype=torch.long)
        cond_seq = cond_h.mean(dim=1, keepdim=True) + self.pos_emb(pos) + self.step_emb(s_idx)
        return z_t - 0.5 * self.denoiser(z_t + cond_seq)


def _bracket_balance_score(text: str) -> int:
    pairs = {"(": ")", "[": "]", "{": "}"}
    closing = {")", "]", "}"}
    stack: List[str] = []
    mismatches = 0
    for ch in text:
        if ch in pairs:
            stack.append(pairs[ch])
        elif ch in closing:
            if stack and stack[-1] == ch:
                stack.pop()
            else:
                mismatches += 1
    return -(mismatches + len(stack))


class SalehaXModel(nn.Module):
    """Experimental Saleha-X sovereign architecture combining all frontier pillars."""

    def __init__(self, config: Optional[SalehaXConfig] = None) -> None:
        super().__init__()
        self.cfg = config or SalehaXConfig()
        d = self.cfg.d_model

        self.stem = HNetByteStem(d, vocab_size=self.cfg.vocab_size)
        self.engram = EngramLookup(d, table_size=self.cfg.engram_table_size)

        # Shared recurrent core unrolled 1..K times via COCONUT latent loop + mHC lanes
        self.mhc_deltanet = ManifoldHyperConnection(d, n_lanes=self.cfg.n_lanes)
        self.deltanet = GatedDeltaNetLayer(d, n_heads=self.cfg.n_heads)

        self.mhc_mla = ManifoldHyperConnection(d, n_lanes=self.cfg.n_lanes)
        self.mla = MultiHeadLatentAttention(d, n_heads=self.cfg.n_heads, latent_dim=self.cfg.latent_kv_dim)

        self.mhc_ffn = ManifoldHyperConnection(d, n_lanes=self.cfg.n_lanes)
        self.ffn_norm = nn.RMSNorm(d)
        self.ffn = nn.Sequential(
            nn.Linear(d, 3 * d, bias=False),
            nn.SiLU(),
            nn.Linear(3 * d, d, bias=False),
        )

        # CWM Execution Energy / Halt Gate + Sheaf Verification + MTP + Diffusion + LM head
        self.energy_head = nn.Linear(d, 1)
        self.sheaf_head = nn.Linear(d, d, bias=False)
        self.out_norm = nn.RMSNorm(d)
        self.mtp_head = MTPBlockHead(d, depth=self.cfg.mtp_depth)
        self.ast_diffusion = ASTDiffusionDecoder(d)
        self.lm_head = nn.Linear(d, self.cfg.vocab_size, bias=False)

    def forward(
        self,
        byte_ids: torch.Tensor,
        ast_bias: Optional[torch.Tensor] = None,
        loops: Optional[int] = None,
        early_exit: bool = False,
    ) -> Dict[str, Any]:
        h0, boundaries = self.stem(byte_ids)
        h0 = h0 + self.engram(h0, byte_ids)
        lanes = h0.unsqueeze(1).repeat(1, self.cfg.n_lanes, 1, 1)

        max_k = loops if loops is not None else self.cfg.max_loops
        energies: List[float] = []
        loops_executed = 0

        for _step in range(max(1, max_k)):
            loops_executed += 1
            x_dn = self.mhc_deltanet.combine_lanes(lanes)
            lanes = self.mhc_deltanet(lanes, self.deltanet(x_dn))

            x_mla = self.mhc_mla.combine_lanes(lanes)
            lanes = self.mhc_mla(lanes, self.mla(x_mla, ast_bias=ast_bias))

            x_ffn = self.mhc_ffn.combine_lanes(lanes)
            lanes = self.mhc_ffn(lanes, self.ffn(self.ffn_norm(x_ffn)))

            pooled = lanes.mean(dim=(1, 2))
            energy = float(torch.sigmoid(self.energy_head(pooled)).mean().item())
            energies.append(energy)
            if early_exit and energy <= self.cfg.halt_energy_threshold:
                break

        final_h = lanes.mean(dim=1)
        sheaf_delta = self.sheaf_head(final_h) - final_h
        verified_h = self.out_norm(final_h - 0.1 * sheaf_delta)
        mtp_states = self.mtp_head.project_states(verified_h)
        logits = self.lm_head(mtp_states[0])

        return {
            "logits": logits,
            "hidden": verified_h,
            "mtp_states": mtp_states,
            "energies": energies,
            "loops_executed": loops_executed,
            "boundaries": boundaries,
        }

    def compute_mtp_loss(self, byte_ids: torch.Tensor, ast_bias: Optional[torch.Tensor] = None) -> torch.Tensor:
        """Jointly train primary next-token + K-future speculative MTP offsets."""
        out = self.forward(byte_ids[:, :-1], ast_bias=ast_bias, early_exit=False)
        mtp_states: List[torch.Tensor] = out["mtp_states"]
        total = torch.zeros((), device=byte_ids.device, dtype=torch.float32)
        used = 0
        seq_t = mtp_states[0].shape[1]
        for offset, h_state in enumerate(mtp_states):
            # offset 0 predicts byte_ids[:, 1:], offset k predicts byte_ids[:, 1+k:]
            max_pos = seq_t - offset
            if max_pos <= 0:
                continue
            step_logits = self.lm_head(h_state[:, :max_pos, :])
            step_tgt = byte_ids[:, 1 + offset : 1 + offset + max_pos].long()
            weight = 1.0 if offset == 0 else 0.25
            total = total + weight * F.cross_entropy(
                step_logits.reshape(-1, self.cfg.vocab_size), step_tgt.reshape(-1)
            )
            used += 1
        return total / float(max(1, used))

    @torch.no_grad()
    def speculate_verify_bytes(self, prefix_ids: torch.Tensor) -> Dict[str, Any]:
        """Draft K tokens in one pass with MTP head, then verify in one parallel target pass."""
        self.eval()
        out = self.forward(prefix_ids, early_exit=False)
        mtp_states: List[torch.Tensor] = out["mtp_states"]
        drafted = [
            int(self.lm_head(st[:, -1:, :]).argmax(dim=-1).item())
            for st in mtp_states
        ]
        candidate = torch.cat(
            [prefix_ids, torch.tensor([drafted], device=prefix_ids.device, dtype=prefix_ids.dtype)],
            dim=1,
        )
        verify_out = self.forward(candidate[:, :-1], early_exit=False)
        verify_logits = verify_out["logits"][0, -len(drafted) :, :]
        target_tokens = verify_logits.argmax(dim=-1).tolist()

        accepted = 0
        for d_tok, t_tok in zip(drafted, target_tokens, strict=True):
            if d_tok == t_tok:
                accepted += 1
            else:
                break
        # At least 1 token (the verified greedy token at position 0) always advances
        accepted_tokens = drafted[:accepted] if accepted > 0 else [int(target_tokens[0])]
        return {
            "draft_tokens": drafted,
            "target_tokens": [int(x) for x in target_tokens],
            "accepted_count": max(1, accepted),
            "acceptance_ratio": round(accepted / float(max(1, len(drafted))), 3),
            "emitted_bytes": bytes(accepted_tokens),
        }

    def compute_diffusion_loss(self, clean_ids: torch.Tensor, cond_ids: torch.Tensor) -> torch.Tensor:
        """Train the 4-step continuous latent block denoiser over AST/code byte blocks."""
        out = self.forward(cond_ids, loops=2, early_exit=False)
        cond_h = out["hidden"]
        clean_emb = self.stem.byte_embed(clean_ids.long())
        t_step = int(torch.randint(0, self.cfg.diffusion_steps, (1,)).item())
        noise_scale = float(t_step + 1) / float(self.cfg.diffusion_steps)
        noisy = clean_emb + noise_scale * torch.randn_like(clean_emb)
        denoised = self.ast_diffusion.denoise_step(noisy, cond_h, step_idx=t_step)
        logits = self.lm_head(self.out_norm(denoised))
        return F.cross_entropy(logits.reshape(-1, self.cfg.vocab_size), clean_ids.reshape(-1).long())

    @torch.no_grad()
    def generate_ast_block_diffusion(
        self,
        cond_ids: torch.Tensor,
        block_len: int = 32,
        prefix_code: str = "",
        candidates: int = 3,
    ) -> Dict[str, Any]:
        """Run 4-step parallel block denoising and select best AST/bracket-valid block."""
        self.eval()
        out = self.forward(cond_ids, early_exit=False)
        cond_h = out["hidden"]
        bsz = int(cond_ids.shape[0])
        blen = min(self.ast_diffusion.max_block_len, max(1, int(block_len)))

        best_text = ""
        best_score = (-1, -10**9)
        best_bytes = b""

        for idx in range(max(1, int(candidates))):
            z = torch.randn(bsz, blen, self.cfg.d_model, device=cond_ids.device) * (0.6 if idx == 0 else 0.9)
            for s in reversed(range(self.cfg.diffusion_steps)):
                z = self.ast_diffusion.denoise_step(z, cond_h, step_idx=s)
            logits = self.lm_head(self.out_norm(z))
            toks = logits[0].argmax(dim=-1).tolist()
            raw_bytes = bytes(int(t) % 256 for t in toks)
            decoded = raw_bytes.decode("utf-8", errors="ignore")
            full = prefix_code + decoded
            ast_ok = 0
            try:
                ast.parse(full)
                ast_ok = 1
            except SyntaxError:
                ast_ok = 0
            score = (ast_ok, _bracket_balance_score(full))
            if score > best_score:
                best_score = score
                best_text = decoded
                best_bytes = raw_bytes

        return {
            "text": best_text,
            "raw_bytes": best_bytes,
            "ast_valid": bool(best_score[0]),
            "bracket_score": int(best_score[1]),
            "diffusion_steps": self.cfg.diffusion_steps,
        }

    def adapt_on_context(
        self,
        byte_ids: torch.Tensor,
        steps: int = 3,
        muon_lr: float = 0.01,
        adamw_lr: float = 1e-3,
    ) -> Dict[str, Any]:
        """Run TTT-E2E Muon fast-weight updates over an unseen context sequence."""
        if byte_ids.shape[1] < 2:
            raise ValueError("byte_ids needs at least 2 tokens for next-byte adaptation")
        opt = HybridMuonAdamW(self.named_parameters(), muon_lr=muon_lr, adamw_lr=adamw_lr)
        self.train()
        losses: List[float] = []

        inp = byte_ids[:, :-1]
        tgt = byte_ids[:, 1:].long()
        for _ in range(max(1, steps)):
            opt.zero_grad()
            out = self.forward(inp, loops=2, early_exit=False)
            loss = F.cross_entropy(out["logits"].reshape(-1, self.cfg.vocab_size), tgt.reshape(-1))
            loss.backward()
            opt.step()
            losses.append(float(loss.detach().item()))

        return {
            "before_loss": round(losses[0], 4),
            "after_loss": round(losses[-1], 4),
            "steps": len(losses),
            "optimizer": opt.state_summary(),
        }
