"""ENRI Core v0.1 -- Event-Native Recursive Intelligence deterministic simulator."""

from saleha.core.enri.aa_capabilities import (
    DocumentChunk,
    FaithfulnessVerdict,
    analyze_csv_metric,
    chunk_long_document,
    localize_incident_root_cause,
    retrieve_relevant_chunks,
    verify_grounded_citations,
    verify_output_constraints,
)
from saleha.core.enri.adaptive_memory import AdaptiveMemory, MemoryConflict, MemoryEntry
from saleha.core.enri.code_morphogenesis import (
    MorphogenesisResult,
    SelfHealingRewriteResult,
    self_healing_rewrite,
    synthesize_best_rewrite,
    verify_and_apply_module_rewrite,
    verify_and_apply_multi_file_rewrite,
)
from saleha.core.enri.coevolution import CoEvolutionReport, run_coevolution_cycle
from saleha.core.enri.cognitive_dispatcher import DispatchOutcome, ENRICognitiveDispatcher
from saleha.core.enri.digital_dna import ENRIDNAManager, ENRIGenome
from saleha.core.enri.enri_simulator import ENRISimulator, StepResult, default_enri_genome
from saleha.core.enri.event_engine import ENRIEvent, EventEngine
from saleha.core.enri.experiments import ExperimentResult, run_all_experiments
from saleha.core.enri.knowledge_engine import (
    ENRIKnowledgeEngine,
    KnowledgeContext,
    SearchVerifyResult,
)
from saleha.core.enri.recursive_evaluator import (
    ErrorClass,
    EvaluationMetrics,
    GateDecision,
    RecursiveEvaluator,
)
from saleha.core.enri.research_registry import (
    RESEARCH_ENGINE_CATALOG,
    ENRIResearchRegistry,
    ResearchEngineSpec,
    ResearchProbeResult,
)
from saleha.core.enri.resource_controller import (
    ResourceBudget,
    ResourceBudgetExceeded,
    ResourceController,
)
from saleha.core.enri.substrate_bridge import ENRISubstrateBridge, SubstrateStepReport
from saleha.core.enri.topology_engine import (
    HypergraphEdge,
    PersistencePoint,
    TopologyEdge,
    TopologyEngine,
    TopologyMetrics,
)
from saleha.core.enri.training_distiller import (
    DistillationExportReport,
    QLoRALaunchResult,
    export_verified_trajectories,
    launch_qlora_training,
)

__all__ = [
    "AdaptiveMemory",
    "CoEvolutionReport",
    "DispatchOutcome",
    "DistillationExportReport",
    "DocumentChunk",
    "ENRICognitiveDispatcher",
    "ENRIDNAManager",
    "ENRIEvent",
    "ENRIGenome",
    "ENRIKnowledgeEngine",
    "ENRIResearchRegistry",
    "ENRISimulator",
    "ENRISubstrateBridge",
    "ErrorClass",
    "EvaluationMetrics",
    "EventEngine",
    "ExperimentResult",
    "FaithfulnessVerdict",
    "GateDecision",
    "HypergraphEdge",
    "KnowledgeContext",
    "MemoryConflict",
    "MemoryEntry",
    "MorphogenesisResult",
    "PersistencePoint",
    "QLoRALaunchResult",
    "RESEARCH_ENGINE_CATALOG",
    "RecursiveEvaluator",
    "ResearchEngineSpec",
    "ResearchProbeResult",
    "ResourceBudget",
    "ResourceBudgetExceeded",
    "ResourceController",
    "SearchVerifyResult",
    "SelfHealingRewriteResult",
    "StepResult",
    "SubstrateStepReport",
    "TopologyEdge",
    "TopologyEngine",
    "TopologyMetrics",
    "analyze_csv_metric",
    "chunk_long_document",
    "default_enri_genome",
    "export_verified_trajectories",
    "launch_qlora_training",
    "localize_incident_root_cause",
    "retrieve_relevant_chunks",
    "run_all_experiments",
    "run_coevolution_cycle",
    "self_healing_rewrite",
    "synthesize_best_rewrite",
    "verify_and_apply_module_rewrite",
    "verify_and_apply_multi_file_rewrite",
    "verify_grounded_citations",
    "verify_output_constraints",
]
