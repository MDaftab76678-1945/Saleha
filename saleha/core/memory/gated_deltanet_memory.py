"""
Gated DeltaNet & Householder Reflection Matrix Memory Engine.

Implements surgical memory erasure and associative recall inspired by:
- Gated Delta Networks: Improving Mamba2 with Delta Rule - Songlin Yang, Jan Kautz, Ali Hatamizadeh
  (NVIDIA Research, ICLR 2025, arXiv:2412.06464)

Surgically erases outdated variable bindings via Generalized Householder Reflection
(I - beta_t * k_t * k_t^T) in O(1) constant memory regardless of context length.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple


def is_torch_available() -> bool:
    """Checks whether PyTorch is installed in the active environment."""
    try:
        import torch  # type: ignore # noqa: F401
        return True
    except ImportError:
        return False


@dataclass
class GatedDeltaMemoryConfig:
    d_model: int = 512
    n_heads: int = 8
    head_dim: int = 64
    decay_bias: float = 2.0


class PurePythonHouseholderMemorySimulator:
    """
    Pure Python algorithmic simulator of the Gated DeltaNet Householder Memory.
    Verifies that key erasure and replacement mathematically hold without KV cache growth.
    """

    def __init__(self, key_dim: int = 8, val_dim: int = 8):
        self.key_dim = key_dim
        self.val_dim = val_dim
        # Fixed-size associative matrix memory S [val_dim, key_dim]
        self.state = [[0.0] * key_dim for _ in range(val_dim)]

    def write_and_erase(
        self,
        key: List[float],
        val: List[float],
        alpha: float = 0.95,
        beta: float = 1.0,
    ) -> List[float]:
        """
        Executes Householder step:
        1. Retrieve old binding: v_old = S_{t-1} @ k_t
        2. Decay state: S_decayed = alpha * S_{t-1}
        3. Erase old along k direction and write new value v_t with strength beta:
           S_t = S_decayed + beta * (v_t - v_old) (x) k_t^T
        """
        # Normalize key vector
        norm_k = math.sqrt(sum(x ** 2 for x in key)) or 1e-7
        k_unit = [x / norm_k for x in key]

        # 1. Retrieve old value
        v_old = [
            sum(self.state[r][c] * k_unit[c] for c in range(self.key_dim))
            for r in range(self.val_dim)
        ]

        # 2. Update state matrix
        diff = [val[r] - v_old[r] for r in range(self.val_dim)]
        for r in range(self.val_dim):
            for c in range(self.key_dim):
                self.state[r][c] = (alpha * self.state[r][c]) + (beta * diff[r] * k_unit[c])

        return v_old

    def query(self, key: List[float]) -> List[float]:
        """Queries the associative memory: readout = S @ k_unit."""
        norm_k = math.sqrt(sum(x ** 2 for x in key)) or 1e-7
        k_unit = [x / norm_k for x in key]
        return [
            sum(self.state[r][c] * k_unit[c] for c in range(self.key_dim))
            for r in range(self.val_dim)
        ]


def build_pytorch_deltanet_kernel():
    """
    Constructs PyTorch nn.Module for GatedHouseholderDeltaKernel.
    Raises RuntimeError if PyTorch is not available.
    """
    if not is_torch_available():
        raise RuntimeError("PyTorch is required for GatedHouseholderDeltaKernel.")

    import torch  # type: ignore
    import torch.nn as nn  # type: ignore
    import torch.nn.functional as F  # type: ignore

    class _GatedHouseholderDeltaKernel(nn.Module):
        """
        Core recurrence from Gated DeltaNet (ICLR 2025).
        Uses Householder reflection (I - beta_t * k_t * k_t^T) to surgically erase
        outdated key-value bindings in fixed-size matrix memory.
        """
        def __init__(self, d_model: int = 512, n_heads: int = 8, head_dim: int = 64):
            super().__init__()
            self.d_model = d_model
            self.n_heads = n_heads
            self.head_dim = head_dim

            total_dim = n_heads * head_dim
            self.qkv = nn.Linear(d_model, total_dim * 3, bias=False)
            self.alpha_proj = nn.Linear(d_model, n_heads)
            self.beta_proj = nn.Linear(d_model, n_heads)
            self.out_proj = nn.Linear(total_dim, d_model, bias=False)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            b, t, _ = x.shape
            h, k_dim = self.n_heads, self.head_dim

            q, k, v = self.qkv(x).chunk(3, dim=-1)
            q = F.normalize(q.view(b, t, h, k_dim), p=2, dim=-1)
            k = F.normalize(k.view(b, t, h, k_dim), p=2, dim=-1)
            v = v.view(b, t, h, k_dim)

            alpha = torch.sigmoid(self.alpha_proj(x)).view(b, t, h, 1, 1)
            beta = torch.sigmoid(self.beta_proj(x)).view(b, t, h, 1, 1)

            # Fixed-size matrix state S [B, H, head_dim, head_dim] (O(1) memory)
            s_mat = torch.zeros(b, h, k_dim, k_dim, device=x.device, dtype=x.dtype)
            outputs = []

            for step in range(t):
                k_t = k[:, step].unsqueeze(-1)  # [B, H, head_dim, 1]
                v_t = v[:, step].unsqueeze(-1)  # [B, H, head_dim, 1]
                q_t = q[:, step].unsqueeze(-1)  # [B, H, head_dim, 1]
                a_t = alpha[:, step]            # [B, H, 1, 1]
                b_t = beta[:, step]             # [B, H, 1, 1]

                # 1. Retrieve old value
                s_decayed = a_t * s_mat
                v_old = torch.matmul(s_decayed, k_t)

                # 2. Householder surgical erase and write
                diff = v_t - v_old
                s_mat = s_decayed + b_t * torch.matmul(diff, k_t.transpose(-2, -1))

                # 3. Readout associative memory
                o_t = torch.matmul(s_mat, q_t).squeeze(-1)
                outputs.append(o_t.reshape(b, h * k_dim))

            return self.out_proj(torch.stack(outputs, dim=1))

    return _GatedHouseholderDeltaKernel
