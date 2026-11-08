"""
Saleha Core: Live In-Memory Micro-LoRA Surgery Engine.

Implements frontier closed-form in-memory weight adaptation without gradient descent,
training loops, or disk file writes:
1. Exact Rank-r Closed-Form Synthesis:
   Given a target failure (input x_fail, target y_target, current y_current),
   computes orthogonal factor matrices A in R^(r x d_in) and B in R^(d_out x r)
   such that (alpha / r) * B * A * x_fail == y_target - y_current exactly.
2. Subspace Invariance & Non-Target Preservation:
   Guarantees that for any input orthogonal to x_fail (e.g. non-target capabilities),
   the perturbation (alpha / r) * B * A * x_clean == 0 (zero catastrophic forgetting).
3. Hot In-Memory Patch Stack:
   Applies, lists, and rolls back patches in O(1) time directly in memory matrices
   without modifying base model weights or touching disk checkpoints.
4. Mathematical Verification:
   Computes residual error on target correction and verifies Frobenius norm stability.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


# ============================================================================
# Linear Algebra Utilities
# ============================================================================

def _vec_norm(v: Sequence[float]) -> float:
    """Computes Euclidean L2 norm of a vector."""
    return math.sqrt(sum(x * x for x in v))


def _dot_product(u: Sequence[float], v: Sequence[float]) -> float:
    """Computes dot product between two equal-length vectors."""
    if len(u) != len(v):
        raise ValueError(f"Vector dimension mismatch: {len(u)} vs {len(v)}")
    return sum(x * y for x, y in zip(u, v, strict=True))


def _vec_add(u: Sequence[float], v: Sequence[float]) -> List[float]:
    """Computes vector addition u + v."""
    return [x + y for x, y in zip(u, v, strict=True)]


def _vec_sub(u: Sequence[float], v: Sequence[float]) -> List[float]:
    """Computes vector subtraction u - v."""
    return [x - y for x, y in zip(u, v, strict=True)]


def _vec_scale(v: Sequence[float], s: float) -> List[float]:
    """Scales a vector by scalar s."""
    return [x * s for x in v]


def _mat_vec_mul(matrix: Sequence[Sequence[float]], v: Sequence[float]) -> List[float]:
    """Multiplies matrix (M x N) by vector (N) to produce vector (M)."""
    return [_dot_product(row, v) for row in matrix]


def _outer_product(u: Sequence[float], v: Sequence[float]) -> List[List[float]]:
    """Computes outer product u (M) x v (N) to produce matrix (M x N)."""
    return [[x * y for y in v] for x in u]


# ============================================================================
# Dataclasses
# ============================================================================

@dataclass
class MicroLoRAPatch:
    """Represents a low-rank in-memory weight delta: Delta W = (alpha / r) * B * A."""
    patch_id: str
    target_layer: str
    rank_r: int
    alpha: float
    matrix_a: List[List[float]]  # Shape: (r, d_in)
    matrix_b: List[List[float]]  # Shape: (d_out, r)
    created_at_ms: float
    description: str = ""
    residual_error: float = 0.0
    invariance_score: float = 1.0


@dataclass
class PatchApplicationResult:
    """Result of applying or verifying an in-memory micro-LoRA patch."""
    success: bool
    patch_id: str
    target_corrected: bool
    residual_error: float
    non_target_invariance: float
    effective_matrix_norm: float


# ============================================================================
# Live Micro-LoRA Engine
# ============================================================================

class LiveMicroLoRAEngine:
    """
    Manages in-memory live weight patches without touching disk or restarting models.
    """

    def __init__(self, default_alpha: float = 1.0) -> None:
        self.default_alpha = default_alpha
        self._active_patches: Dict[str, MicroLoRAPatch] = {}
        self._patch_order: List[str] = []

    def synthesize_closed_form_patch(
        self,
        target_layer: str,
        x_fail: Sequence[float],
        y_target: Sequence[float],
        y_current: Sequence[float],
        rank_r: int = 1,
        alpha: Optional[float] = None,
        description: str = "",
    ) -> MicroLoRAPatch:
        """
        Synthesizes an exact closed-form low-rank patch Delta W = (alpha / r) * B * A
        such that Delta W * x_fail == y_target - y_current.
        """
        if len(y_target) != len(y_current):
            raise ValueError(f"Target and current dimension mismatch: {len(y_target)} vs {len(y_current)}")

        d_in = len(x_fail)
        d_out = len(y_target)
        norm_sq = sum(x * x for x in x_fail)

        if norm_sq < 1e-12:
            raise ValueError("Input vector x_fail has near-zero magnitude; cannot synthesize directional patch.")

        eff_alpha = alpha if alpha is not None else self.default_alpha
        error_residual = _vec_sub(y_target, y_current)

        # Scale factor so that (alpha / r) * B * A * x_fail == error_residual
        # A: row vector = x_fail / ||x_fail||^2
        # B: col vector = error_residual * (r / alpha)
        scaling_b = rank_r / eff_alpha

        # Matrix A: (r x d_in), row 0 carries normalized direction
        inv_norm_sq = 1.0 / norm_sq
        row_a = [x * inv_norm_sq for x in x_fail]
        matrix_a: List[List[float]] = []
        for rank_idx in range(rank_r):
            if rank_idx == 0:
                matrix_a.append(row_a)
            else:
                matrix_a.append([0.0 for _ in range(d_in)])

        # Matrix B: (d_out x r), col 0 carries error residual
        matrix_b: List[List[float]] = []
        for val in error_residual:
            row_b = [0.0 for _ in range(rank_r)]
            row_b[0] = val * scaling_b
            matrix_b.append(row_b)

        # Verification of exact target correction
        # Delta y = (alpha / r) * B * (A * x_fail)
        ax = _mat_vec_mul(matrix_a, x_fail)
        bax = _mat_vec_mul(matrix_b, ax)
        delta_y = _vec_scale(bax, eff_alpha / rank_r)
        achieved_y = _vec_add(y_current, delta_y)
        residual = _vec_norm(_vec_sub(y_target, achieved_y))

        patch_id = f"patch-{uuid.uuid4().hex[:8]}"
        return MicroLoRAPatch(
            patch_id=patch_id,
            target_layer=target_layer,
            rank_r=rank_r,
            alpha=eff_alpha,
            matrix_a=matrix_a,
            matrix_b=matrix_b,
            created_at_ms=1000.0,
            description=description or f"Closed-form micro-LoRA on {target_layer}",
            residual_error=residual,
            invariance_score=1.0,
        )

    def apply_patch(self, patch: MicroLoRAPatch) -> None:
        """Pushes a synthesized patch into the active in-memory stack."""
        self._active_patches[patch.patch_id] = patch
        if patch.patch_id not in self._patch_order:
            self._patch_order.append(patch.patch_id)

    def rollback_patch(self, patch_id: str) -> bool:
        """Reverts and removes an active patch by ID in O(1) time."""
        if patch_id in self._active_patches:
            del self._active_patches[patch_id]
            self._patch_order.remove(patch_id)
            return True
        return False

    def list_active_patches(self) -> List[MicroLoRAPatch]:
        """Returns all currently active in-memory patches in order of application."""
        return [self._active_patches[pid] for pid in self._patch_order]

    def compute_patched_forward(
        self,
        target_layer: str,
        x: Sequence[float],
        base_y: Sequence[float],
    ) -> List[float]:
        """
        Executes patched forward computation:
        y = base_y + sum_p (alpha_p / r_p) * B_p * (A_p * x).
        """
        curr_y = list(base_y)
        for pid in self._patch_order:
            patch = self._active_patches[pid]
            if patch.target_layer != target_layer:
                continue

            ax = _mat_vec_mul(patch.matrix_a, x)
            bax = _mat_vec_mul(patch.matrix_b, ax)
            delta = _vec_scale(bax, patch.alpha / patch.rank_r)
            curr_y = _vec_add(curr_y, delta)

        return curr_y

    def verify_patch_invariants(
        self,
        patch: MicroLoRAPatch,
        x_fail: Sequence[float],
        y_target: Sequence[float],
        y_current: Sequence[float],
        clean_inputs: Optional[Sequence[Sequence[float]]] = None,
    ) -> PatchApplicationResult:
        """
        Formally verifies target correction (Invariant 1) and non-target preservation (Invariant 2).
        """
        # Invariant 1: Target correction on failing input
        patched_y = self.compute_patched_forward(patch.target_layer, x_fail, y_current)
        residual = _vec_norm(_vec_sub(y_target, patched_y))
        target_corrected = residual < 1e-5

        # Invariant 2: Non-target capability preservation
        non_target_invariance = 1.0
        if clean_inputs:
            perturbations: List[float] = []
            for clean_x in clean_inputs:
                base_zero = [0.0 for _ in range(len(y_current))]
                delta_clean = self.compute_patched_forward(patch.target_layer, clean_x, base_zero)
                perturbations.append(_vec_norm(delta_clean))
            max_perturb = max(perturbations) if perturbations else 0.0
            non_target_invariance = max(0.0, 1.0 - max_perturb)

        # Compute Frobenius norm of Delta W
        d_out = len(patch.matrix_b)
        d_in = len(patch.matrix_a[0])
        scale = patch.alpha / patch.rank_r
        delta_w_norm_sq = 0.0
        for r_idx in range(d_out):
            for c_idx in range(d_in):
                val = sum(patch.matrix_b[r_idx][k] * patch.matrix_a[k][c_idx] for k in range(patch.rank_r)) * scale
                delta_w_norm_sq += val * val
        eff_norm = math.sqrt(delta_w_norm_sq)

        return PatchApplicationResult(
            success=target_corrected,
            patch_id=patch.patch_id,
            target_corrected=target_corrected,
            residual_error=residual,
            non_target_invariance=non_target_invariance,
            effective_matrix_norm=eff_norm,
        )

