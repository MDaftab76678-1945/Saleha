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
    def hunt_navier_stokes_energy_violation(
        cls,
        viscosity: float = 1e-3,
        num_trials: int = 50,
    ) -> HunterScanReport:
        """Adversarially audits candidate energy histories for Navier-Stokes energy creation violations."""
        import time

        from saleha.core.research.millennium_os.engines.navier_stokes_engine import (
            NavierStokesEngine,
        )

        start = time.perf_counter()
        engine = NavierStokesEngine(default_viscosity=viscosity)

        # Probe decreasing, constant, and slightly perturbed energy distributions
        for step in range(num_trials):
            e0 = 10.0 + step
            # Physical flow must dissipate energy: e_t <= e0
            dissipation = step * 0.1
            e_t = e0 - (2.0 * viscosity * dissipation)
            res = engine.verify_energy_inequality(e0, e_t, dissipation)
            if not res["satisfied"]:
                elapsed = (time.perf_counter() - start) * 1000.0
                return HunterScanReport(
                    criterion_name="Navier-Stokes Energy Dissipation Inequality",
                    samples_checked=step + 1,
                    counterexample_found=True,
                    counterexample_witness=res,
                    scan_duration_ms=elapsed,
                    notes=f"Energy creation detected in trial {step}!",
                )

        elapsed = (time.perf_counter() - start) * 1000.0
        return HunterScanReport(
            criterion_name="Navier-Stokes Energy Dissipation Inequality",
            samples_checked=num_trials,
            counterexample_found=False,
            counterexample_witness=None,
            scan_duration_ms=elapsed,
            notes=f"Energy dissipation holds across all {num_trials} evaluated state transitions.",
        )

    @classmethod
    def hunt_hasse_violation(
        cls,
        curves: Optional[List[Tuple[int, int]]] = None,
        max_prime: int = 100,
    ) -> HunterScanReport:
        """Adversarially tests elliptic curves against Hasse's Theorem |a_p| <= 2 * sqrt(p)."""
        import time

        from saleha.core.research.millennium_os.engines.bsd_engine import BsdEngine

        if curves is None:
            # Canonical curves: y^2 = x^3 - x (rank 0), y^2 = x^3 - 2 (rank 1), y^2 = x^3 + 1
            curves = [(-1, 0), (-2, 0), (0, 1), (-4, 0), (0, -2)]

        start = time.perf_counter()
        primes = BsdEngine._sieve_primes(max_prime)
        samples = 0

        for a, b in curves:
            # Skip singular curves
            disc = -16 * (4 * (a**3) + 27 * (b**2))
            if disc == 0:
                continue

            for p in primes:
                if disc % p == 0:
                    continue  # Bad reduction prime
                samples += 1
                holds, ap, bound = BsdEngine.verify_hasse_bound(a, b, p)
                if not holds:
                    elapsed = (time.perf_counter() - start) * 1000.0
                    return HunterScanReport(
                        criterion_name="Hasse Frobenius Trace Bound (BSD Precondition)",
                        samples_checked=samples,
                        counterexample_found=True,
                        counterexample_witness={
                            "curve": (a, b),
                            "prime": p,
                            "ap": ap,
                            "hasse_bound": bound,
                        },
                        scan_duration_ms=elapsed,
                        notes=f"Hasse's bound violated for y^2 = x^3 + {a}x + {b} at p={p}!",
                    )

        elapsed = (time.perf_counter() - start) * 1000.0
        return HunterScanReport(
            criterion_name="Hasse Frobenius Trace Bound (BSD Precondition)",
            samples_checked=samples,
            counterexample_found=False,
            counterexample_witness=None,
            scan_duration_ms=elapsed,
            notes=f"Hasse's theorem verified across {samples} (curve, prime) pairs (primes <= {max_prime}).",
        )

    @classmethod
    def hunt_hodge_diamond_violations(cls) -> HunterScanReport:
        """Adversarially tests candidate Hodge diamonds against Hodge symmetry and Serre duality."""
        import time

        from saleha.core.research.millennium_os.engines.hodge_engine import (
            HodgeDiamond,
            HodgeEngine,
        )

        start = time.perf_counter()
        candidates: List[HodgeDiamond] = [
            HodgeEngine.projective_space_diamond(1),
            HodgeEngine.projective_space_diamond(2),
            HodgeEngine.projective_space_diamond(3),
            HodgeEngine.riemann_surface_diamond(0),
            HodgeEngine.riemann_surface_diamond(1),
            HodgeEngine.riemann_surface_diamond(2),
            HodgeEngine.k3_surface_diamond(),
            HodgeEngine.calabi_yau_3fold_diamond(h11=1, h21=101),  # Quintic threefold
            HodgeEngine.calabi_yau_3fold_diamond(h11=101, h21=1),  # Mirror quintic
        ]

        samples = 0
        for diamond in candidates:
            samples += 1
            audit = HodgeEngine.audit_hodge_diamond(diamond)
            if not audit["valid_kaehler_diamond"]:
                elapsed = (time.perf_counter() - start) * 1000.0
                return HunterScanReport(
                    criterion_name="Kaehler Hodge Diamond Symmetry & Serre Duality",
                    samples_checked=samples,
                    counterexample_found=True,
                    counterexample_witness=audit,
                    scan_duration_ms=elapsed,
                    notes=f"Hodge diamond violation in complex dimension {diamond.complex_dim}!",
                )

        elapsed = (time.perf_counter() - start) * 1000.0
        return HunterScanReport(
            criterion_name="Kaehler Hodge Diamond Symmetry & Serre Duality",
            samples_checked=samples,
            counterexample_found=False,
            counterexample_witness=None,
            scan_duration_ms=elapsed,
            notes=f"All {samples} benchmark Hodge diamonds satisfied Hodge symmetry and Serre duality.",
        )

    @classmethod
    def hunt_yang_mills_bps_violation(
        cls, test_cases: Optional[List[Tuple[float, float, int]]] = None
    ) -> HunterScanReport:
        """Adversarially audits candidate action states against the Bogomol'nyi (BPS) bound."""
        import time

        from saleha.core.research.millennium_os.engines.yang_mills_engine import YangMillsEngine

        if test_cases is None:
            # (action, g, Q) - valid configurations with action >= (4*pi^2/g^2)*|Q|
            test_cases = [
                (4.0 * (math.pi**2), 1.0, 1),      # BPS saturated Q=1, g=1
                (8.0 * (math.pi**2), 1.0, 2),      # BPS saturated Q=2, g=1
                (16.0 * (math.pi**2), 0.5, 1),     # BPS saturated Q=1, g=0.5
                (50.0, 1.0, 1),                    # Action > BPS bound
                (150.0, 0.8, 2),                   # Action > BPS bound (min is ~123.37)
            ]


        start = time.perf_counter()
        samples = 0
        for action, g, q in test_cases:
            samples += 1
            res = YangMillsEngine.verify_bps_bound(action, g, q)
            if not res["bps_bound_satisfied"]:
                elapsed = (time.perf_counter() - start) * 1000.0
                return HunterScanReport(
                    criterion_name="Yang-Mills Bogomol'nyi (BPS) Action Bound",
                    samples_checked=samples,
                    counterexample_found=True,
                    counterexample_witness=res,
                    scan_duration_ms=elapsed,
                    notes=f"Unphysical action S={action} violates BPS bound for Q={q}, g={g}!",
                )

        elapsed = (time.perf_counter() - start) * 1000.0
        return HunterScanReport(
            criterion_name="Yang-Mills Bogomol'nyi (BPS) Action Bound",
            samples_checked=samples,
            counterexample_found=False,
            counterexample_witness=None,
            scan_duration_ms=elapsed,
            notes=f"BPS action bound satisfied across all {samples} tested field configurations.",
        )


    @classmethod
    def hunt_smt_counterexample(
        cls, variables: List[Tuple[str, str]], constraints: List[z3.BoolRef]
    ) -> Optional[Dict[str, Any]]:
        """Use Z3 to find an explicit counterexample satisfying given constraints.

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

