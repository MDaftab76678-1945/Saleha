"""
Saleha Core: Minkowski Spacetime Code Evolution & Lorentz Manifold Engine.

Projects multi-version codebase histories and git commit trajectories onto the
forward sheet of a Lorentz Hyperboloid (Minkowski Spacetime). Tracks architectural
drift, refactoring velocity, and structural mutations without Euclidean distortion.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class SpacetimeTrajectoryPoint:
    """A point along the Minkowski spacetime codebase evolution trajectory."""
    commit_or_version: str
    time_coord_x0: float
    spatial_coords: List[float]
    geodesic_drift_from_origin: float


@dataclass
class EvolutionTrajectorySummary:
    """Summary of multi-version codebase evolutionary velocity."""
    total_geodesic_distance: float
    average_velocity: float
    max_drift_step: Tuple[str, str, float]
    trajectory_points: List[SpacetimeTrajectoryPoint]


class PurePythonLorentzSimulator:
    """
    Zero-dependency Minkowski Spacetime & Lorentz Hyperboloid simulator.
    """

    def __init__(self, eps: float = 1e-6) -> None:
        self.eps = eps

    def minkowski_inner_product(self, u: List[float], v: List[float]) -> float:
        """Computes <u, v>_L = -u0*v0 + sum(u_i * v_i)."""
        time_prod = -u[0] * v[0]
        space_prod = sum(u_i * v_i for u_i, v_i in zip(u[1:], v[1:], strict=True))
        return time_prod + space_prod

    def project_to_hyperboloid(self, spatial_vec: List[float]) -> List[float]:
        """
        Projects spatial coordinates onto the forward sheet of the Hyperboloid:
        x_0 = sqrt(1 + sum(x_i^2)).
        Ensures <x, x>_L = -1.0.
        """
        sq_sum = sum(x * x for x in spatial_vec)
        x_0 = math.sqrt(1.0 + sq_sum)
        return [x_0] + list(spatial_vec)

    def geodesic_distance(self, u: List[float], v: List[float]) -> float:
        """
        Computes the Lorentz geodesic distance:
        d_L(u, v) = arcosh(-<u, v>_L).
        """
        inner = self.minkowski_inner_product(u, v)
        val = max(1.0 + self.eps, -inner)
        # arcosh(val) = log(val + sqrt(val^2 - 1))
        return math.log(val + math.sqrt(val * val - 1.0))

    def compute_trajectory(
        self,
        version_spatial_vectors: List[Tuple[str, List[float]]],
    ) -> EvolutionTrajectorySummary:
        """
        Computes continuous spacetime trajectory across version snapshots.
        """
        if not version_spatial_vectors:
            return EvolutionTrajectorySummary(0.0, 0.0, ("", "", 0.0), [])

        origin = self.project_to_hyperboloid([0.0] * len(version_spatial_vectors[0][1]))
        hyperboloid_points: List[Tuple[str, List[float]]] = []
        trajectory_points: List[SpacetimeTrajectoryPoint] = []

        for ver_name, spatial in version_spatial_vectors:
            pt = self.project_to_hyperboloid(spatial)
            drift = self.geodesic_distance(origin, pt)
            hyperboloid_points.append((ver_name, pt))
            trajectory_points.append(
                SpacetimeTrajectoryPoint(
                    commit_or_version=ver_name,
                    time_coord_x0=pt[0],
                    spatial_coords=pt[1:],
                    geodesic_drift_from_origin=drift,
                )
            )

        total_distance = 0.0
        max_drift = ("", "", 0.0)

        for i in range(len(hyperboloid_points) - 1):
            v_curr = hyperboloid_points[i]
            v_next = hyperboloid_points[i + 1]
            step_dist = self.geodesic_distance(v_curr[1], v_next[1])
            total_distance += step_dist
            if step_dist > max_drift[2]:
                max_drift = (v_curr[0], v_next[0], step_dist)

        num_steps = max(1, len(version_spatial_vectors) - 1)
        avg_velocity = total_distance / num_steps

        return EvolutionTrajectorySummary(
            total_geodesic_distance=total_distance,
            average_velocity=avg_velocity,
            max_drift_step=max_drift,
            trajectory_points=trajectory_points,
        )


def build_pytorch_minkowski_engine():
    """
    Constructs PyTorch nn.Module for batch Minkowski Spacetime computations.
    Raises RuntimeError if PyTorch is not available.
    """
    try:
        import torch  # type: ignore
        import torch.nn as nn  # type: ignore
    except ImportError as e:
        raise RuntimeError("PyTorch is required for MinkowskiSpacetimeEngine.") from e

    class _MinkowskiSpacetimeEngine(nn.Module):
        """
        PyTorch module for batch operations on the Lorentz Hyperboloid.
        """

        def __init__(self, eps: float = 1e-6) -> None:
            super().__init__()
            self.eps = eps

        def minkowski_inner_product(self, u: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
            time_comp = -u[:, 0:1] * v[:, 0:1]
            space_comp = torch.sum(u[:, 1:] * v[:, 1:], dim=-1, keepdim=True)
            return time_comp + space_comp

        def project_to_hyperboloid(self, x: torch.Tensor) -> torch.Tensor:
            spatial_norm_sq = torch.sum(x ** 2, dim=-1, keepdim=True)
            x_0 = torch.sqrt(1.0 + spatial_norm_sq)
            return torch.cat([x_0, x], dim=-1)

        def geodesic_distance(self, u: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
            inner = self.minkowski_inner_product(u, v)
            clipped = torch.clamp(-inner, min=1.0 + self.eps)
            return torch.log(clipped + torch.sqrt(clipped ** 2 - 1.0 + self.eps)).squeeze(-1)

        def forward(self, u_spatial: torch.Tensor, v_spatial: torch.Tensor) -> torch.Tensor:
            u_hyp = self.project_to_hyperboloid(u_spatial)
            v_hyp = self.project_to_hyperboloid(v_spatial)
            return self.geodesic_distance(u_hyp, v_hyp)

    return _MinkowskiSpacetimeEngine


__all__ = [
    "SpacetimeTrajectoryPoint",
    "EvolutionTrajectorySummary",
    "PurePythonLorentzSimulator",
    "build_pytorch_minkowski_engine",
]
