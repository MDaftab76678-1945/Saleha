"""
Saleha Core: Zeta Explorer (Numerical Exploration of Riemann Zeta Zeros).

Evaluates the Riemann Zeta function on the critical line s = 1/2 + it,
using Hardy's real-valued Z(t) function, Riemann-Siegel theta function,
Gram points, and high-precision root finding via mpmath.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import mpmath


@dataclass(frozen=True)
class ZeroEstimate:
    """Estimated non-trivial zero of the Riemann zeta function on the critical line."""

    index: int
    t_value: float
    z_value: float
    precision_dps: int
    residual: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "t_value": self.t_value,
            "z_value": self.z_value,
            "precision_dps": self.precision_dps,
            "residual": self.residual,
        }


class SlhExplorer:
    """
    Arbitrary-precision explorer for the Riemann Zeta function on the critical line.
    """

    # First five known nontrivial zeros of zeta(s) on s = 1/2 + it (imaginary parts)
    KNOWN_FIRST_ZEROS: List[float] = [
        14.13472514173469379,
        21.02203963877155499,
        25.01085758014568876,
        30.42487612585951321,
        32.93506158773918969,
    ]

    def __init__(self, dps: int = 25) -> None:
        """Initialize explorer with desired decimal precision."""
        self.dps = dps
        mpmath.mp.dps = dps

    def hardy_z(self, t: float) -> float:
        """
        Evaluate Hardy's real-valued Z-function at t:
        Z(t) = exp(i * theta(t)) * zeta(1/2 + i * t).
        Real zeros of Z(t) correspond to zeros of zeta on the critical line.
        """
        mpmath.mp.dps = self.dps
        val = mpmath.siegelz(t)
        return float(val)

    def riemann_siegel_theta(self, t: float) -> float:
        """Evaluate the Riemann-Siegel theta function at t."""
        mpmath.mp.dps = self.dps
        return float(mpmath.siegeltheta(t))

    def gram_point(self, n: int) -> float:
        """
        Compute the n-th Gram point g_n such that theta(g_n) = pi * n.
        Gram points provide natural intervals to search for non-trivial zeros.
        """
        mpmath.mp.dps = self.dps
        return float(mpmath.grampoint(n))

    def smooth_zero_count(self, t: float) -> float:
        """
        Riemann-von Mangoldt smooth approximation for the number of zeros N(T) up to height T:
        N_0(T) = (T / (2 * pi)) * ln(T / (2 * pi)) - (T / (2 * pi)) + 7/8.
        """
        if t <= 0:
            return 0.0
        c = t / (2.0 * math.pi)
        if c <= 0:
            return 0.0
        return c * math.log(c) - c + 0.875

    def isolate_zero(self, t_approx: float, max_iter: int = 50) -> Optional[ZeroEstimate]:
        """
        Isolate a zero of Hardy's Z-function near an initial approximation.
        Uses secant / muller root finding in mpmath.
        """
        mpmath.mp.dps = self.dps
        try:
            root = mpmath.findroot(mpmath.siegelz, t_approx, maxsteps=max_iter)
            r_float = float(root)
            z_val = float(mpmath.siegelz(root))
            return ZeroEstimate(
                index=0,
                t_value=r_float,
                z_value=z_val,
                precision_dps=self.dps,
                residual=abs(z_val),
            )
        except Exception:
            return None

    def scan_zeros(self, t_min: float, t_max: float, step: float = 0.2) -> List[ZeroEstimate]:
        """
        Scan for zeros in the interval [t_min, t_max] by detecting sign changes
        of Hardy's Z-function, then refining via root finding.
        """
        if t_min >= t_max or step <= 0:
            return []

        zeros: List[ZeroEstimate] = []
        t = t_min
        prev_z = self.hardy_z(t)
        found_t_values: List[float] = []

        while t < t_max:
            next_t = min(t + step, t_max)
            curr_z = self.hardy_z(next_t)

            if prev_z * curr_z <= 0:
                # Sign change detected between t and next_t
                mid = (t + next_t) / 2.0
                est = self.isolate_zero(mid)
                if est is not None and t_min <= est.t_value <= t_max:
                    # Deduplicate within 1e-4
                    if not any(abs(est.t_value - exist) < 1e-4 for exist in found_t_values):
                        idx = len(zeros) + 1
                        zeros.append(
                            ZeroEstimate(
                                index=idx,
                                t_value=est.t_value,
                                z_value=est.z_value,
                                precision_dps=self.dps,
                                residual=est.residual,
                            )
                        )
                        found_t_values.append(est.t_value)

            prev_z = curr_z
            t = next_t

        return zeros

    def verify_known_zeros(self, count: int = 5, tol: float = 1e-7) -> Dict[str, Any]:
        """
        Verify the first `count` nontrivial zeros against ground-truth mathematical constants.
        Returns a verification certificate with errors for each zero.
        """
        mpmath.mp.dps = self.dps
        results: List[Dict[str, Any]] = []
        all_passed = True

        test_count = min(count, len(self.KNOWN_FIRST_ZEROS))
        for i in range(test_count):
            expected = self.KNOWN_FIRST_ZEROS[i]
            z_at_expected = self.hardy_z(expected)
            isolated = self.isolate_zero(expected)
            if isolated is not None:
                err = abs(isolated.t_value - expected)
                passed = err < tol and isolated.residual < 1e-5
            else:
                err = float("inf")
                passed = False

            if not passed:
                all_passed = False

            results.append({
                "zero_index": i + 1,
                "expected_t": expected,
                "evaluated_z": z_at_expected,
                "isolated_t": isolated.t_value if isolated else None,
                "error": err,
                "passed": passed,
            })

        return {
            "verified": all_passed,
            "zeros_checked": test_count,
            "tolerance": tol,
            "precision_dps": self.dps,
            "details": results,
        }


# Backwards compatibility alias
ZetaExplorer = SlhExplorer

