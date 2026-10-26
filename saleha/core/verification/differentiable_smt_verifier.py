"""
Saleha Core: Differentiable SMT Neural-Symbolic Verification Engine.

Bridges continuous neural representations with formal discrete logic constraints.
Transforms discrete First-Order Logic assertions (Array Bounds, Null Pointer Safety,
Resource Monotonicity) into continuous, backpropagatable smooth penalty profiles.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class SMTVerificationResult:
    """Outcome of a differentiable SMT verification evaluation."""
    total_penalty: float
    is_compliant: bool
    upper_bound_violations: int
    lower_bound_violations: int
    null_safety_violations: int
    diagnostics: List[str]


class PurePythonSMTSimulator:
    """
    Zero-dependency continuous SMT penalty evaluator.
    Computes smooth hinge-loss violations for program invariants.
    """

    def __init__(self, penalty_coefficient: float = 10.0, eps: float = 1e-5) -> None:
        self.penalty_coef = penalty_coefficient
        self.eps = eps

    def verify_bounds(
        self,
        predicted_bounds: List[Tuple[float, float]],  # List of (min_idx, max_idx)
        invariant_thresholds: List[float],             # Array lengths
    ) -> SMTVerificationResult:
        """
        Evaluates Array Bounds Invariant:
        For all i: 0 <= min_idx_i and max_idx_i < array_len_i.
        """
        total_penalty = 0.0
        upper_viol = 0
        lower_viol = 0
        diagnostics: List[str] = []

        for (min_idx, max_idx), array_len in zip(predicted_bounds, invariant_thresholds, strict=True):
            # Upper bound violation: max_idx >= array_len
            if max_idx >= array_len:
                upper_gap = max_idx - array_len + self.eps
                upper_viol += 1
                total_penalty += self.penalty_coef * upper_gap
                diagnostics.append(f"Upper bound violation: max_idx {max_idx:.2f} >= length {array_len:.2f}")

            # Lower bound violation: min_idx < 0
            if min_idx < 0.0:
                lower_gap = -min_idx + self.eps
                lower_viol += 1
                total_penalty += self.penalty_coef * lower_gap
                diagnostics.append(f"Lower bound violation: min_idx {min_idx:.2f} < 0")

        return SMTVerificationResult(
            total_penalty=total_penalty,
            is_compliant=(upper_viol == 0 and lower_viol == 0),
            upper_bound_violations=upper_viol,
            lower_bound_violations=lower_viol,
            null_safety_violations=0,
            diagnostics=diagnostics,
        )


def build_pytorch_differentiable_smt():
    """
    Constructs the PyTorch nn.Module for Differentiable SMT verification.
    Raises RuntimeError if PyTorch is not available.
    """
    try:
        import torch  # type: ignore
        import torch.nn as nn  # type: ignore
        import torch.nn.functional as F  # type: ignore
    except ImportError as e:
        raise RuntimeError("PyTorch is required for Differentiable SMT verification.") from e

    class _DifferentiableSMTVerifier(nn.Module):
        """
        Continuous SMT loss layer. Injects formal mathematical constraints
        directly into neural backpropagation.
        """

        def __init__(self, penalty_coefficient: float = 10.0, eps: float = 1e-5) -> None:
            super().__init__()
            self.lambda_penalty = penalty_coefficient
            self.eps = eps

        def forward(
            self,
            predicted_bounds: torch.Tensor,       # [Batch, 2] -> (min_idx, max_idx)
            invariant_thresholds: torch.Tensor,   # [Batch, 1] -> array length
            null_safety_logits: Optional[torch.Tensor] = None,  # [Batch, 1] -> margin to null
        ) -> torch.Tensor:
            min_idx = predicted_bounds[:, 0]
            max_idx = predicted_bounds[:, 1]
            array_len = invariant_thresholds.squeeze(-1)

            # Continuous relaxation of the discrete SMT constraints
            # Violation 1: max_idx >= array_len -> soft_violation = relu(max_idx - array_len)
            upper_viol = F.relu(max_idx - array_len)

            # Violation 2: min_idx < 0 -> soft_violation = relu(-min_idx)
            lower_viol = F.relu(-min_idx)

            total_penalty = torch.mean(upper_viol + lower_viol)

            # Optional Null Pointer Safety: ensures confidence margin >= 0.5
            if null_safety_logits is not None:
                null_viol = F.relu(0.5 - null_safety_logits.squeeze(-1))
                total_penalty = total_penalty + torch.mean(null_viol)

            return self.lambda_penalty * total_penalty

    return _DifferentiableSMTVerifier


__all__ = [
    "SMTVerificationResult",
    "PurePythonSMTSimulator",
    "build_pytorch_differentiable_smt",
]
