"""
Saleha Core: Millennium Problem Registry & Mathematical Knowledge Base.

Maintains canonical definitions, active research domains, known theoretical
barriers, and ground-truth verification milestones for all 7 Clay Millennium problems.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from saleha.core.research.millennium_os.contracts import MillenniumDomain, ProblemStatus


@dataclass(frozen=True)
class MillenniumProblemSpec:
    """Rigorous specification of a Clay Millennium Prize Problem."""

    domain: MillenniumDomain
    title: str
    formal_statement: str
    field_of_mathematics: str
    status: ProblemStatus
    primary_machinery: List[str]
    known_barriers: List[str]
    benchmark_proof_available: bool = False
    clay_institution_notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain.value,
            "title": self.title,
            "formal_statement": self.formal_statement,
            "field_of_mathematics": self.field_of_mathematics,
            "status": self.status.value,
            "primary_machinery": list(self.primary_machinery),
            "known_barriers": list(self.known_barriers),
            "benchmark_proof_available": self.benchmark_proof_available,
            "clay_institution_notes": self.clay_institution_notes,
        }


class MillenniumRegistry:
    """Canonical registry containing mathematical specs for all 7 Millennium problems."""

    @classmethod
    def get_all_problems(cls) -> Dict[MillenniumDomain, MillenniumProblemSpec]:
        return {
            MillenniumDomain.RIEMANN_HYPOTHESIS: MillenniumProblemSpec(
                domain=MillenniumDomain.RIEMANN_HYPOTHESIS,
                title="The Riemann Hypothesis",
                formal_statement="zeta(s) = 0 and 0 < Re(s) < 1 implies Re(s) = 1/2.",
                field_of_mathematics="Analytic Number Theory & Complex Analysis",
                status=ProblemStatus.OPEN,
                primary_machinery=[
                    "Hardy Z-function & Riemann-Siegel formula",
                    "Dirichlet L-functions & character sums",
                    "Operator-theoretic Polya-Hilbert conjecture",
                    "Explicit formulas for prime distributions",
                ],
                known_barriers=[
                    "Landau-Siegel zeros & off-line exceptions",
                    "Baker-Heilbronn class number repulsion",
                ],
                clay_institution_notes="Clay Millennium Prize Problem 1",
            ),
            MillenniumDomain.P_VS_NP: MillenniumProblemSpec(
                domain=MillenniumDomain.P_VS_NP,
                title="P versus NP",
                formal_statement="P != NP (or P = NP) for Turing machine decision languages.",
                field_of_mathematics="Computational Complexity & Algorithm Theory",
                status=ProblemStatus.OPEN,
                primary_machinery=[
                    "Boolean circuit complexity (AC0, TC0, NC1)",
                    "SAT solvers & resolution proof complexity",
                    "Interactive proofs and PCP theorem",
                    "Descriptive complexity (Fagin's theorem)",
                ],
                known_barriers=[
                    "Relativization barrier (Baker, Gill, Solovay 1975)",
                    "Natural Proofs barrier (Razborov, Rudich 1997)",
                    "Algebrization barrier (Aaronson, Wigderson 2008)",
                ],
                clay_institution_notes="Clay Millennium Prize Problem 2",
            ),
            MillenniumDomain.NAVIER_STOKES: MillenniumProblemSpec(
                domain=MillenniumDomain.NAVIER_STOKES,
                title="Navier-Stokes Existence and Smoothness",
                formal_statement="Global existence and smoothness of solutions to the 3D incompressible Navier-Stokes equations with finite kinetic energy.",
                field_of_mathematics="Nonlinear Partial Differential Equations & Fluid Dynamics",
                status=ProblemStatus.OPEN,
                primary_machinery=[
                    "Leray-Hopf weak solutions & energy inequality",
                    "Sobolev spaces H^s(R^3) and Littlewood-Paley theory",
                    "Vorticity equation and Biot-Savart law",
                    "Critical and subcritical Besov spaces",
                ],
                known_barriers=[
                    "Vortex stretching mechanism (supercritical scaling)",
                    "Potential finite-time singularity / blow-up",
                ],
                clay_institution_notes="Clay Millennium Prize Problem 3",
            ),
            MillenniumDomain.BIRCH_SWINNERTON_DYER: MillenniumProblemSpec(
                domain=MillenniumDomain.BIRCH_SWINNERTON_DYER,
                title="Birch and Swinnerton-Dyer Conjecture",
                formal_statement="The algebraic rank of E(Q) equals the order of vanishing of L(E, s) at s = 1.",
                field_of_mathematics="Arithmetic Geometry & Elliptic Curves",
                status=ProblemStatus.OPEN,
                primary_machinery=[
                    "Modular forms and Shimura curves (Wiles et al.)",
                    "Heegner points & Gross-Zagier theorem",
                    "Euler systems and Kolyvagin's theorem",
                    "Shafarevich-Tate group finiteness",
                ],
                known_barriers=[
                    "Analytic continuation of L-functions for general varieties",
                    "Higher rank (rank >= 2) modular parametrization gaps",
                ],
                clay_institution_notes="Clay Millennium Prize Problem 4",
            ),
            MillenniumDomain.HODGE_CONJECTURE: MillenniumProblemSpec(
                domain=MillenniumDomain.HODGE_CONJECTURE,
                title="The Hodge Conjecture",
                formal_statement="On any projective complex manifold, every Hodge class is a rational linear combination of cohomology classes of algebraic cycles.",
                field_of_mathematics="Algebraic Geometry & Complex Cohomology",
                status=ProblemStatus.OPEN,
                primary_machinery=[
                    "de Rham and Dolbeault cohomology H^(p,q)(X)",
                    "Kaehler geometry and Hodge decomposition",
                    "Chow groups and algebraic cycle intersection",
                    "Lefschetz (1,1) theorem (proved for p=1)",
                ],
                known_barriers=[
                    "Non-algebraic complex submanifolds",
                    "Failure of integral Hodge conjecture (Atiyah-Hirzebruch counterexamples)",
                ],
                clay_institution_notes="Clay Millennium Prize Problem 5",
            ),
            MillenniumDomain.YANG_MILLS: MillenniumProblemSpec(
                domain=MillenniumDomain.YANG_MILLS,
                title="Yang-Mills Existence and Mass Gap",
                formal_statement="Quantum Yang-Mills theory exists rigorously on R^4 with compact gauge group G, and exhibits a positive mass gap Delta > 0.",
                field_of_mathematics="Constructive Quantum Field Theory & Mathematical Physics",
                status=ProblemStatus.OPEN,
                primary_machinery=[
                    "Wilson loops and lattice gauge theory",
                    "Axiomatic Wightman / Osterwalder-Schrader reconstruction",
                    "Renormalization group flow & asymptotic freedom",
                    "Glueball spectral gap analysis",
                ],
                known_barriers=[
                    "Non-perturbative 4D continuum limit",
                    "Ultraviolet divergence without classical background",
                ],
                clay_institution_notes="Clay Millennium Prize Problem 6",
            ),
            MillenniumDomain.POINCARE_BENCHMARK: MillenniumProblemSpec(
                domain=MillenniumDomain.POINCARE_BENCHMARK,
                title="The Poincare Conjecture (Ground Truth Benchmark)",
                formal_statement="Every simply connected, closed 3-manifold is homeomorphic to the 3-sphere S^3.",
                field_of_mathematics="Geometric Topology & Differential Geometry",
                status=ProblemStatus.SOLVED_BENCHMARK,
                primary_machinery=[
                    "Ricci flow with surgery (Hamilton, Perelman)",
                    "Perelman W-entropy and L-geodesic functional",
                    "Thurston geometrization conjecture",
                    "Canonical neighborhood theorem for pinching singularities",
                ],
                known_barriers=[
                    "Solved by Grigori Perelman (2002-2003), verified by Kleiner-Lott, Morgan-Tian, Cao-Zhu",
                ],
                benchmark_proof_available=True,
                clay_institution_notes="Clay Millennium Prize Problem 7 (Solved Benchmark)",
            ),
        }

    @classmethod
    def get_problem(cls, domain: MillenniumDomain) -> MillenniumProblemSpec:
        return cls.get_all_problems()[domain]
