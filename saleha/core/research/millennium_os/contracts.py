"""
Saleha Core: Millennium Research OS v0.1 (Data Contracts).

Defines epistemic evidence levels, research candidates, and domain classifications
for the unified mathematical research platform across the 7 Clay Millennium problems.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class MillenniumDomain(str, Enum):
    """The 7 Clay Mathematics Institute Millennium Prize Problems."""

    RIEMANN_HYPOTHESIS = "RIEMANN_HYPOTHESIS"
    P_VS_NP = "P_VS_NP"
    NAVIER_STOKES = "NAVIER_STOKES"
    BIRCH_SWINNERTON_DYER = "BIRCH_SWINNERTON_DYER"
    HODGE_CONJECTURE = "HODGE_CONJECTURE"
    YANG_MILLS = "YANG_MILLS"
    POINCARE_BENCHMARK = "POINCARE_BENCHMARK"


class EvidenceLevel(str, Enum):
    """Strict epistemic hierarchy: computational tests do not constitute proofs."""

    IDEA = "IDEA"
    COMPUTATIONAL_EVIDENCE = "COMPUTATIONAL_EVIDENCE"
    CONDITIONAL_RESULT = "CONDITIONAL_RESULT"
    COUNTEREXAMPLE_REFUTED = "COUNTEREXAMPLE_REFUTED"
    FORMALLY_VERIFIED = "FORMALLY_VERIFIED"


class ProblemStatus(str, Enum):
    """Global resolution status of a problem."""

    OPEN = "OPEN"
    SOLVED_BENCHMARK = "SOLVED_BENCHMARK"  # Poincaré Conjecture (Perelman)
    PROPOSED_REVIEW = "PROPOSED_REVIEW"


@dataclass
class ResearchCandidate:
    """A mathematical conjecture, intermediate lemma, or proof strategy under test."""

    id: str
    domain: MillenniumDomain
    statement: str
    assumptions: List[str] = field(default_factory=list)
    strategy: str = ""
    status: EvidenceLevel = EvidenceLevel.IDEA
    counterexamples: List[str] = field(default_factory=list)
    formal_proof_term: Optional[str] = None
    citations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "domain": self.domain.value,
            "statement": self.statement,
            "assumptions": list(self.assumptions),
            "strategy": self.strategy,
            "status": self.status.value,
            "counterexamples": list(self.counterexamples),
            "formal_proof_term": self.formal_proof_term,
            "citations": list(self.citations),
        }


@dataclass
class ResearchCycleResult:
    """Outcome of a single closed-loop research cycle."""

    candidate_id: str
    domain: MillenniumDomain
    initial_status: EvidenceLevel
    final_status: EvidenceLevel
    counterexample_found: bool
    numerical_passed: bool
    formal_verified: bool
    logs: List[str] = field(default_factory=list)
    duration_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "domain": self.domain.value,
            "initial_status": self.initial_status.value,
            "final_status": self.final_status.value,
            "counterexample_found": self.counterexample_found,
            "numerical_passed": self.numerical_passed,
            "formal_verified": self.formal_verified,
            "logs": list(self.logs),
            "duration_ms": self.duration_ms,
        }
