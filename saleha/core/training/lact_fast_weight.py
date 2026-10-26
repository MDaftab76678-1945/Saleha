"""
Large-Chunk Test-Time Training (LaCT) & MesaNet Fast-Weight Engine.

Implements in-forward-pass Test-Time Training (TTT) with Newton-Schulz matrix
orthogonalization (Muon optimizer) inspired by:
- Test-Time Training Done Right (LaCT) - Tianyuan Zhang et al. (arXiv:2505.23884)
- MesaNet: Sequence Modeling by Locally Optimal Test-Time Training - Johannes von Oswald et al. (arXiv:2506.05233)

Allows processing 1M+ tokens into a compact, non-linear SwiGLU fast-weight memory
without KV cache bloat, maintaining orthogonal stability via polynomial Newton-Schulz iterations.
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


def newton_schulz_orthogonalize_py(matrix: List[List[float]], steps: int = 5) -> List[List[float]]:
    """
    Pure Python polynomial Newton-Schulz iteration to approximate polar decomposition G -> U V^T.
    Normalizes spectral norm and computes X_{k+1} = a*X + b*(X X^T)X + c*(X X^T)^2 X.
    """
    rows = len(matrix)
    cols = len(matrix[0]) if rows > 0 else 0
    if rows == 0 or cols == 0:
        return matrix

    # Frobenius norm
    frob = math.sqrt(sum(matrix[r][c] ** 2 for r in range(rows) for c in range(cols)))
    scale = max(frob, 1e-7)
    x = [[matrix[r][c] / scale for c in range(cols)] for r in range(rows)]

    a, b, c_coef = 3.4445, -4.7750, 2.0315

    def matmul(m1: List[List[float]], m2: List[List[float]]) -> List[List[float]]:
        r1, c1, c2 = len(m1), len(m1[0]), len(m2[0])
        res = [[0.0] * c2 for _ in range(r1)]
        for i in range(r1):
            for k in range(c1):
                m1_ik = m1[i][k]
                if abs(m1_ik) > 1e-12:
                    for j in range(c2):
                        res[i][j] += m1_ik * m2[k][j]
        return res

    def transpose(m: List[List[float]]) -> List[List[float]]:
        return [[m[j][i] for j in range(len(m))] for i in range(len(m[0]))]

    for _ in range(steps):
        xt = transpose(x)
        x_xt = matmul(x, xt)  # [rows, rows]
        x_xt_2 = matmul(x_xt, x_xt)  # [rows, rows]
        
        # B = b * (x x^T) + c * (x x^T)^2
        b_mat = [
            [b * x_xt[i][j] + c_coef * x_xt_2[i][j] for j in range(rows)]
            for i in range(rows)
        ]
        b_x = matmul(b_mat, x)
        x = [
            [a * x[i][j] + b_x[i][j] for j in range(cols)]
            for i in range(rows)
        ]

    return x


def build_pytorch_lact_layer():
    """
    Constructs PyTorch nn.Module for LaCTMuonFastWeightLayer.
    Raises RuntimeError if PyTorch is not available.
    """
    if not is_torch_available():
        raise RuntimeError("PyTorch is required for LaCTMuonFastWeightLayer.")

    import torch  # type: ignore
    import torch.nn as nn  # type: ignore
    import torch.nn.functional as F  # type: ignore

    def newton_schulz_orthogonalize(g: torch.Tensor, steps: int = 5) -> torch.Tensor:
        """
        Zero-SVD GPU Tensor-Core Orthogonalization (Muon & LaCT).
        Maps gradient matrix G to closest orthogonal matrix U * V^T using
        X_{k+1} = a*X_k + b*(X_k X_k^T)X_k + c*(X_k X_k^T)^2 X_k.
        """
        a, b, c = (3.4445, -4.7750, 2.0315)
        x = g.bfloat16() if (g.is_cuda and torch.cuda.is_bf16_supported()) else g.float()
        norm = x.norm(dim=(-2, -1), keepdim=True).clamp(min=1e-7)
        x = x / norm

        transpose_flag = x.size(-2) > x.size(-1)
        if transpose_flag:
            x = x.transpose(-2, -1)

        for _ in range(steps):
            a_mat = x @ x.transpose(-2, -1)
            b_mat = b * a_mat + c * (a_mat @ a_mat)
            x = a * x + b_mat @ x

        if transpose_flag:
            x = x.transpose(-2, -1)
        return x.to(g.dtype)

    class _LaCTMuonFastWeightLayer(nn.Module):
        """
        Large-Chunk Test-Time Training (LaCT) with Newton-Schulz Orthogonalized Fast Weights.
        Updates fast weight memories inside the forward pass across chunks.
        """
        def __init__(self, d_model: int = 512, fast_rank: int = 128, chunk_size: int = 64):
            super().__init__()
            self.d_model = d_model
            self.fast_rank = fast_rank
            self.chunk_size = chunk_size

            self.proj_q = nn.Linear(d_model, fast_rank, bias=False)
            self.proj_k = nn.Linear(d_model, fast_rank, bias=False)
            self.proj_v = nn.Linear(d_model, fast_rank, bias=False)
            self.proj_out = nn.Linear(fast_rank, d_model, bias=False)

            self.w1_init = nn.Parameter(torch.randn(fast_rank, fast_rank) * 0.02)
            self.w2_init = nn.Parameter(torch.randn(fast_rank, fast_rank) * 0.02)
            self.lr_gate = nn.Parameter(torch.tensor(0.15))

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            b, t, d = x.shape
            if t % self.chunk_size != 0:
                # Pad to chunk size multiple if needed
                pad_len = (self.chunk_size - (t % self.chunk_size)) % self.chunk_size
                if pad_len > 0:
                    x = F.pad(x, (0, 0, 0, pad_len))
                    t = x.shape[1]

            num_chunks = t // self.chunk_size
            q = F.normalize(self.proj_q(x), dim=-1).view(b, num_chunks, self.chunk_size, self.fast_rank)
            k = F.normalize(self.proj_k(x), dim=-1).view(b, num_chunks, self.chunk_size, self.fast_rank)
            v = self.proj_v(x).view(b, num_chunks, self.chunk_size, self.fast_rank)

            w1 = self.w1_init.unsqueeze(0).expand(b, -1, -1).clone()
            w2 = self.w2_init.unsqueeze(0).expand(b, -1, -1).clone()
            momentum_buf1 = torch.zeros_like(w1)
            momentum_buf2 = torch.zeros_like(w2)

            out_chunks = []
            for c in range(num_chunks):
                q_c, k_c, v_c = q[:, c], k[:, c], v[:, c]

                # 1. Read from fast memory
                hidden_q = F.silu(torch.bmm(q_c, w1))
                readout = torch.bmm(hidden_q, w2)
                out_chunks.append(readout)

                # 2. Compute analytical chunk gradient
                act_k = torch.bmm(k_c, w1)
                silu_k = F.silu(act_k)
                pred_v = torch.bmm(silu_k, w2)
                err = (pred_v - v_c) / self.chunk_size
                grad_w2 = torch.bmm(silu_k.transpose(1, 2), err)

                sig = torch.sigmoid(act_k)
                dsilu = sig * (1.0 + act_k * (1.0 - sig))
                d_act = torch.bmm(err, w2.transpose(1, 2)) * dsilu
                grad_w1 = torch.bmm(k_c.transpose(1, 2), d_act)

                # 3. Muon in-forward update
                momentum_buf1 = 0.9 * momentum_buf1 + grad_w1
                momentum_buf2 = 0.9 * momentum_buf2 + grad_w2

                ortho_g1 = newton_schulz_orthogonalize(momentum_buf1, steps=4)
                ortho_g2 = newton_schulz_orthogonalize(momentum_buf2, steps=4)

                w1 = w1 - self.lr_gate * ortho_g1
                w2 = w2 - self.lr_gate * ortho_g2

            merged = torch.cat(out_chunks, dim=1)[:, :x.shape[1], :]
            return x[:, :x.shape[1], :] + self.proj_out(merged)

    return _LaCTMuonFastWeightLayer
