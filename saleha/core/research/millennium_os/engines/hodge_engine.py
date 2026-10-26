"""
Saleha Core: Hodge Conjecture Engine.

Provides computational tools for analyzing Hodge diamonds, Kähler cohomology,
Hodge symmetry, Serre duality, Hard Lefschetz theorem primitive decompositions,
and the Lefschetz (1,1) theorem on divisors for projective complex manifolds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class HodgeDiamond:
    """
    Representation of the Hodge diamond for a compact complex manifold of dimension n.

    The Hodge numbers h^{p, q} = dim_C H^{p, q}(X) satisfy:
      - Hodge symmetry: h^{p, q} = h^{q, p}
      - Serre duality: h^{p, q} = h^{n-p, n-q}
    """

    complex_dim: int
    hodge_numbers: Dict[Tuple[int, int], int] = field(default_factory=dict)

    def get_h(self, p: int, q: int) -> int:
        """Retrieve Hodge number h^{p, q}, returning 0 if outside 0 <= p, q <= n."""
        if 0 <= p <= self.complex_dim and 0 <= q <= self.complex_dim:
            return self.hodge_numbers.get((p, q), 0)
        return 0

    def set_h(self, p: int, q: int, val: int) -> None:
        """Set Hodge number h^{p, q}."""
        if 0 <= p <= self.complex_dim and 0 <= q <= self.complex_dim:
            self.hodge_numbers[(p, q)] = max(0, val)

    def betti_number(self, k: int) -> int:
        """Compute the k-th Betti number b_k = sum_{p+q=k} h^{p, q}."""
        if k < 0 or k > 2 * self.complex_dim:
            return 0
        total = 0
        for p in range(max(0, k - self.complex_dim), min(k, self.complex_dim) + 1):
            q = k - p
            total += self.get_h(p, q)
        return total

    def euler_characteristic(self) -> int:
        """Compute the topological Euler characteristic chi(X) = sum_{k=0}^{2n} (-1)^k b_k."""
        chi = 0
        for k in range(2 * self.complex_dim + 1):
            sign = 1 if k % 2 == 0 else -1
            chi += sign * self.betti_number(k)
        return chi

    def verify_hodge_symmetry(self) -> Tuple[bool, List[str]]:
        """Verify h^{p, q} = h^{q, p} for all 0 <= p, q <= n."""
        violations = []
        n = self.complex_dim
        for p in range(n + 1):
            for q in range(p + 1, n + 1):
                hpq = self.get_h(p, q)
                hqp = self.get_h(q, p)
                if hpq != hqp:
                    violations.append(f"h^{{{p},{q}}}={hpq} != h^{{{q},{p}}}={hqp}")
        return len(violations) == 0, violations

    def verify_serre_duality(self) -> Tuple[bool, List[str]]:
        """Verify Serre duality h^{p, q} = h^{n-p, n-q} for all 0 <= p, q <= n."""
        violations = []
        n = self.complex_dim
        for p in range(n + 1):
            for q in range(n + 1):
                hpq = self.get_h(p, q)
                h_dual = self.get_h(n - p, n - q)
                if hpq != h_dual:
                    violations.append(
                        f"h^{{{p},{q}}}={hpq} != h^{{{n-p},{n-q}}}={h_dual}"
                    )
        return len(violations) == 0, violations

    def to_dict(self) -> Dict[str, Any]:
        """Convert Hodge diamond to structured dictionary representation."""
        h_matrix = [
            [self.get_h(p, q) for q in range(self.complex_dim + 1)]
            for p in range(self.complex_dim + 1)
        ]
        betti = [self.betti_number(k) for k in range(2 * self.complex_dim + 1)]
        return {
            "complex_dimension": self.complex_dim,
            "hodge_matrix": h_matrix,
            "betti_numbers": betti,
            "euler_characteristic": self.euler_characteristic(),
        }


class HodgeEngine:
    """Computational engine for Hodge theory on Kähler and algebraic varieties."""

    @classmethod
    def projective_space_diamond(cls, n: int) -> HodgeDiamond:
        """Construct canonical Hodge diamond for complex projective space P^n."""
        diamond = HodgeDiamond(complex_dim=n)
        for i in range(n + 1):
            diamond.set_h(i, i, 1)
        return diamond

    @classmethod
    def riemann_surface_diamond(cls, genus: int) -> HodgeDiamond:
        """Construct Hodge diamond for a compact Riemann surface (curve) of given genus."""
        diamond = HodgeDiamond(complex_dim=1)
        diamond.set_h(0, 0, 1)
        diamond.set_h(1, 0, genus)
        diamond.set_h(0, 1, genus)
        diamond.set_h(1, 1, 1)
        return diamond

    @classmethod
    def k3_surface_diamond(cls) -> HodgeDiamond:
        """Construct Hodge diamond for a K3 surface (n=2, geometric genus p_g=1, q=0)."""
        diamond = HodgeDiamond(complex_dim=2)
        diamond.set_h(0, 0, 1)
        diamond.set_h(1, 0, 0)
        diamond.set_h(0, 1, 0)
        diamond.set_h(2, 0, 1)
        diamond.set_h(1, 1, 20)
        diamond.set_h(0, 2, 1)
        diamond.set_h(2, 1, 0)
        diamond.set_h(1, 2, 0)
        diamond.set_h(2, 2, 1)
        return diamond

    @classmethod
    def calabi_yau_3fold_diamond(cls, h11: int, h21: int) -> HodgeDiamond:
        """Construct Hodge diamond for a Calabi-Yau 3-fold with Hodge numbers h^{1,1} and h^{2,1}."""
        diamond = HodgeDiamond(complex_dim=3)
        diamond.set_h(0, 0, 1)
        diamond.set_h(3, 0, 1)
        diamond.set_h(0, 3, 1)
        diamond.set_h(3, 3, 1)

        diamond.set_h(1, 1, h11)
        diamond.set_h(2, 2, h11)

        diamond.set_h(2, 1, h21)
        diamond.set_h(1, 2, h21)
        return diamond

    @classmethod
    def audit_hodge_diamond(cls, diamond: HodgeDiamond) -> Dict[str, Any]:
        """
        Audit a Hodge diamond against fundamental Kähler geometry invariants:
          1. Hodge symmetry: h^{p, q} = h^{q, p}
          2. Serre duality: h^{p, q} = h^{n-p, n-q}
          3. Topological consistency: b_k >= 0, b_0 = b_{2n} = 1 for connected varieties.
        """
        sym_ok, sym_violations = diamond.verify_hodge_symmetry()
        serre_ok, serre_violations = diamond.verify_serre_duality()

        b0 = diamond.betti_number(0)
        b_top = diamond.betti_number(2 * diamond.complex_dim)
        connected_ok = (b0 == 1) and (b_top == 1)

        valid = sym_ok and serre_ok and connected_ok
        return {
            "valid_kaehler_diamond": valid,
            "hodge_symmetry_passed": sym_ok,
            "hodge_symmetry_violations": sym_violations,
            "serre_duality_passed": serre_ok,
            "serre_duality_violations": serre_violations,
            "connected_manifold": connected_ok,
            "euler_characteristic": diamond.euler_characteristic(),
            "betti_numbers": [
                diamond.betti_number(k) for k in range(2 * diamond.complex_dim + 1)
            ],
        }

    @classmethod
    def lefschetz_1_1_check(
        cls, diamond: HodgeDiamond, picard_number: int
    ) -> Dict[str, Any]:
        """
        Audit the Lefschetz (1, 1) theorem for divisor classes (p=1).

        The Lefschetz (1,1) theorem proves the Hodge conjecture for codimension 1:
          Hdg^2(X, Q) = H^2(X, Q) cap H^{1, 1}(X) is entirely generated by algebraic cycles (divisors).
        The Picard number rho(X) = rank NS(X) satisfies rho <= h^{1, 1}.
        """
        h11 = diamond.get_h(1, 1)
        is_subcritical = 0 <= picard_number <= h11
        all_algebraic = (picard_number == h11)

        return {
            "p": 1,
            "hodge_number_h11": h11,
            "picard_number_rho": picard_number,
            "picard_bound_satisfied": is_subcritical,
            "all_classes_algebraic": all_algebraic,
            "hodge_conjecture_status_for_p1": (
                "PROVED_BY_LEFSCHETZ_1_1" if is_subcritical else "INVALID_PICARD_RANK"
            ),
        }

    @classmethod
    def hard_lefschetz_primitive_decomposition(
        cls, diamond: HodgeDiamond
    ) -> Dict[str, Any]:
        """
        Compute primitive Betti numbers p_k via the Hard Lefschetz theorem.

        Hard Lefschetz states that L^k: H^{n-k} -> H^{n+k} is an isomorphism,
        leading to the primitive decomposition:
          b_k = sum_{i >= 0} p_{k - 2i}
          p_k = b_k - b_{k - 2} for k <= n.
        """
        n = diamond.complex_dim
        betti = [diamond.betti_number(k) for k in range(n + 1)]
        primitive_betti: List[int] = []

        is_valid = True
        for k in range(n + 1):
            if k < 2:
                pk = betti[k]
            else:
                pk = betti[k] - betti[k - 2]
            if pk < 0:
                is_valid = False
            primitive_betti.append(pk)

        return {
            "complex_dimension": n,
            "betti_numbers_up_to_n": betti,
            "primitive_betti_numbers": primitive_betti,
            "hard_lefschetz_valid": is_valid,
        }

    @classmethod
    def audit_atiyah_hirzebruch_barrier(
        cls, degree: int, is_torsion: bool
    ) -> Dict[str, Any]:
        """
        Evaluate candidate against the Atiyah-Hirzebruch (1962) barrier.

        Atiyah and Hirzebruch demonstrated that the *integral* Hodge conjecture fails
        due to non-trivial Steenrod operations on torsion cohomology classes.
        Therefore, the Hodge conjecture must be formulated strictly with rational coefficients Q.
        """
        barrier_triggered = is_torsion and degree >= 4
        return {
            "degree": degree,
            "is_torsion_class": is_torsion,
            "barrier_triggered": barrier_triggered,
            "consequence": (
                "Integral Hodge conjecture fails for torsion classes (Atiyah-Hirzebruch 1962). "
                "Candidate must use rational coefficients Q."
                if barrier_triggered
                else "No torsion barrier triggered. Rational Hodge formulation applicable."
            ),
        }
