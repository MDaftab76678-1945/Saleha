"""ENRI Core v0.1 -- Event-Native Recursive Intelligence deterministic simulator."""

from saleha.core.enri.adaptive_memory import AdaptiveMemory, MemoryConflict, MemoryEntry
from saleha.core.enri.code_morphogenesis import (
    MorphogenesisResult,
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
    "ENRICognitiveDispatcher",
    "ENRIDNAManager",
    "ENRIEvent",
    "ENRIGenome",
    "ENRIKnowledgeEngine",
    "ENRISimulator",
    "ENRISubstrateBridge",
    "ErrorClass",
    "EvaluationMetrics",
    "EventEngine",
    "ExperimentResult",
    "GateDecision",
    "HypergraphEdge",
    "KnowledgeContext",
    "MemoryConflict",
    "MemoryEntry",
    "MorphogenesisResult",
    "PersistencePoint",
    "QLoRALaunchResult",
    "RecursiveEvaluator",
    "ResourceBudget",
    "ResourceBudgetExceeded",
    "ResourceController",
    "SearchVerifyResult",
    "StepResult",
    "SubstrateStepReport",
    "TopologyEdge",
    "TopologyEngine",
    "TopologyMetrics",
    "default_enri_genome",
    "export_verified_trajectories",
    "launch_qlora_training",
    "run_all_experiments",
    "run_coevolution_cycle",
    "synthesize_best_rewrite",
    "verify_and_apply_module_rewrite",
    "verify_and_apply_multi_file_rewrite",
]
