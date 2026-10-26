"""
H-Net: Tokenizer-Free Dynamic Byte-to-Concept Chunker Engine.

Implements end-to-end differentiable hierarchical boundary routing inspired by:
- Dynamic Chunking for End-to-End Hierarchical Sequence Modeling (H-Net)
  Sukjun Hwang, Brandon Wang, Albert Gu (CMU, arXiv:2507.07955)

Bypasses standard BPE tokenizers and their vulnerabilities by computing
adjacent byte semantic surprise and straight-through boundary extraction.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Tuple


def is_torch_available() -> bool:
    """Checks whether PyTorch is installed in the active environment."""
    try:
        import torch  # type: ignore # noqa: F401
        return True
    except ImportError:
        return False


@dataclass
class HNetChunkingOutput:
    """Output container for H-Net dynamic byte chunking."""
    concept_vectors: Any
    boundary_mask: List[int]
    compression_ratio: float
    boundary_probabilities: List[float]


class PurePythonByteChunker:
    """
    Pure Python algorithmic reference for H-Net dynamic byte chunking.
    Computes semantic distance between adjacent raw bytes and partitions into concepts.
    """

    def __init__(self, target_ratio: float = 4.0, threshold: float = 0.5):
        self.target_ratio = target_ratio
        self.threshold = threshold

    def chunk_bytes(self, raw_bytes: bytes) -> HNetChunkingOutput:
        """Partitions raw byte stream into concept boundaries."""
        if not raw_bytes:
            return HNetChunkingOutput([], [], 1.0, [])

        t = len(raw_bytes)
        boundaries: List[int] = [1]  # First byte is always a boundary
        probs: List[float] = [1.0]

        # Semantic surprise: character-type transitions (e.g. whitespace, symbol, letter, digit)
        def byte_category(b: int) -> int:
            if b in (32, 9, 10, 13):  # Whitespace
                return 0
            if (65 <= b <= 90) or (97 <= b <= 122) or b == 95:  # Identifiers / letters
                return 1
            if 48 <= b <= 57:  # Digits
                return 2
            return 3  # Operators / syntax symbols

        for i in range(1, t):
            cat_prev = byte_category(raw_bytes[i - 1])
            cat_curr = byte_category(raw_bytes[i])
            if cat_prev != cat_curr:
                p = 0.8
            else:
                p = 0.2
            probs.append(p)
            boundaries.append(1 if p >= self.threshold else 0)

        # Slice bytes into concept chunks
        chunks: List[bytes] = []
        cur_chunk: List[int] = []
        for i, b in enumerate(raw_bytes):
            if boundaries[i] == 1 and cur_chunk:
                chunks.append(bytes(cur_chunk))
                cur_chunk = [b]
            else:
                cur_chunk.append(b)
        if cur_chunk:
            chunks.append(bytes(cur_chunk))

        ratio = t / max(1, len(chunks))
        return HNetChunkingOutput(
            concept_vectors=chunks,
            boundary_mask=boundaries,
            compression_ratio=ratio,
            boundary_probabilities=probs,
        )


def build_pytorch_hnet_router():
    """
    Constructs PyTorch nn.Module for HNetDynamicChunkingRouter.
    Raises RuntimeError if PyTorch is not available.
    """
    if not is_torch_available():
        raise RuntimeError("PyTorch is required for HNetDynamicChunkingRouter.")

    import torch  # type: ignore
    import torch.nn as nn  # type: ignore
    import torch.nn.functional as F  # type: ignore

    class _HNetDynamicChunkingRouter(nn.Module):
        """
        Differentiable Byte-to-Concept Dynamic Chunker from H-Net (CMU 2025).
        Learns boundaries directly from raw byte embeddings using Cosine Dissimilarity + STE.
        """
        def __init__(self, d_model: int = 256, target_compression_ratio: float = 4.0):
            super().__init__()
            self.d_model = d_model
            self.target_ratio = target_compression_ratio
            self.byte_embedding = nn.Embedding(256, d_model)
            self.q_proj = nn.Linear(d_model, d_model, bias=False)
            self.k_proj = nn.Linear(d_model, d_model, bias=False)

        def forward(self, byte_indices: torch.Tensor):
            """
            byte_indices: [Batch, T_bytes] raw byte IDs (0..255).
            Returns: (concept_states, boundary_probs, aux_loss, dechunk_fn)
            """
            b, t = byte_indices.shape
            byte_states = self.byte_embedding(byte_indices)  # [B, T, d_model]

            q = F.normalize(self.q_proj(byte_states), dim=-1)
            k = F.normalize(self.k_proj(byte_states), dim=-1)

            # Cosine Dissimilarity between byte t and t-1
            cos_sim = (q[:, 1:, :] * k[:, :-1, :]).sum(dim=-1)  # [B, T-1]
            p_t = 0.5 * (1.0 - cos_sim)

            # First byte is always a boundary
            ones = torch.ones(b, 1, device=byte_indices.device, dtype=byte_states.dtype)
            p_boundary = torch.cat([ones, p_t], dim=1)  # [B, T]

            # Straight-Through Estimator (STE)
            hard_b = (p_boundary >= 0.5).to(byte_states.dtype)
            b_ste = hard_b + (p_boundary - p_boundary.detach())

            # Auxiliary loss to target expected compression ratio
            actual_frac = p_boundary.mean()
            target_frac = 1.0 / self.target_ratio
            aux_ratio_loss = (actual_frac - target_frac) ** 2

            # Gather concept states at boundary positions
            masked_states = byte_states * b_ste.unsqueeze(-1)

            def dechunk_to_bytes(processed_concepts: torch.Tensor) -> torch.Tensor:
                # Upsample concepts along cumulative boundary indices + residual
                chunk_ids = torch.cumsum(hard_b[0].long(), dim=0) - 1
                chunk_ids = chunk_ids.clamp(min=0, max=processed_concepts.size(1) - 1)
                upsampled = processed_concepts[:, chunk_ids, :]
                return byte_states + upsampled

            return masked_states, p_boundary, aux_ratio_loss, dechunk_to_bytes

    return _HNetDynamicChunkingRouter
