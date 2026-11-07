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
from saleha.core.research.millennium_os.engines.navier_stokes_engine import NavierStokesEngine
from saleha.core.research.millennium_os.engines.bsd_engine import BsdEngine, EllipticCurve, ECPoint
from saleha.core.research.millennium_os.engines.hodge_engine import HodgeDiamond, HodgeEngine
from saleha.core.research.millennium_os.engines.yang_mills_engine import YangMillsEngine, InstantonProfile
from saleha.core.research.millennium_os.cross_domain_mapper import (
    CrossDomainIsomorphismMapper,
    DomainBridge,
    IsomorphismType,
)
from saleha.core.research.millennium_os.hypothesis_evolution import (
    HypothesisEvolutionEngine,
    EvolvedHypothesis,
    MutationOperator,
)
from saleha.core.research.millennium_os.formal_exporter import (
    FormalKernelExporter,
    LeanExportResult,
)
from saleha.core.research.millennium_os.cegis_engine import (
    MillenniumCegisEngine,
    CegisIterationRecord,
    CegisSynthesisResult,
)
from saleha.core.research.millennium_os.autonomous_prover import (
    AutonomousConjectureProver,
    AutonomousProverStepRecord,
    VerifiedConjectureReceipt,
    AutonomousProverReport,
)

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
    "NavierStokesEngine",
    "BsdEngine",
    "EllipticCurve",
    "ECPoint",
    "HodgeDiamond",
    "HodgeEngine",
    "YangMillsEngine",
    "InstantonProfile",
    "CrossDomainIsomorphismMapper",
    "DomainBridge",
    "IsomorphismType",
    "HypothesisEvolutionEngine",
    "EvolvedHypothesis",
    "MutationOperator",
    "FormalKernelExporter",
    "LeanExportResult",
    "MillenniumCegisEngine",
    "CegisIterationRecord",
    "CegisSynthesisResult",
    "AutonomousConjectureProver",
    "AutonomousProverStepRecord",
    "VerifiedConjectureReceipt",
    "AutonomousProverReport",
]


