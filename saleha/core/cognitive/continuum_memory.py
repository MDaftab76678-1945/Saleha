"""Saleha Cognitive: 3-Clock Nested Learning Continuum Memory & COCONUT Latent BFS.

Implements Google DeepMind's Nested Learning / Hope Continuum Memory System
(arXiv:2512.24695) combined with Titans/MIRAS surprise gating (arXiv:2501.00663)
and Meta's COCONUT continuous latent breadth-first search:

1. Fast Clock: RadixPrefixCache for sub-millisecond multi-turn KV prefix reuse.
2. Medium Clock: Surprise-gated TTT-E2E Muon fast-weight adaptation over live
   unseen contexts when prediction surprisal exceeds threshold.
3. Slow Clock: Subprocess-verified skill consolidation of the adapted FFN weight
   delta into 4 KiB SSD pages via OctopusCartridgeBank (rejected unless the
   repair test discriminates broken from fixed code).
4. `coconut_latent_bfs`: Continuous latent-space breadth-first reasoning pruned by
   Saleha-X's execution-energy head before emitting output bytes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from saleha.core.cognitive.saleha_x import SalehaXModel
from saleha.core.platform.kv_flash_engine import RadixPrefixCache
from saleha.core.platform.octopus_cartridges import OctopusCartridgeBank
from saleha.core.training.self_healing_forge import verify_repair_in_subprocess


@dataclass(frozen=True)
class SurpriseSignal:
    """Titans/MIRAS-style information-density surprise measurement."""

    cross_entropy: float
    entropy_bits: float
    should_memorize: bool


@dataclass(frozen=True)
class ConsolidationResult:
    """Outcome of promoting a verified session skill into Slow SSD Memory."""

    promoted: bool
    cartridge_id: str
    domain: str
    reason: str
    compression_ratio: float = 0.0
    pages: Tuple[int, ...] = ()


def measure_sequence_surprise(
    model: SalehaXModel,
    byte_ids: torch.Tensor,
    threshold: float = 2.0,
) -> SurpriseSignal:
    """Compute sequence cross-entropy surprisal in `no_grad` before mutating weights."""
    if byte_ids.shape[1] < 2:
        return SurpriseSignal(cross_entropy=0.0, entropy_bits=0.0, should_memorize=False)
    was_training = model.training
    model.eval()
    try:
        with torch.no_grad():
            out = model(byte_ids[:, :-1], loops=2, early_exit=False)
            logits = out["logits"]
            ce = float(
                F.cross_entropy(
                    logits.reshape(-1, model.cfg.vocab_size),
                    byte_ids[:, 1:].reshape(-1).long(),
                ).item()
            )
    finally:
        if was_training:
            model.train()

    bits = ce / math.log(2.0)
    return SurpriseSignal(
        cross_entropy=round(ce, 4),
        entropy_bits=round(bits, 4),
        should_memorize=(ce >= threshold),
    )


class ThreeClockContinuumMemory:
    """Nested Learning 3-clock memory managing Fast Radix, Medium TTT, and Slow SSD."""

    def __init__(
        self,
        model: SalehaXModel,
        ssd_bank_path: str | Path,
        surprise_threshold: float = 2.0,
    ) -> None:
        self.model = model
        self.surprise_threshold = float(surprise_threshold)
        self.fast_radix = RadixPrefixCache(block_tokens=16, capacity_blocks=2048)
        self.bank_path = Path(ssd_bank_path)
        self.medium_updates = 0
        self.slow_promotions = 0
        # Baseline FFN weights so consolidation stores the adapted delta, not
        # an SVD of the unmodified weights.
        self._base_ffn: Dict[str, torch.Tensor] = {}
        for name, lin in (("ffn.0", self.model.ffn[0]), ("ffn.2", self.model.ffn[2])):
            if isinstance(lin, nn.Linear):
                self._base_ffn[name] = lin.weight.detach().float().cpu().clone()

    def step_fast_and_medium(
        self,
        prompt_text: str,
        byte_ids: torch.Tensor,
        ttt_steps: int = 4,
    ) -> Dict[str, Any]:
        """Query Fast Radix cache and trigger Medium TTT-E2E update iff surprise is high."""
        prefix_match = self.fast_radix.match_prefix(prompt_text)
        self.fast_radix.insert(prompt_text)

        surprise = measure_sequence_surprise(self.model, byte_ids, threshold=self.surprise_threshold)
        adapt_report: Optional[Dict[str, Any]] = None
        if surprise.should_memorize and byte_ids.shape[1] >= 4:
            adapt_report = self.model.adapt_on_context(byte_ids, steps=ttt_steps, muon_lr=0.01, adamw_lr=2e-3)
            self.medium_updates += 1

        return {
            "fast_prefix_hit_ratio": prefix_match["hit_ratio"],
            "surprise": surprise,
            "medium_adapted": adapt_report is not None,
            "adapt_report": adapt_report,
        }

    def consolidate_verified_skill(
        self,
        cartridge_id: str,
        domain: str,
        broken_code: str,
        repaired_code: str,
        test_suite: str,
        rank: int = 8,
    ) -> ConsolidationResult:
        """Consolidate the adapted FFN delta into 4 KiB SSD Slow Memory.

        Requires a discriminating subprocess proof for the repair and a
        non-zero adapted weight delta relative to the baseline captured at
        construction time; otherwise returns `promoted=False` with the reason.
        """
        ok, err = verify_repair_in_subprocess(broken_code, repaired_code, test_suite)
        if not ok:
            return ConsolidationResult(
                promoted=False,
                cartridge_id=cartridge_id,
                domain=domain,
                reason=f"Rejected from Slow Memory: {err}",
            )

        # Extract compact rank-k SVD factors of the weight delta (adapted - base).
        lora_pairs: Dict[str, Tuple[torch.Tensor, torch.Tensor]] = {}
        ffn_layers = (("ffn.0", self.model.ffn[0]), ("ffn.2", self.model.ffn[2]))
        for name, lin in ffn_layers:
            if not isinstance(lin, nn.Linear):
                continue
            base = self._base_ffn.get(name)
            if base is None:
                continue
            delta = lin.weight.detach().float().cpu() - base
            if float(delta.norm().item()) <= 1e-12:
                continue
            u, s, vh = torch.linalg.svd(delta, full_matrices=False)
            r = min(rank, int(s.numel()))
            sqrt_s = torch.sqrt(s[:r])
            mat_b = u[:, :r] * sqrt_s.unsqueeze(0)
            mat_a = sqrt_s.unsqueeze(1) * vh[:r, :]
            lora_pairs[name] = (mat_a, mat_b)

        if not lora_pairs:
            return ConsolidationResult(
                promoted=False,
                cartridge_id=cartridge_id,
                domain=domain,
                reason="Rejected from Slow Memory: no adapted FFN weight delta to consolidate",
            )

        with OctopusCartridgeBank(self.bank_path, hot_capacity_pages=64) as bank:
            rec = bank.register_lora_cartridge(
                cartridge_id=cartridge_id,
                domain=domain,
                lora_pairs=lora_pairs,
                alpha=float(rank),
                bits=4,
            )
        self.slow_promotions += 1
        return ConsolidationResult(
            promoted=True,
            cartridge_id=cartridge_id,
            domain=domain,
            reason="Subprocess-verified skill consolidated to 4 KiB SSD cartridge",
            compression_ratio=rec.compression_ratio,
            pages=rec.page_ids,
        )


@torch.no_grad()
def coconut_latent_bfs(
    model: SalehaXModel,
    prefix_ids: torch.Tensor,
    branch_k: int = 3,
    depth: int = 3,
) -> Dict[str, Any]:
    """Run breadth-first continuous latent rollouts pruned by execution energy."""
    was_training = model.training
    model.eval()
    try:
        base_out = model.forward(prefix_ids, loops=2, early_exit=False)
        cur_hidden = base_out["hidden"][:, -1:, :]  # [B, 1, D]

        # Beam entries: (energy_score, continuous_state, rolled_byte_ids)
        beam: List[Tuple[float, torch.Tensor, List[int]]] = [
            (base_out["energies"][-1], cur_hidden, [])
        ]

        for _step in range(max(1, int(depth))):
            candidates: List[Tuple[float, torch.Tensor, List[int]]] = []
            for _score, state_h, seq_bytes in beam:
                # Continuous latent perturbation probes top-k diverse trajectories cleanly
                logits = model.lm_head(state_h[:, -1, :])  # [B, V]
                top_probs, top_toks = torch.topk(torch.softmax(logits, dim=-1), k=branch_k, dim=-1)
                for b_idx in range(branch_k):
                    tok = int(top_toks[0, b_idx].item())
                    prob = float(top_probs[0, b_idx].item())
                    tok_t = torch.tensor([[tok]], device=prefix_ids.device, dtype=torch.long)
                    # Blend continuous hidden feedback (COCONUT style) with next byte stem
                    stem_emb, _ = model.stem(tok_t)
                    next_h = 0.65 * state_h + 0.35 * stem_emb
                    e = float(torch.sigmoid(model.energy_head(next_h[:, -1, :])).mean().item())
                    # Lower energy + higher probability -> better latent path
                    rank_score = e - 0.1 * math.log(max(1e-6, prob))
                    candidates.append((rank_score, next_h, seq_bytes + [tok]))

            candidates.sort(key=lambda item: item[0])
            beam = candidates[:branch_k]

        best_score, _, best_bytes = beam[0]
        return {
            "best_energy_score": round(best_score, 4),
            "latent_steps": depth,
            "beam_width": branch_k,
            "predicted_bytes": bytes(best_bytes),
        }
    finally:
        if was_training:
            model.train()
