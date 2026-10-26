"""
Saleha Core: Computational Complexity & P vs NP Research Engine.

Provides automated testing for boolean formulas, resolution proof complexity,
Z3 SAT verification, and formal barrier auditing against the 3 known barriers
in complexity theory:
1. Relativization Barrier (Baker, Gill, Solovay 1975)
2. Natural Proofs Barrier (Razborov, Rudich 1997)
3. Algebrization Barrier (Aaronson, Wigderson 2008)
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import z3


@dataclass
class BarrierAuditReport:
    """Report auditing a candidate proof technique against known complexity barriers."""

    technique_name: str
    is_relativizing: bool
    is_natural: bool
    is_algebrizing: bool
    blocked_by_barriers: List[str]
    can_resolve_p_vs_np: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "technique_name": self.technique_name,
            "is_relativizing": self.is_relativizing,
            "is_natural": self.is_natural,
            "is_algebrizing": self.is_algebrizing,
            "blocked_by_barriers": list(self.blocked_by_barriers),
            "can_resolve_p_vs_np": self.can_resolve_p_vs_np,
        }


class ComplexityEngine:
    """Engine for complexity theory analysis and barrier auditing."""

    KNOWN_RELATIVIZING_TECHNIQUES: List[str] = [
        "diagonalization",
        "turing_reduction",
        "oracle_simulation",
        "time_hierarchy",
        "space_hierarchy",
    ]

    KNOWN_NATURAL_PROOFS_TECHNIQUES: List[str] = [
        "random_restriction",
        "hastad_switching_lemma",
        "monotone_circuit_lower_bound",
        "polynomial_method",
    ]

    def audit_proof_technique(self, technique_name: str, assumptions: List[str]) -> BarrierAuditReport:
        """
        Audit a candidate proof technique against Baker-Gill-Solovay, Razborov-Rudich,
        and Aaronson-Wigderson barriers.
        """
        technique_lower = technique_name.lower()
        blocked: List[str] = []

        is_relativizing = any(t in technique_lower for t in self.KNOWN_RELATIVIZING_TECHNIQUES) or any(
            "oracle" in a.lower() for a in assumptions
        )
        if is_relativizing:
            blocked.append("Relativization Barrier (Baker-Gill-Solovay 1975): holds in oracle worlds with P^A = NP^A and P^B != NP^B")

        is_natural = any(t in technique_lower for t in self.KNOWN_NATURAL_PROOFS_TECHNIQUES)
        if is_natural:
            blocked.append("Natural Proofs Barrier (Razborov-Rudich 1997): under pseudo-random functions, natural properties cannot prove super-polynomial circuit lower bounds")

        is_algebrizing = "low_degree_extension" in technique_lower or "arithmetization" in technique_lower
        if is_algebrizing:
            blocked.append("Algebrization Barrier (Aaronson-Wigderson 2008): algebraic oracle separations exist for IP = PSPACE")

        can_resolve = len(blocked) == 0

        return BarrierAuditReport(
            technique_name=technique_name,
            is_relativizing=is_relativizing,
            is_natural=is_natural,
            is_algebrizing=is_algebrizing,
            blocked_by_barriers=blocked,
            can_resolve_p_vs_np=can_resolve,
        )

    def test_sat_instance(self, clauses: List[List[int]], var_count: int) -> Dict[str, Any]:
        """
        Solve a boolean CNF formula using Z3 to test empirical SAT instances.
        Clauses are in standard DIMACS format (e.g. [[1, -2], [2, 3]]).
        """
        solver = z3.Solver()
        variables = {i: z3.Bool(f"x_{i}") for i in range(1, var_count + 1)}

        start = time.perf_counter()
        for clause in clauses:
            z3_clause = []
            for lit in clause:
                var_idx = abs(lit)
                if var_idx in variables:
                    var = variables[var_idx]
                    z3_clause.append(var if lit > 0 else z3.Not(var))
            if z3_clause:
                solver.add(z3.Or(*z3_clause))

        check_res = solver.check()
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        is_sat = check_res == z3.sat
        model_dict: Dict[str, bool] = {}
        if is_sat:
            m = solver.model()
            for i, v in variables.items():
                val = m.eval(v, model_completion=True)
                model_dict[f"x_{i}"] = bool(val)

        return {
            "satisfiable": is_sat,
            "status": "SAT" if is_sat else "UNSAT",
            "variable_count": var_count,
            "clause_count": len(clauses),
            "solve_time_ms": elapsed_ms,
            "assignment": model_dict if is_sat else None,
        }
