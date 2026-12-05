"""
Saleha Core: Recursive Self-Improvement (RSI) Engine Package.

Provides autonomous recursive self-improvement architectures combining:
1. Multi-generational Quality-Diversity (MAP-Elites) stepping-stone evolution
2. AST algorithmic mutations and test-time search synthesis
3. Dual formal SMT equivalence proofs (Z3) and empirical sandbox execution
4. Atomic hotpath promotion via NanosecondAdaptiveKernel with zero runtime downtime
"""

from saleha.core.rsi.cosmic_rea_engine import (
    ArchitectureCandidate,
    BlueCodeRedTeamValidator,
    CosmicREACycleResult,
    CosmicREAEngine,
    DistributedRuntimeCoordinator,
    ExperimentRecord,
    ImprovementStrategy,
    PersistentKnowledgeBase,
    RedTeamReport,
    SERAEvaluationRubric,
    SERAMetaEvaluator,
    SERAReport,
    SubtaskSpec,
)
from saleha.core.rsi.rsi_engine import (
    RecursiveSelfImprovementEngine,
    RSICandidate,
    RSIGenerationResult,
    rsi_engine,
)

__all__ = [
    "RSICandidate",
    "RSIGenerationResult",
    "RecursiveSelfImprovementEngine",
    "rsi_engine",
    "ArchitectureCandidate",
    "BlueCodeRedTeamValidator",
    "CosmicREAEngine",
    "CosmicREACycleResult",
    "DistributedRuntimeCoordinator",
    "ExperimentRecord",
    "ImprovementStrategy",
    "PersistentKnowledgeBase",
    "RedTeamReport",
    "SERAEvaluationRubric",
    "SERAMetaEvaluator",
    "SERAReport",
    "SubtaskSpec",
]

