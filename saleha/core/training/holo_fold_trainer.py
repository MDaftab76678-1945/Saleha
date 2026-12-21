"""Saleha Training: HoloFold Zero-Truncation Long-Context Engine.

Solves the 6 GB VRAM `MAX_LEN=384` truncation wall without sacrificing long-range
dependencies or upgrading hardware, via three fused mechanisms:

1. ASTScopeFolder: Parses source code AST/call-dependencies and compresses untouched
   helper definitions into exact signature+docstring stubs ("structural folding"),
   while preserving 100% of imports, referenced signatures, and target span code
   instead of blindly slicing at token 384.
2. TiledVocabCrossEntropy (`tiled_lm_head_loss`): Computes exact `lm_head`
   projections and Cross-Entropy gradients in small token tiles (e.g. 64 tokens)
   to drop 152k-vocab logit VRAM from multiple GB down to ~50 MB with
   mathematically identical gradients.
3. State-Carried Windowed Long-Context Training (`HoloStateWindowStepper`): Splits
   ultra-long sequences into overlapping windows with detached KV-cache state
   carryover (`past_key_values`) + folded structural anchors and Muon/AdamW steps.
   Designed so long sequences can be processed with bounded per-window memory;
   toy-model tests cover 1536 tokens, not yet benchmarked on a real 7B model.
"""

from __future__ import annotations

import ast
import hashlib
import io
import tokenize
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


@dataclass(frozen=True)
class FoldedCodeResult:
    """Result of AST dependency-preserving code compression."""

    folded_text: str
    original_chars: int
    folded_chars: int
    kept_full_symbols: Tuple[str, ...]
    folded_symbols: Tuple[str, ...]
    hdc_fingerprint: str

    @property
    def compression_ratio(self) -> float:
        return round(self.original_chars / max(1, self.folded_chars), 3)


def _extract_called_names(node: ast.AST) -> Set[str]:
    names: Set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            names.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            names.add(sub.attr)
    return names


def _extract_def_header(line: str) -> str:
    """Return the `def ...:` header portion of a single-line function definition."""
    depth = 0
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(line + "\n").readline))
    except (tokenize.TokenError, IndentationError):
        idx = line.find(":")
        return line[: idx + 1] if idx != -1 else line
    for tok in tokens:
        if tok.type != tokenize.OP:
            continue
        if tok.string in "([{":
            depth += 1
        elif tok.string in ")]}":
            depth = max(0, depth - 1)
        elif tok.string == ":" and depth == 0:
            return line[: tok.end[1]]
    return line


def _fold_function_stub(source: str, node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Collapse a function body to its exact signature + optional docstring + `...`."""
    lines = source.splitlines()
    start = node.lineno - 1
    body_line_idx = node.body[0].lineno - 1 if node.body else start + 1
    if body_line_idx <= start:
        # Single-line `def f(x): return x`: keep the header up to the body colon.
        header = _extract_def_header(lines[start]) if start < len(lines) else ""
        indent = " " * (node.col_offset + 4)
    else:
        header_lines = lines[start:body_line_idx]
        header = "\n".join(header_lines)
        raw_body = lines[body_line_idx] if body_line_idx < len(lines) else ""
        leading = raw_body[: len(raw_body) - len(raw_body.lstrip())]
        indent = leading if leading.strip() == "" and leading else " " * (node.col_offset + 4)
    doc = ast.get_docstring(node)
    if doc:
        first_doc_line = doc.strip().splitlines()[0][:80]
        return f'{header}\n{indent}"""{first_doc_line}"""\n{indent}...'
    return f"{header}\n{indent}..."


def _hdc_signature_hex(text: str, dim: int = 64) -> str:
    """Compute a compact Kanerva-style bipolar hypervector digest over 3-grams."""
    acc = np.zeros(dim, dtype=np.int32)
    clean = text.strip()
    if not clean:
        return "0" * (dim // 4)
    for i in range(0, max(1, len(clean) - 2)):
        gram = clean[i : i + 3].encode("utf-8", errors="ignore")
        digest = hashlib.blake2b(gram, digest_size=8).digest()
        bits = int.from_bytes(digest, "little")
        for b in range(dim):
            acc[b] += 1 if ((bits >> (b % 64)) & 1) else -1
    bit_bytes = bytearray(dim // 8)
    for b in range(dim):
        if acc[b] >= 0:
            bit_bytes[b // 8] |= 1 << (b % 8)
    return bytes(bit_bytes).hex()


class ASTScopeFolder:
    """Folds unreferenced/peripheral AST scopes while keeping target dependencies intact."""

    @staticmethod
    def fold_source(
        source: str,
        target_symbol: Optional[str] = None,
        char_budget: int = 1600,
    ) -> FoldedCodeResult:
        orig_len = len(source)
        if orig_len <= char_budget:
            return FoldedCodeResult(
                folded_text=source,
                original_chars=orig_len,
                folded_chars=orig_len,
                kept_full_symbols=(),
                folded_symbols=(),
                hdc_fingerprint=_hdc_signature_hex(source),
            )

        try:
            tree = ast.parse(source)
        except SyntaxError:
            # Fallback head+tail preservation when incomplete fragment won't parse
            half = max(64, (char_budget - 32) // 2)
            fallback = source[:half] + "\n# ...[folded]...\n" + source[-half:]
            return FoldedCodeResult(
                folded_text=fallback,
                original_chars=orig_len,
                folded_chars=len(fallback),
                kept_full_symbols=(),
                folded_symbols=(),
                hdc_fingerprint=_hdc_signature_hex(source),
            )

        lines = source.splitlines()
        nodes = list(tree.body)

        # Determine target node and its 1-hop called symbols
        target_node: Optional[ast.AST] = None
        if target_symbol:
            for nd in nodes:
                if getattr(nd, "name", None) == target_symbol:
                    target_node = nd
                    break
        if target_node is None:
            for nd in reversed(nodes):
                if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    target_node = nd
                    break

        priority_names: Set[str] = set()
        if target_node is not None:
            target_name = getattr(target_node, "name", None)
            if target_name:
                priority_names.add(str(target_name))
            priority_names |= _extract_called_names(target_node)

        # Render segments: always keep imports, target node, and referenced symbols
        kept_syms: List[str] = []
        folded_syms: List[str] = []
        rendered_parts: List[str] = []

        # Track whether folded output still exceeds char_budget; first pass folds non-target helpers
        for nd in nodes:
            seg = ast.get_source_segment(source, nd)
            if seg is None and hasattr(nd, "lineno") and hasattr(nd, "end_lineno"):
                seg = "\n".join(lines[nd.lineno - 1 : nd.end_lineno])
            seg = seg or ""

            is_import = isinstance(nd, (ast.Import, ast.ImportFrom))
            name = getattr(nd, "name", None)
            is_target = nd is target_node

            if is_import or is_target:
                rendered_parts.append(seg)
                if name:
                    kept_syms.append(str(name))
            elif isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if name and str(name) in priority_names and sum(len(p) for p in rendered_parts) + len(seg) < char_budget:
                    rendered_parts.append(seg)
                    kept_syms.append(str(name))
                else:
                    rendered_parts.append(_fold_function_stub(source, nd))
                    if name:
                        folded_syms.append(str(name))
            else:
                rendered_parts.append(seg)
                if name:
                    kept_syms.append(str(name))

        folded_text = "\n\n".join(p for p in rendered_parts if p)
        if len(folded_text) > char_budget and target_node is not None:
            # Second pass: fold referenced helpers too. Keep imports, target,
            # folded function stubs, and non-function module-level nodes
            # (constants, classes, assignments) so dependencies are not dropped.
            tight_parts: List[str] = []
            for nd in nodes:
                if isinstance(nd, (ast.Import, ast.ImportFrom)) or nd is target_node:
                    seg = ast.get_source_segment(source, nd) or ""
                    tight_parts.append(seg)
                elif isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    tight_parts.append(_fold_function_stub(source, nd))
                else:
                    seg = ast.get_source_segment(source, nd)
                    if seg is None and hasattr(nd, "lineno") and hasattr(nd, "end_lineno"):
                        seg = "\n".join(lines[nd.lineno - 1 : nd.end_lineno])
                    tight_parts.append(seg or "")
            folded_text = "\n\n".join(p for p in tight_parts if p)

        return FoldedCodeResult(
            folded_text=folded_text,
            original_chars=orig_len,
            folded_chars=len(folded_text),
            kept_full_symbols=tuple(kept_syms),
            folded_symbols=tuple(folded_syms),
            hdc_fingerprint=_hdc_signature_hex(source),
        )


def tiled_lm_head_loss(
    hidden_states: torch.Tensor,
    lm_head: nn.Module,
    labels: torch.Tensor,
    tile_size: int = 64,
    ignore_index: int = -100,
) -> torch.Tensor:
    """Compute exact next-token Cross-Entropy in small token tiles to save gigabytes of VRAM.

    For a [B, T, D] hidden tensor and V=152,064 vocabulary, full logits allocate
    `4 * B * T * V` bytes during fp32 CrossEntropy backward (~1.2 GB at T=2048).
    Iterating in `tile_size` slices keeps transient logit VRAM bounded by `tile_size`
    while remaining differentiable end-to-end and algebraically exact when normalized by
    active label count (plus torch checkpointing per tile when `requires_grad` holds).
    """
    if hidden_states.ndim != 3 or labels.ndim != 2:
        raise ValueError("Expected hidden_states [B, T, D] and labels [B, T]")
    if hidden_states.shape[1] < 2:
        raise ValueError("Sequence length must be >= 2 for shifted next-token loss")

    shift_h = hidden_states[:, :-1, :].contiguous()
    shift_lbl = labels[:, 1:].contiguous()
    bsz, seqlen, dim = shift_h.shape

    flat_h = shift_h.view(-1, dim)
    flat_lbl = shift_lbl.view(-1)
    valid_count = int((flat_lbl != ignore_index).sum().item())
    if valid_count == 0:
        return hidden_states.sum() * 0.0

    def _tile_ce(h_chunk: torch.Tensor, y_chunk: torch.Tensor) -> torch.Tensor:
        head_w = getattr(lm_head, "weight", None)
        h_in = h_chunk.to(head_w.dtype) if head_w is not None else h_chunk
        logits = lm_head(h_in).float()
        return F.cross_entropy(logits, y_chunk, ignore_index=ignore_index, reduction="sum")

    total_loss = torch.zeros((), device=hidden_states.device, dtype=torch.float32)
    step = max(1, int(tile_size))
    total_tokens = flat_h.shape[0]
    for start in range(0, total_tokens, step):
        end = min(total_tokens, start + step)
        h_slice = flat_h[start:end]
        y_slice = flat_lbl[start:end]
        if (y_slice != ignore_index).sum().item() == 0:
            continue
        if hidden_states.requires_grad:
            from torch.utils.checkpoint import checkpoint

            tile_sum = checkpoint(_tile_ce, h_slice, y_slice, use_reentrant=False)
        else:
            tile_sum = _tile_ce(h_slice, y_slice)
        total_loss = total_loss + tile_sum

    return total_loss / float(valid_count)


class HoloStateWindowStepper:
    """Runs long-sequence causal training across overlapping windows with detached KV carry."""

    def __init__(
        self,
        window_size: int = 512,
        overlap_tokens: int = 128,
        tile_size: int = 64,
    ) -> None:
        self.window_size = max(16, int(window_size))
        self.overlap_tokens = max(0, min(self.window_size // 2, int(overlap_tokens)))
        self.tile_size = max(8, int(tile_size))

    def split_windows(self, total_len: int) -> List[Tuple[int, int, int]]:
        """Return `(start, end, mask_prefix_tokens)` covering `0..total_len` with zero dropped tail."""
        if total_len <= self.window_size:
            return [(0, total_len, 0)]
        stride = max(1, self.window_size - self.overlap_tokens)
        windows: List[Tuple[int, int, int]] = []
        pos = 0
        while pos < total_len:
            end = min(total_len, pos + self.window_size)
            # Only pay loss on non-overlapping new tokens after window 0
            mask_prefix = 0 if pos == 0 else min(self.overlap_tokens, end - pos - 1)
            windows.append((pos, end, mask_prefix))
            if end == total_len:
                break
            pos += stride
        return windows

    @staticmethod
    def _detach_past_kv(past_kv: Any) -> Any:
        if past_kv is None:
            return None
        if isinstance(past_kv, tuple):
            return tuple(HoloStateWindowStepper._detach_past_kv(x) for x in past_kv)
        if isinstance(past_kv, list):
            return [HoloStateWindowStepper._detach_past_kv(x) for x in past_kv]
        if torch.is_tensor(past_kv):
            return past_kv.detach()
        return past_kv

    def compute_windowed_loss_and_backward(
        self,
        backbone_forward_fn: Any,
        lm_head: nn.Module,
        input_ids: torch.Tensor,
        labels: Optional[torch.Tensor] = None,
    ) -> Dict[str, Any]:
        """Run forward/backward over arbitrarily long sequences with bounded per-window VRAM."""
        lbl = labels if labels is not None else input_ids
        seqlen = int(input_ids.shape[1])
        windows = self.split_windows(seqlen)
        total_loss_val = 0.0
        n_win = len(windows)
        past_kv: Any = None

        for start, end, mask_prefix in windows:
            win_ids = input_ids[:, start:end]
            win_lbl = lbl[:, start:end].clone()
            if mask_prefix > 0:
                win_lbl[:, :mask_prefix] = -100

            hidden, next_kv = backbone_forward_fn(win_ids, past_kv)
            loss = tiled_lm_head_loss(hidden, lm_head, win_lbl, tile_size=self.tile_size) / float(n_win)
            if hidden.requires_grad:
                loss.backward()
            total_loss_val += float(loss.detach().cpu().item()) * float(n_win)
            past_kv = self._detach_past_kv(next_kv)

        return {
            "windows": n_win,
            "seq_len": seqlen,
            "mean_loss": round(total_loss_val / max(1, n_win), 4),
        }
