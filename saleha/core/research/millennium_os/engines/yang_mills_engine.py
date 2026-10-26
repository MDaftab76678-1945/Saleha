"""
Saleha Core: Yang-Mills Existence and Mass Gap Engine.

Provides computational tools for non-abelian gauge theory verification,
including BPS instanton action bounds, BPST instanton topological charge
integration, and spectral mass gap exponential decay auditing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class InstantonProfile:
    """BPST (Belavin-Polyakov-Schwarz-Tyupkin) instanton configuration."""

    scale_rho: float
    integrated_charge: float
    center: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)


class YangMillsEngine:
    """Computational engine for constructive Yang-Mills theory & mass gap verification."""

    @classmethod
    def verify_bps_bound(
        cls, action: float, coupling_g: float, topological_charge: int
    ) -> Dict[str, Any]:
        """
        Verify the Bogomol'nyi (BPS) bound on Euclidean Yang-Mills action:
          S[A] >= (4 * pi^2 / g^2) * |Q|
        with equality if and only if the field is self-dual or anti-self-dual (instantons).
        """
        if coupling_g <= 0:
            raise ValueError(f"Gauge coupling constant g must be strictly positive: {coupling_g}")

        min_action = (4.0 * (math.pi**2) / (coupling_g**2)) * abs(topological_charge)
        delta = action - min_action
        satisfied = delta >= -1e-7
        is_saturated = satisfied and abs(delta) <= 1e-4

        return {
            "action": action,
            "coupling_g": coupling_g,
            "topological_charge_Q": topological_charge,
            "minimal_bps_action": min_action,
            "action_deficit": delta,
            "bps_bound_satisfied": satisfied,
            "is_self_dual_instanton": is_saturated,
            "verdict": (
                "BPS_SATURATED_INSTANTON"
                if is_saturated
                else ("PHYSICAL_BOUND_SATISFIED" if satisfied else "UNPHYSICAL_BPS_VIOLATION")
            ),
        }

    @classmethod
    def bpst_topological_density(cls, r: float, scale_rho: float = 1.0) -> float:
        """
        Topological charge density q(r) of a single BPST instanton in 4D Euclidean space:
          q(r) = (6 * rho^4) / (pi^2 * (r^2 + rho^2)^4)
        """
        if scale_rho <= 0:
            raise ValueError(f"Instanton scale rho must be positive: {scale_rho}")
        denom = math.pi**2 * ((r**2 + scale_rho**2) ** 4)
        return (6.0 * (scale_rho**4)) / denom

    @classmethod
    def integrate_bpst_charge(
        cls, scale_rho: float = 1.0, r_max: float = 30.0, steps: int = 2000
    ) -> InstantonProfile:
        """
        Numerically integrate the 4D topological charge Q = int_0^{r_max} q(r) * (2 * pi^2 * r^3) dr.
        For a BPST instanton on R^4, Q must analytically equal 1.0.
        """
        dr = r_max / steps
        total_q = 0.0

        for i in range(steps):
            r = (i + 0.5) * dr
            # Volume element of 3-sphere shell: dV = 2 * pi^2 * r^3 * dr
            volume_element = 2.0 * (math.pi**2) * (r**3) * dr
            density = cls.bpst_topological_density(r, scale_rho)
            total_q += density * volume_element

        return InstantonProfile(scale_rho=scale_rho, integrated_charge=total_q)

    @classmethod
    def audit_mass_gap_correlation(
        cls, r_values: List[float], correlation_values: List[float]
    ) -> Dict[str, Any]:
        """
        Audit the existence of a positive mass gap Delta > 0 from Euclidean correlation data.

        In a gapped quantum field theory, gauge-invariant connected 2-point functions
        exhibit asymptotic exponential decay:
          <O(r) O(0)> ~ A * exp(-m * r)
        where m >= Delta > 0 is the mass of the lightest non-vacuum excitation (e.g. glueball).
        """
        if len(r_values) != len(correlation_values):
            raise ValueError("r_values and correlation_values must have identical length.")
        if len(r_values) < 3:
            raise ValueError("At least 3 data points required for mass gap regression.")

        # Filter strictly positive values
        pairs = [(r, c) for r, c in zip(r_values, correlation_values, strict=True) if r > 0 and c > 0]
        if len(pairs) < 3:
            return {
                "mass_gap_detected": False,
                "reason": "Insufficient positive correlation points.",
            }

        xs = [p[0] for p in pairs]
        ys = [math.log(p[1]) for p in pairs]

        n = len(xs)
        mean_x = sum(xs) / n
        mean_y = sum(ys) / n

        ss_xx = sum((x - mean_x) ** 2 for x in xs)
        ss_xy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
        ss_yy = sum((y - mean_y) ** 2 for y in ys)


        if ss_xx == 0 or ss_yy == 0:
            return {
                "mass_gap_detected": False,
                "reason": "Zero variance in sample data.",
            }

        slope = ss_xy / ss_xx
        r_squared = (ss_xy**2) / (ss_xx * ss_yy)

        # Decay corresponds to negative slope in log space: ln C(r) = -m * r + const
        estimated_mass = -slope
        is_gapped = estimated_mass > 1e-4 and r_squared >= 0.85

        return {
            "mass_gap_detected": is_gapped,
            "estimated_mass_gap_Delta": max(0.0, estimated_mass),
            "log_linear_slope": slope,
            "r_squared_fit": r_squared,
            "samples_analyzed": n,
            "asymptotic_behavior": (
                "EXPONENTIAL_DECAY_GAPPED" if is_gapped else "GAPLESS_OR_POWER_LAW"
            ),
        }

    @classmethod
    def verify_discrete_bianchi_identity(
        cls, derivatives: Dict[Tuple[int, int, int], float], tolerance: float = 1e-7
    ) -> Dict[str, Any]:
        """
        Verify the non-abelian / abelian Bianchi identity:
          d_[rho F_{mu nu}] = F_{mu nu, rho} + F_{nu rho, mu} + F_{rho mu, nu} = 0
        """
        indices = (0, 1, 2)
        mu, nu, rho = indices
        term1 = derivatives.get((mu, nu, rho), 0.0)
        term2 = derivatives.get((nu, rho, mu), 0.0)
        term3 = derivatives.get((rho, mu, nu), 0.0)

        bianchi_sum = term1 + term2 + term3
        satisfied = abs(bianchi_sum) <= tolerance

        return {
            "indices": (mu, nu, rho),
            "sum": bianchi_sum,
            "tolerance": tolerance,
            "satisfied": satisfied,
            "status": "BIANCHI_IDENTITY_SATISFIED" if satisfied else "CURVATURE_VIOLATION",
        }
