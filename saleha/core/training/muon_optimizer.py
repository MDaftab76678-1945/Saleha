"""Saleha Training: Muon (MomentUm Orthogonalized by Newton-Schulz) Optimizer.

Implements matrix-orthogonalized momentum updates with the quintic 5-step
Newton-Schulz iteration and RMS-matched weight scaling from "Muon is Scalable
for LLM Training" (Liu et al., 2025, arXiv:2502.16982), plus `HybridMuonAdamW`
which routes 2D+ hidden/LoRA matrices to Muon and 1D/embedding/head parameters
to decoupled AdamW.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

import torch
from torch.optim import Optimizer

_NS_COEFFS: Tuple[float, float, float] = (3.4445, -4.7750, 2.0315)


@torch.no_grad()
def zeropower_via_newtonschulz5(grad: torch.Tensor, steps: int = 5) -> torch.Tensor:
    """Approximate the nearest semi-orthogonal matrix via 5 Newton-Schulz iterations."""
    if grad.ndim < 2:
        raise ValueError(f"Newton-Schulz requires >=2D tensor, got {grad.ndim}D")

    work_dtype = torch.bfloat16 if grad.device.type == "cuda" else torch.float32
    x = grad.to(dtype=work_dtype)
    transposed = False
    if x.shape[-2] > x.shape[-1]:
        x = x.transpose(-2, -1)
        transposed = True

    norm = x.norm(dim=(-2, -1), keepdim=True).clamp_min(1e-7)
    x = x / norm

    a, b, c = _NS_COEFFS
    for _ in range(max(1, steps)):
        a_mat = x @ x.transpose(-2, -1)
        b_mat = b * a_mat + c * (a_mat @ a_mat)
        x = a * x + b_mat @ x

    if transposed:
        x = x.transpose(-2, -1)
    return x.to(dtype=grad.dtype)


class Muon(Optimizer):
    """Matrix-orthogonalized momentum optimizer for 2D+ hidden and LoRA weights."""

    def __init__(
        self,
        params: Iterable[torch.nn.Parameter],
        lr: float = 0.02,
        momentum: float = 0.95,
        nesterov: bool = True,
        ns_steps: int = 5,
        weight_decay: float = 0.01,
        match_adamw_rms: bool = True,
    ) -> None:
        if lr < 0.0:
            raise ValueError(f"Invalid learning rate: {lr}")
        if not 0.0 <= momentum < 1.0:
            raise ValueError(f"Invalid momentum: {momentum}")
        defaults = dict(
            lr=lr,
            momentum=momentum,
            nesterov=nesterov,
            ns_steps=ns_steps,
            weight_decay=weight_decay,
            match_adamw_rms=match_adamw_rms,
        )
        super().__init__(params, defaults)

    @torch.no_grad()
    def step(self, closure: Optional[Any] = None) -> Optional[torch.Tensor]:
        loss = None
        if closure is not None:
            with torch.enable_grad():
                loss = closure()

        for group in self.param_groups:
            lr = float(group["lr"])
            beta = float(group["momentum"])
            nesterov = bool(group["nesterov"])
            ns_steps = int(group["ns_steps"])
            wd = float(group["weight_decay"])
            match_rms = bool(group["match_adamw_rms"])

            for p in group["params"]:
                if p.grad is None:
                    continue
                g = p.grad
                if g.ndim < 2:
                    # Graceful 1D parameter handling when passed directly to Muon
                    if wd != 0.0:
                        p.mul_(1.0 - lr * wd)
                    p.add_(g, alpha=-lr)
                    continue

                state = self.state[p]
                buf = state.get("momentum_buffer")
                if buf is None:
                    buf = torch.zeros_like(g)
                    state["momentum_buffer"] = buf

                buf.lerp_(g, 1.0 - beta)
                update = g.lerp(buf, beta) if nesterov else buf
                mat = update.reshape(update.shape[0], -1)
                ortho = zeropower_via_newtonschulz5(mat, steps=ns_steps).reshape_as(update)

                scale = 1.0
                if match_rms:
                    rows, cols = mat.shape
                    scale = 0.2 * math.sqrt(max(rows, cols))

                if wd != 0.0:
                    p.mul_(1.0 - lr * wd)
                p.add_(ortho, alpha=-lr * scale)

        return loss


class HybridMuonAdamW:
    """Split optimizer routing 2D+ matrices to Muon and 1D/vocab weights to AdamW."""

    def __init__(
        self,
        named_params: Iterable[Tuple[str, torch.nn.Parameter]],
        muon_lr: float = 0.005,
        adamw_lr: float = 3e-4,
        weight_decay: float = 0.01,
        momentum: float = 0.95,
        ns_steps: int = 5,
    ) -> None:
        muon_params: List[torch.nn.Parameter] = []
        adamw_params: List[torch.nn.Parameter] = []

        for name, p in named_params:
            if not p.requires_grad:
                continue
            lname = name.lower()
            is_vocab_or_1d = p.ndim < 2 or "embed" in lname or "lm_head" in lname or "norm" in lname
            if is_vocab_or_1d:
                adamw_params.append(p)
            else:
                muon_params.append(p)

        self.muon_count = len(muon_params)
        self.adamw_count = len(adamw_params)
        self.muon: Optional[Muon] = (
            Muon(muon_params, lr=muon_lr, momentum=momentum, ns_steps=ns_steps, weight_decay=weight_decay)
            if muon_params
            else None
        )
        self.adamw: Optional[torch.optim.AdamW] = (
            torch.optim.AdamW(adamw_params, lr=adamw_lr, betas=(0.9, 0.95), weight_decay=weight_decay)
            if adamw_params
            else None
        )

    def zero_grad(self, set_to_none: bool = True) -> None:
        if self.muon is not None:
            self.muon.zero_grad(set_to_none=set_to_none)
        if self.adamw is not None:
            self.adamw.zero_grad(set_to_none=set_to_none)

    def step(self) -> None:
        if self.muon is not None:
            self.muon.step()
        if self.adamw is not None:
            self.adamw.step()

    def state_summary(self) -> Dict[str, Any]:
        return {
            "muon_tensors": self.muon_count,
            "adamw_tensors": self.adamw_count,
        }
