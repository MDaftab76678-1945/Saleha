"""
Saleha Core: Millennium Research OS v0.1.

Unified mathematical research platform across the 7 Clay Millennium problems.
"""

from saleha.core.research.millennium_os.contracts import (
    MillenniumDomain,
    EvidenceLevel,
    ProblemStatus,
    ResearchCandidate,
    ResearchCycleResult,
)
from saleha.core.research.millennium_os.millennium_registry import (
    MillenniumRegistry,
    MillenniumProblemSpec,
)
from saleha.core.research.millennium_os.candidate_generator import CandidateHypothesisGenerator
from saleha.core.research.millennium_os.counterexample_hunter import CounterexampleHunter, HunterScanReport
from saleha.core.research.millennium_os.research_director import MillenniumResearchDirector
from saleha.core.research.millennium_os.engines.complexity_engine import ComplexityEngine
from saleha.core.research.millennium_os.engines.poincare_engine import PoincareBenchmarkEngine

__all__ = [
    "MillenniumDomain",
    "EvidenceLevel",
    "ProblemStatus",
    "ResearchCandidate",
    "ResearchCycleResult",
    "MillenniumRegistry",
    "MillenniumProblemSpec",
    "MillenniumResearchDirector",
    "CandidateHypothesisGenerator",
    "CounterexampleHunter",
    "HunterScanReport",
    "ComplexityEngine",
    "PoincareBenchmarkEngine",
]
