"""
Dual-Timescale Hierarchical Reasoning Core (HRM & TRM).

Implements recursive latent reasoning over dual timescales inspired by:
- Hierarchical Reasoning Model (HRM) - Guan Wang et al. (arXiv:2506.21734)
- Recursive Reasoning with Tiny Networks (TRM) - Alexia Jolicoeur-Martineau (arXiv:2510.04871)

Enables compact models to achieve frontier-level reasoning depth by running
a fast low-level worker (f_L) coupled to a slow high-level planner (f_H) with adaptive
computation time (ACT) halting, prelude anchor re-injection, and zero-context-bloat latent recursion.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


def is_torch_available() -> bool:
    """Checks whether PyTorch is installed in the active environment."""
    try:
        import torch  # type: ignore # noqa: F401
        return True
    except ImportError:
        return False


@dataclass
class DualTimescaleConfig:
    """Configuration parameters for dual-timescale recursive reasoning."""
    d_model: int = 384
    l_steps_per_h: int = 4
    max_h_segments: int = 6
    halt_threshold: float = 0.85
    learning_rate: float = 1e-4


@dataclass
class DualTimescaleOutput:
    """Output container for dual-timescale recursive reasoning."""
    final_state: Any
    intermediate_states: List[Any] = field(default_factory=list)
    segments_executed: int = 0
    halt_probabilities: List[float] = field(default_factory=list)
    converged: bool = False


class PurePythonDualTimescaleSimulator:
    """
    Pure Python algorithmic reference simulator of the Dual-Timescale HRM/TRM engine.
    Ensures mathematical contracts and loop invariants can be verified without torch.
    """

    def __init__(self, config: Optional[DualTimescaleConfig] = None) -> None:
        self.config = config or DualTimescaleConfig()

    def simulate(
        self,
        anchor_vector: List[float],
        halt_override: Optional[float] = None,
    ) -> DualTimescaleOutput:
        """Simulates hierarchical fast/slow state convergence."""
        threshold = halt_override if halt_override is not None else self.config.halt_threshold
        dim = len(anchor_vector)
        z_l = [0.0] * dim
        z_h = [0.0] * dim

        intermediates: List[List[float]] = []
        halt_probs: List[float] = []
        segments = 0
        converged = False

        for seg in range(self.config.max_h_segments):
            segments += 1
            # Inner loop: Fast worker deductions
            for _ in range(self.config.l_steps_per_h):
                z_l = [
                    math.tanh(z_l[i] * 0.5 + z_h[i] * 0.3 + anchor_vector[i] * 0.2)
                    for i in range(dim)
                ]

            # Outer loop: Slow planner shift
            z_h = [
                math.tanh(z_h[i] * 0.7 + z_l[i] * 0.3)
                for i in range(dim)
            ]
            intermediates.append(list(z_h))

            # Halting metric based on latent energy convergence
            diff = sum(abs(z_h[i] - z_l[i]) for i in range(dim)) / max(1, dim)
            prob = 1.0 / (1.0 + math.exp(-diff * 2.0))
            halt_probs.append(prob)

            if prob >= threshold:
                converged = True
                break

        return DualTimescaleOutput(
            final_state=z_h,
            intermediate_states=intermediates,
            segments_executed=segments,
            halt_probabilities=halt_probs,
            converged=converged,
        )


def build_pytorch_dual_timescale_core():
    """
    Constructs the PyTorch nn.Module for DualTimescaleReasoningCore.
    Raises RuntimeError if PyTorch is not installed in the environment.
    """
    if not is_torch_available():
        raise RuntimeError("PyTorch is required for DualTimescaleReasoningCore.")

    import torch  # type: ignore
    import torch.nn as nn  # type: ignore
    import torch.nn.functional as F  # type: ignore

    class _DualTimescaleReasoningCore(nn.Module):
        def __init__(self, config: Optional[DualTimescaleConfig] = None) -> None:
            super().__init__()
            cfg = config or DualTimescaleConfig()
            self.d_model = cfg.d_model
            self.l_steps = cfg.l_steps_per_h
            self.max_h_segments = cfg.max_h_segments
            self.halt_threshold = cfg.halt_threshold

            self.z_l_init = nn.Parameter(torch.randn(1, 1, self.d_model) * 0.02)
            self.z_h_init = nn.Parameter(torch.randn(1, 1, self.d_model) * 0.02)

            self.l_norm = nn.RMSNorm(self.d_model)
            self.l_gate = nn.Linear(self.d_model * 3, self.d_model * 2, bias=False)
            self.l_proj = nn.Linear(self.d_model, self.d_model, bias=False)

            self.h_norm = nn.RMSNorm(self.d_model)
            self.h_gate = nn.Linear(self.d_model * 2, self.d_model * 2, bias=False)
            self.h_proj = nn.Linear(self.d_model, self.d_model, bias=False)

            self.halt_head = nn.Linear(self.d_model, 1)

        def _swiglu_step(self, concat_in: torch.Tensor, gate_layer: nn.Linear, out_layer: nn.Linear) -> torch.Tensor:
            u, v = gate_layer(concat_in).chunk(2, dim=-1)
            return out_layer(F.silu(u) * v)

        def forward(
            self,
            x_anchor: torch.Tensor,
            halt_threshold: Optional[float] = None,
        ) -> DualTimescaleOutput:
            threshold = halt_threshold if halt_threshold is not None else self.halt_threshold
            b, t, d = x_anchor.shape
            if d != self.d_model:
                raise ValueError(f"Input d_model mismatch: expected {self.d_model}, got {d}")

            z_l = self.z_l_init.expand(b, t, d).clone()
            z_h = self.z_h_init.expand(b, t, d).clone()

            intermediate_states = []
            halt_probs = []
            segments_run = 0
            converged = False

            for seg in range(self.max_h_segments):
                segments_run += 1
                for k in range(self.l_steps):
                    if k < self.l_steps - 1 and self.training:
                        with torch.no_grad():
                            l_in = torch.cat([self.l_norm(z_l), z_h, x_anchor], dim=-1)
                            z_l = z_l + self._swiglu_step(l_in, self.l_gate, self.l_proj)
                    else:
                        l_in = torch.cat([self.l_norm(z_l), z_h, x_anchor], dim=-1)
                        z_l = z_l + self._swiglu_step(l_in, self.l_gate, self.l_proj)

                h_in = torch.cat([self.h_norm(z_h), self.l_norm(z_l)], dim=-1)
                z_h = z_h + self._swiglu_step(h_in, self.h_gate, self.h_proj)
                intermediate_states.append(z_h)

                prob = torch.sigmoid(self.halt_head(z_h.mean(dim=1))).mean().item()
                halt_probs.append(prob)

                if not self.training and prob >= threshold:
                    converged = True
                    break

            return DualTimescaleOutput(
                final_state=z_h,
                intermediate_states=intermediate_states,
                segments_executed=segments_run,
                halt_probabilities=halt_probs,
                converged=converged,
            )

    return _DualTimescaleReasoningCore
