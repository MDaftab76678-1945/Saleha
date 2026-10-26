"""
Saleha Core: Prime Distribution & Explicit Formula Engine.

Connects the nontrivial zeros of the Riemann zeta function to prime number
distributions using Chebyshev functions, the explicit Riemann oscillatory formula,
and Schoenfeld bound checks.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import mpmath


class PrimeDistributionEngine:
    """
    Engine for exploring prime distributions and Riemann's explicit oscillatory formula.
    """

    def __init__(self, dps: int = 25) -> None:
        self.dps = dps
        mpmath.mp.dps = dps

    @staticmethod
    def sieve_primes(limit: int) -> List[int]:
        """Generate primes up to `limit` using the Sieve of Eratosthenes."""
        if limit < 2:
            return []
        sieve = [True] * (limit + 1)
        sieve[0] = sieve[1] = False
        for p in range(2, int(math.isqrt(limit)) + 1):
            if sieve[p]:
                for multiple in range(p * p, limit + 1, p):
                    sieve[multiple] = False
        return [p for p, is_p in enumerate(sieve) if is_p]

    def prime_counting_pi(self, x: float) -> int:
        """Count number of primes <= x."""
        if x < 2:
            return 0
        limit = int(x)
        primes = self.sieve_primes(limit)
        return len(primes)

    def chebyshev_theta(self, x: float) -> float:
        """
        Evaluate Chebyshev's first function: theta(x) = sum_{p <= x} ln(p).
        """
        if x < 2:
            return 0.0
        primes = self.sieve_primes(int(x))
        return sum(math.log(p) for p in primes)

    def chebyshev_psi(self, x: float) -> float:
        """
        Evaluate Chebyshev's second function: psi(x) = sum_{p <= x} floor(ln(x)/ln(p)) * ln(p).
        """
        if x < 2:
            return 0.0
        primes = self.sieve_primes(int(x))
        total = 0.0
        ln_x = math.log(x)
        for p in primes:
            ln_p = math.log(p)
            k = int(ln_x / ln_p)
            total += k * ln_p
        return total

    def logarithmic_integral_li(self, x: float) -> float:
        """Evaluate the offset logarithmic integral li(x) via mpmath."""
        if x <= 1.0:
            return 0.0
        mpmath.mp.dps = self.dps
        return float(mpmath.li(x))

    def riemann_explicit_psi(self, x: float, zero_gammas: List[float]) -> float:
        """
        Evaluate Riemann's explicit formula approximation for psi(x) using K non-trivial zeros:
        psi_0(x) ~ x - sum_{k} 2 Re( x^(rho_k) / rho_k ) - ln(2*pi) - 0.5 * ln(1 - x^(-2)).

        For rho = 1/2 + i*gamma:
        2 Re( x^rho / rho ) = [2*sqrt(x) / (1/4 + gamma^2)] * [ 0.5*cos(gamma*ln x) + gamma*sin(gamma*ln x) ]
        """
        if x <= 1.0:
            return 0.0

        sqrt_x = math.sqrt(x)
        ln_x = math.log(x)

        # Base linear term
        total = x

        # Oscillatory terms from non-trivial zeros
        for gamma in zero_gammas:
            denom = 0.25 + gamma * gamma
            oscillatory = (2.0 * sqrt_x / denom) * (
                0.5 * math.cos(gamma * ln_x) + gamma * math.sin(gamma * ln_x)
            )
            total -= oscillatory

        # Constant term -ln(2*pi)
        total -= math.log(2.0 * math.pi)

        # Trivial zero correction -0.5 * ln(1 - x^(-2))
        if x > 1.01:
            total -= 0.5 * math.log(1.0 - 1.0 / (x * x))

        return total

    def schoenfeld_pi_bound(self, x: float) -> Optional[float]:
        """
        Schoenfeld bound for |pi(x) - li(x)| under the Riemann Hypothesis:
        |pi(x) - li(x)| < (1 / (8*pi)) * sqrt(x) * ln(x) for x >= 2657.
        """
        if x < 2657:
            return None
        return (1.0 / (8.0 * math.pi)) * math.sqrt(x) * math.log(x)

    def schoenfeld_psi_bound(self, x: float) -> Optional[float]:
        """
        Schoenfeld bound for |psi(x) - x| under the Riemann Hypothesis:
        |psi(x) - x| < (1 / (8*pi)) * sqrt(x) * (ln(x))^2 for x >= 73.2.
        """
        if x < 73.2:
            return None
        ln_x = math.log(x)
        return (1.0 / (8.0 * math.pi)) * math.sqrt(x) * (ln_x * ln_x)

    def audit_prime_bounds(self, x: float, zero_gammas: Optional[List[float]] = None) -> Dict[str, Any]:
        """
        Perform a complete audit of prime counting at x, checking Chebyshev psi,
        the explicit oscillatory formula, and Schoenfeld bounds.
        """
        pi_val = self.prime_counting_pi(x)
        li_val = self.logarithmic_integral_li(x)
        pi_discrepancy = pi_val - li_val
        pi_bound = self.schoenfeld_pi_bound(x)

        psi_val = self.chebyshev_psi(x)
        psi_discrepancy = psi_val - x
        psi_bound = self.schoenfeld_psi_bound(x)

        explicit_psi = None
        if zero_gammas:
            explicit_psi = self.riemann_explicit_psi(x, zero_gammas)

        pi_within_bound = None
        if pi_bound is not None:
            pi_within_bound = abs(pi_discrepancy) <= pi_bound

        psi_within_bound = None
        if psi_bound is not None:
            psi_within_bound = abs(psi_discrepancy) <= psi_bound

        return {
            "x": x,
            "pi_actual": pi_val,
            "li_estimate": li_val,
            "pi_discrepancy": pi_discrepancy,
            "pi_schoenfeld_bound": pi_bound,
            "pi_within_bound": pi_within_bound,
            "psi_actual": psi_val,
            "psi_discrepancy": psi_discrepancy,
            "psi_schoenfeld_bound": psi_bound,
            "psi_within_bound": psi_within_bound,
            "explicit_psi_approx": explicit_psi,
        }
