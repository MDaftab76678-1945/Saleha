"""
Saleha Core: CGFuse GNN-Transformer Layered Fusion & Cross-Graph Matching Engine.

Fuses Graph Neural Network (GNN) structural message-passing with Transformer
global self-attention via token-level gated fusion. Implements Cross-Graph
Attention difference metrics and symmetric InfoNCE contrastive loss for
Type-4 semantic clone detection and cross-language translation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class CloneMatchResult:
    """Outcome of a Type-4 semantic clone detection analysis."""
    similarity_score: float
    is_semantic_clone: bool
    cross_graph_discrepancy: float
    diagnostics: List[str]


class PurePythonInfoNCESimulator:
    """
    Zero-dependency InfoNCE contrastive loss simulator.
    """

    def __init__(self, temperature: float = 0.07) -> None:
        self.temperature = temperature

    def compute_cosine_similarity(self, u: List[float], v: List[float]) -> float:
        norm_u = math.sqrt(sum(x * x for x in u)) or 1e-9
        norm_v = math.sqrt(sum(y * y for y in v)) or 1e-9
        dot = sum(x * y for x, y in zip(u, v, strict=True))
        return dot / (norm_u * norm_v)

    def compute_loss(
        self,
        embeddings_g1: List[List[float]],
        embeddings_g2: List[List[float]],
    ) -> float:
        """
        Computes symmetric InfoNCE loss across positive pairs in a batch.
        """
        batch_size = len(embeddings_g1)
        if batch_size == 0:
            return 0.0

        # Similarity matrix [batch_size, batch_size]
        sim_matrix: List[List[float]] = []
        for i in range(batch_size):
            row: List[float] = []
            for j in range(batch_size):
                sim = self.compute_cosine_similarity(embeddings_g1[i], embeddings_g2[j]) / self.temperature
                row.append(sim)
            sim_matrix.append(row)

        total_loss = 0.0
        # g1 to g2 cross entropy
        for i in range(batch_size):
            row = sim_matrix[i]
            max_val = max(row)
            exp_sum = sum(math.exp(val - max_val) for val in row)
            log_prob = (row[i] - max_val) - math.log(max(1e-9, exp_sum))
            total_loss -= log_prob

        # g2 to g1 cross entropy
        for j in range(batch_size):
            col = [sim_matrix[i][j] for i in range(batch_size)]
            max_val = max(col)
            exp_sum = sum(math.exp(val - max_val) for val in col)
            log_prob = (col[j] - max_val) - math.log(max(1e-9, exp_sum))
            total_loss -= log_prob

        return total_loss / (2.0 * batch_size)


def build_pytorch_cgfuse_components():
    """
    Constructs PyTorch nn.Modules for CGFuse and InfoNCE.
    Raises RuntimeError if PyTorch is not available.
    """
    try:
        import torch  # type: ignore
        import torch.nn as nn  # type: ignore
        import torch.nn.functional as F  # type: ignore
    except ImportError as e:
        raise RuntimeError("PyTorch is required for CGFuse and InfoNCE components.") from e

    class _InfoNCELoss(nn.Module):
        """Symmetric InfoNCE contrastive loss for code embeddings."""

        def __init__(self, temperature: float = 0.07) -> None:
            super().__init__()
            self.temperature = temperature

        def forward(self, emb1: torch.Tensor, emb2: torch.Tensor) -> torch.Tensor:
            emb1 = F.normalize(emb1, p=2, dim=-1)
            emb2 = F.normalize(emb2, p=2, dim=-1)
            batch_size = emb1.size(0)

            logits = torch.matmul(emb1, emb2.T) / self.temperature
            labels = torch.arange(batch_size, dtype=torch.long, device=emb1.device)

            loss_1_to_2 = F.cross_entropy(logits, labels)
            loss_2_to_1 = F.cross_entropy(logits.T, labels)
            return (loss_1_to_2 + loss_2_to_1) / 2.0

    class _CGFuseLayer(nn.Module):
        """
        Layered GNN-Transformer token-level gated fusion layer.
        Combines structural neighborhood message-passing with global attention.
        """

        def __init__(self, d_model: int, n_heads: int = 4) -> None:
            super().__init__()
            self.d_model = d_model
            # GNN message passing projection (linear graph conv proxy)
            self.gnn_conv = nn.Linear(d_model, d_model)
            # Global Transformer multi-head attention
            self.attn = nn.MultiheadAttention(embed_dim=d_model, num_heads=n_heads, batch_first=True)
            # Gated fusion network
            self.gate = nn.Sequential(
                nn.Linear(d_model * 2, d_model),
                nn.Sigmoid(),
            )
            self.norm = nn.LayerNorm(d_model)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            """
            x: [Batch, Seq_Len, d_model]
            """
            # 1. GNN phase
            h_gnn = F.relu(self.gnn_conv(x))

            # 2. Transformer global attention phase
            h_attn, _ = self.attn(h_gnn, h_gnn, h_gnn)

            # 3. Gated token-level fusion
            gate_input = torch.cat([h_gnn, h_attn], dim=-1)
            z = self.gate(gate_input)
            fused = (1.0 - z) * h_gnn + z * h_attn

            return self.norm(fused + x)

    class _CrossGraphAttentionMatcher(nn.Module):
        """
        Calculates cross-graph attention discrepancy vector: (h_{v_i} - mu_{v_i}).
        """

        def __init__(self, d_model: int) -> None:
            super().__init__()
            self.d_model = d_model

        def forward(self, g1: torch.Tensor, g2: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
            """
            g1: [Batch, N1, d_model]
            g2: [Batch, N2, d_model]
            """
            # Cross similarity: [Batch, N1, N2]
            sim = torch.bmm(g1, g2.transpose(1, 2)) / math.sqrt(self.d_model)
            attn_weights = F.softmax(sim, dim=-1)

            # Cross context vectors mu: [Batch, N1, d_model]
            mu = torch.bmm(attn_weights, g2)
            # Structural discrepancy
            diff = g1 - mu
            discrepancy_score = torch.mean(torch.norm(diff, p=2, dim=-1))
            return diff, discrepancy_score

    return _InfoNCELoss, _CGFuseLayer, _CrossGraphAttentionMatcher


__all__ = [
    "CloneMatchResult",
    "PurePythonInfoNCESimulator",
    "build_pytorch_cgfuse_components",
]
