"""AFT v1.5 Unified Intelligence Architecture Package."""

from saleha.core.aft.aor_live_bridge import (
    AORCKLiveBridge,
    BridgeAgentRecord,
    BridgeTaskRecord,
    BridgeTransactionRecord,
)
from saleha.core.aft.unified_engine import (
    ActionRequest,
    AuthorizationResult,
    CognitiveCycleResult,
    EvidenceRecord,
    ExecutionOutcome,
    ExecutionPlan,
    InvariantEnforcer,
    LearningDelta,
    ObservationContext,
    ReasoningOutput,
    SemanticContext,
    UnifiedCognitiveEngine,
    VerificationReport,
)

__all__ = [
    "AORCKLiveBridge",
    "BridgeAgentRecord",
    "BridgeTaskRecord",
    "BridgeTransactionRecord",
    "ActionRequest",
    "AuthorizationResult",
    "CognitiveCycleResult",
    "EvidenceRecord",
    "ExecutionOutcome",
    "ExecutionPlan",
    "InvariantEnforcer",
    "LearningDelta",
    "ObservationContext",
    "ReasoningOutput",
    "SemanticContext",
    "UnifiedCognitiveEngine",
    "VerificationReport",
]
