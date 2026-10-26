"""
Saleha Core: Adversarial Counterexample Hunter.

Adversarially tests candidate conjectures and theorems against arithmetic
extremal cases, Robin's inequality, Lagarias's harmonic bounds, and Z3 SMT models.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import z3


@dataclass(frozen=True)
class HunterScanReport:
    """Summary of an adversarial counterexample search."""

    criterion_name: str
    samples_checked: int
    counterexample_found: bool
    counterexample_witness: Optional[Any]
    scan_duration_ms: float
    notes: str


class CounterexampleHunter:
    """Adversarial counterexample search engine."""

    EULER_MASCHERONI_GAMMA: float = 0.5772156649015328606065

    @classmethod
    def sum_of_divisors_sigma(cls, n: int) -> int:
        """Compute the sum-of-divisors function sigma(n) in O(sqrt(n))."""
        if n <= 0:
            return 0
        total = 0
        limit = math.isqrt(n)
        for d in range(1, limit + 1):
            if n % d == 0:
                total += d
                other = n // d
                if other != d:
                    total += other
        return total

    @classmethod
    def hunt_robin_counterexample(cls, min_n: int = 5041, max_n: int = 10000) -> HunterScanReport:
        """
        Search for counterexamples to Robin's inequality:
        sigma(n) < exp(gamma) * n * ln(ln(n)) for n > 5040.
        Robin proved this inequality holds for all n > 5040 if and only if RH is true.
        """
        import time

        start = time.perf_counter()
        e_gamma = math.exp(cls.EULER_MASCHERONI_GAMMA)
        samples = 0

        for n in range(max(5041, min_n), max_n + 1):
            samples += 1
            sig = cls.sum_of_divisors_sigma(n)
            ln_ln_n = math.log(math.log(n))
            bound = e_gamma * n * ln_ln_n

            if sig >= bound:
                elapsed = (time.perf_counter() - start) * 1000.0
                return HunterScanReport(
                    criterion_name="Robin Divisor Bound (RH Equivalent)",
                    samples_checked=samples,
                    counterexample_found=True,
                    counterexample_witness={
                        "n": n,
                        "sigma_n": sig,
                        "robin_bound": bound,
                        "ratio": sig / bound,
                    },
                    scan_duration_ms=elapsed,
                    notes=f"Counterexample detected at n={n}!",
                )

        elapsed = (time.perf_counter() - start) * 1000.0
        return HunterScanReport(
            criterion_name="Robin Divisor Bound (RH Equivalent)",
            samples_checked=samples,
            counterexample_found=False,
            counterexample_witness=None,
            scan_duration_ms=elapsed,
            notes=f"Robin inequality satisfied across all {samples} tested integers [n={min_n}..{max_n}].",
        )

    @classmethod
    def hunt_lagarias_counterexample(cls, max_n: int = 2000) -> HunterScanReport:
        """
        Search for counterexamples to Lagarias's inequality:
        sigma(n) <= H_n + exp(H_n) * ln(H_n) for all n >= 1.
        Lagarias (2002) proved this is strictly equivalent to the Riemann Hypothesis.
        """
        import time

        start = time.perf_counter()
        samples = 0
        h_n = 0.0

        for n in range(1, max_n + 1):
            samples += 1
            h_n += 1.0 / n
            sig = cls.sum_of_divisors_sigma(n)

            if n > 1:
                lagarias_bound = h_n + math.exp(h_n) * math.log(h_n)
                if sig > lagarias_bound:
                    elapsed = (time.perf_counter() - start) * 1000.0
                    return HunterScanReport(
                        criterion_name="Lagarias Harmonic Bound (RH Equivalent)",
                        samples_checked=samples,
                        counterexample_found=True,
                        counterexample_witness={
                            "n": n,
                            "sigma_n": sig,
                            "lagarias_bound": lagarias_bound,
                        },
                        scan_duration_ms=elapsed,
                        notes=f"Lagarias inequality violated at n={n}!",
                    )

        elapsed = (time.perf_counter() - start) * 1000.0
        return HunterScanReport(
            criterion_name="Lagarias Harmonic Bound (RH Equivalent)",
            samples_checked=samples,
            counterexample_found=False,
            counterexample_witness=None,
            scan_duration_ms=elapsed,
            notes=f"Lagarias inequality holds for all tested integers 1 <= n <= {max_n}.",
        )

    @classmethod
    def hunt_smt_counterexample(
        cls, variables: List[Tuple[str, str]], constraints: List[z3.BoolRef]
    ) -> Optional[Dict[str, Any]]:
        """
        Use Z3 to find an explicit counterexample satisfying given constraints.
        Returns model dictionary if SAT, or None if UNSAT (no counterexample exists).
        """
        solver = z3.Solver()
        for c in constraints:
            solver.add(c)

        if solver.check() == z3.sat:
            model = solver.model()
            res: Dict[str, Any] = {}
            for decl in model.decls():
                res[decl.name()] = str(model[decl])
            return res
        return None
