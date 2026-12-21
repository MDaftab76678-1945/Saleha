"""Saleha Training: Z3 Counterexample + HoloFold + Muon Self-Healing Weight Forge.

Closes the local training loop physically:
1. Synthesizes concrete edge-case probe inputs with Z3 SMT solving for
   recognized bug signatures (unary arithmetic, index bounds, boundary guards).
   These are heuristic probe inputs, not a proof about arbitrary program
   semantics: the SMT constraints encode the signature, not the whole program.
2. Verifies both the broken failure and the candidate repair inside an isolated
   Python subprocess (`sys.executable -I -B`) -- never trusts unexecuted repairs.
3. Folds the verified repair prompt via `ASTScopeFolder` and runs a short
   `HybridMuonAdamW` / `tiled_lm_head_loss` fitting pass on the model weights.
   Changes persist only when the caller saves the model; no downstream
   retention is claimed.
"""

from __future__ import annotations

import ast
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import torch
import torch.nn as nn
import z3

from saleha.core.training.holo_fold_trainer import ASTScopeFolder, tiled_lm_head_loss
from saleha.core.training.muon_optimizer import HybridMuonAdamW


@dataclass(frozen=True)
class Z3Counterexample:
    """Concrete edge-case counterexample discovered via Z3 SMT solving."""

    domain: str
    description: str
    inputs: Dict[str, Any]
    expected_property: str


@dataclass(frozen=True)
class ForgeReceipt:
    """Physical evidence returned after a complete self-healing forge cycle."""

    verified_fix: bool
    counterexamples_found: int
    folded_chars: int
    before_loss: float
    after_loss: float
    steps_run: int
    error: str = ""


_ARITH_CUES = ("eval", "expr", "unary", "negat", "precedence", "pop from empty", "parse_math", "arithmetic")
_INDEX_CUES = ("index", "keyerror", "out of bounds", "out-of-range", "out of range", "json", "resolve_path", "nested", "path")
_BOUNDARY_CUES = ("empty", "zero", "negative", "boundary", "none", "null", "guard", "range")


def synthesize_z3_counterexamples(error_msg: str, broken_code: str) -> List[Z3Counterexample]:
    """Solve small Z3 constraints for recognized bug signatures to suggest probe inputs.

    The constraints are heuristic templates selected by cues in the error message
    and broken code; they do not encode the program's full semantics.
    """
    examples: List[Z3Counterexample] = []
    lower_err = (error_msg or "").lower()
    lower_code = (broken_code or "").lower()
    text = f"{lower_code}\n{lower_err}"

    # 1. Arithmetic / unary negation / operator precedence signatures
    if any(cue in text for cue in _ARITH_CUES):
        s = z3.Solver()
        a, b = z3.Ints("a b")
        s.add(a >= 1, a <= 5, b <= -1, b >= -5, a * b < 0)
        if s.check() == z3.sat:
            m = s.model()
            va, vb = m[a].as_long(), m[b].as_long()
            examples.append(
                Z3Counterexample(
                    domain="unary_arithmetic",
                    description=f"Unary negative operand next to binary operator: {va} * ({va} + {vb})",
                    inputs={"a": va, "b": vb, "expr": f"{va} * ({va} + {vb})"},
                    expected_property=f"result == {va * (va + vb)}",
                )
            )

    # 2. Index / path bounds signatures
    if any(cue in text for cue in _INDEX_CUES) or "[" in lower_code:
        s = z3.Solver()
        idx, arr_len = z3.Ints("idx arr_len")
        s.add(arr_len >= 1, arr_len <= 4, idx >= arr_len, idx <= 6)
        if s.check() == z3.sat:
            m = s.model()
            examples.append(
                Z3Counterexample(
                    domain="nested_index_bounds",
                    description="Out-of-bounds vs chained multi-bracket list traversal k[0][1]",
                    inputs={"arr_len": m[arr_len].as_long(), "idx": m[idx].as_long()},
                    expected_property="safe traversal returns default on out-of-bounds and resolves k[0][1]",
                )
            )

    # 3. Boundary guard solver: emit when it is relevant or when nothing matched
    if not examples or any(cue in text for cue in _BOUNDARY_CUES):
        s = z3.Solver()
        n = z3.Int("n")
        s.add(n <= 0, n >= -3)
        if s.check() == z3.sat:
            m = s.model()
            examples.append(
                Z3Counterexample(
                    domain="boundary_guard",
                    description="Non-positive boundary input guard",
                    inputs={"n": m[n].as_long()},
                    expected_property="handles empty, zero, and negative inputs without raising",
                )
            )

    return examples


def verify_repair_in_subprocess(
    broken_code: str,
    repaired_code: str,
    test_suite: str,
    timeout_sec: float = 10.0,
) -> Tuple[bool, str]:
    """Prove tests fail on `broken_code` AND pass on `repaired_code` cleanly."""
    try:
        ast.parse(repaired_code)
    except SyntaxError as exc:
        return False, f"SyntaxError in repaired_code: {exc}"

    def _run_code(src: str) -> Tuple[Optional[int], str]:
        script = f"{src}\n\n{test_suite}\nprint('__FORGE_VERIFIED__')\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "forge_check.py"
            path.write_text(script, encoding="utf-8")
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", "-B", str(path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_sec,
                    cwd=tmp,
                )
            except subprocess.TimeoutExpired:
                return None, f"timed out after {timeout_sec}s"
            out = (proc.stderr or proc.stdout or "").strip()
            return proc.returncode, out

    rc_broken, broken_out = _run_code(broken_code)
    if rc_broken is None:
        return False, f"broken_code {broken_out}"
    if rc_broken == 0:
        return False, "Non-discriminating test_suite: broken_code passed tests"

    rc_fixed, fixed_out = _run_code(repaired_code)
    if rc_fixed is None:
        return False, f"repaired_code {fixed_out}"
    if rc_fixed != 0 or "__FORGE_VERIFIED__" not in fixed_out:
        return False, f"repaired_code failed tests: {fixed_out[-300:]}"

    return True, ""


class SelfHealingWeightForge:
    """Trains a fast Muon + HoloFold repair update after Z3 & subprocess proof."""

    def __init__(self, char_budget: int = 1600, tile_size: int = 32) -> None:
        self.char_budget = max(256, int(char_budget))
        self.tile_size = max(8, int(tile_size))

    def build_repair_prompt_pair(
        self,
        broken_code: str,
        repaired_code: str,
        error_msg: str,
        target_symbol: Optional[str] = None,
    ) -> Tuple[str, List[Z3Counterexample]]:
        cexs = synthesize_z3_counterexamples(error_msg, broken_code)
        folded = ASTScopeFolder.fold_source(
            broken_code, target_symbol=target_symbol, char_budget=self.char_budget
        )
        cex_summary = "\n".join(f"# Z3-CEX [{c.domain}]: {c.description} ({c.expected_property})" for c in cexs)
        sample_text = (
            f"[BUGGY CODE | HDC={folded.hdc_fingerprint[:8]}]\n{folded.folded_text}\n"
            f"[FAILURE]\n{error_msg.strip()}\n"
            f"{cex_summary}\n"
            f"[VERIFIED REPAIR]\n{repaired_code.strip()}\n"
        )
        return sample_text, cexs

    def forge_weights(
        self,
        model: nn.Module,
        backbone_fn: Any,
        lm_head: nn.Module,
        token_ids: Optional[torch.Tensor],
        broken_code: str,
        repaired_code: str,
        test_suite: str,
        error_msg: str = "",
        target_symbol: Optional[str] = None,
        steps: int = 5,
        muon_lr: float = 0.01,
        adamw_lr: float = 1e-3,
        encode_fn: Optional[Callable[[str], torch.Tensor]] = None,
    ) -> ForgeReceipt:
        """Verify the repair, then run a short Muon + tiled-CE fit on the folded prompt.

        When `token_ids` is None the training tokens come from `sample_text`
        (byte ids modulo the lm_head vocabulary, or `encode_fn` if supplied).
        This is a short fitting pass only; persistence requires saving the model.
        """
        sample_text, cexs = self.build_repair_prompt_pair(
            broken_code=broken_code,
            repaired_code=repaired_code,
            error_msg=error_msg,
            target_symbol=target_symbol,
        )
        ok, verify_err = verify_repair_in_subprocess(broken_code, repaired_code, test_suite)
        if not ok:
            return ForgeReceipt(
                verified_fix=False,
                counterexamples_found=len(cexs),
                folded_chars=len(sample_text),
                before_loss=0.0,
                after_loss=0.0,
                steps_run=0,
                error=verify_err,
            )

        if token_ids is None:
            if encode_fn is not None:
                token_ids = encode_fn(sample_text)
            else:
                vocab = int(getattr(lm_head, "out_features", 256) or 256)
                raw = sample_text.encode("utf-8", errors="ignore")[: max(2, self.char_budget)]
                token_ids = torch.tensor([[b % vocab for b in raw]], dtype=torch.long)
        if token_ids.ndim != 2 or token_ids.shape[1] < 2:
            return ForgeReceipt(
                verified_fix=True,
                counterexamples_found=len(cexs),
                folded_chars=len(sample_text),
                before_loss=0.0,
                after_loss=0.0,
                steps_run=0,
                error="Training not run: token_ids must be a [B, T] tensor with T >= 2",
            )

        was_training = model.training
        opt = HybridMuonAdamW(model.named_parameters(), muon_lr=muon_lr, adamw_lr=adamw_lr)
        model.train()
        losses: List[float] = []
        try:
            for _ in range(max(1, int(steps))):
                opt.zero_grad()
                hidden = backbone_fn(token_ids)
                loss = tiled_lm_head_loss(hidden, lm_head, token_ids, tile_size=self.tile_size)
                loss.backward()
                opt.step()
                losses.append(float(loss.detach().cpu().item()))
        finally:
            model.train(was_training)

        return ForgeReceipt(
            verified_fix=True,
            counterexamples_found=len(cexs),
            folded_chars=len(sample_text),
            before_loss=round(losses[0], 4),
            after_loss=round(losses[-1], 4),
            steps_run=len(losses),
        )
