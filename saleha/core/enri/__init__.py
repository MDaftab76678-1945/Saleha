"""ENRI Core -- Event-Native Recursive Intelligence (lazy PEP 562 exports)."""

from __future__ import annotations

import importlib
from typing import Any

_EXPORT_MAP: dict[str, tuple[str, str]] = {
    "DocumentChunk": ("saleha.core.enri.aa_capabilities", "DocumentChunk"),
    "FaithfulnessVerdict": ("saleha.core.enri.aa_capabilities", "FaithfulnessVerdict"),
    "analyze_csv_metric": ("saleha.core.enri.aa_capabilities", "analyze_csv_metric"),
    "chunk_long_document": ("saleha.core.enri.aa_capabilities", "chunk_long_document"),
    "localize_incident_root_cause": (
        "saleha.core.enri.aa_capabilities",
        "localize_incident_root_cause",
    ),
    "retrieve_relevant_chunks": ("saleha.core.enri.aa_capabilities", "retrieve_relevant_chunks"),
    "verify_grounded_citations": ("saleha.core.enri.aa_capabilities", "verify_grounded_citations"),
    "verify_output_constraints": ("saleha.core.enri.aa_capabilities", "verify_output_constraints"),
    "AdaptiveMemory": ("saleha.core.enri.adaptive_memory", "AdaptiveMemory"),
    "MemoryConflict": ("saleha.core.enri.adaptive_memory", "MemoryConflict"),
    "MemoryEntry": ("saleha.core.enri.adaptive_memory", "MemoryEntry"),
    "MorphogenesisResult": ("saleha.core.enri.code_morphogenesis", "MorphogenesisResult"),
    "SelfHealingRewriteResult": ("saleha.core.enri.code_morphogenesis", "SelfHealingRewriteResult"),
    "self_healing_rewrite": ("saleha.core.enri.code_morphogenesis", "self_healing_rewrite"),
    "synthesize_best_rewrite": ("saleha.core.enri.code_morphogenesis", "synthesize_best_rewrite"),
    "verify_and_apply_module_rewrite": (
        "saleha.core.enri.code_morphogenesis",
        "verify_and_apply_module_rewrite",
    ),
    "verify_and_apply_multi_file_rewrite": (
        "saleha.core.enri.code_morphogenesis",
        "verify_and_apply_multi_file_rewrite",
    ),
    "CoEvolutionReport": ("saleha.core.enri.coevolution", "CoEvolutionReport"),
    "CoupledCoEvolutionReport": ("saleha.core.enri.coevolution", "CoupledCoEvolutionReport"),
    "AlgorithmTournamentResult": ("saleha.core.enri.coevolution", "AlgorithmTournamentResult"),
    "evolve_algorithm_with_llm": ("saleha.core.enri.coevolution", "evolve_algorithm_with_llm"),
    "run_algorithm_tournament": ("saleha.core.enri.coevolution", "run_algorithm_tournament"),
    "run_coevolution_cycle": ("saleha.core.enri.coevolution", "run_coevolution_cycle"),
    "run_coupled_rule_and_dna_coevolution": (
        "saleha.core.enri.coevolution",
        "run_coupled_rule_and_dna_coevolution",
    ),
    "ComputationalIdentityChecker": (
        "saleha.core.enri.timescale_identity",
        "ComputationalIdentityChecker",
    ),
    "IdentityAuditReport": ("saleha.core.enri.timescale_identity", "IdentityAuditReport"),
    "IdentityInvariantConfig": ("saleha.core.enri.timescale_identity", "IdentityInvariantConfig"),
    "MultiTimescaleLoop": ("saleha.core.enri.timescale_identity", "MultiTimescaleLoop"),
    "TimescaleCycleReport": ("saleha.core.enri.timescale_identity", "TimescaleCycleReport"),
    "ReplayEpisode": ("saleha.core.memory.sleep_replay", "ReplayEpisode"),
    "SleepReplayConsolidator": ("saleha.core.memory.sleep_replay", "SleepReplayConsolidator"),
    "SleepReplayReport": ("saleha.core.memory.sleep_replay", "SleepReplayReport"),
    "AudioSynthesisResult": ("saleha.core.enri.omni_studio", "AudioSynthesisResult"),
    "ExternalScienceResult": ("saleha.core.enri.omni_studio", "ExternalScienceResult"),
    "ProteinProfile": ("saleha.core.enri.omni_studio", "ProteinProfile"),
    "RoboticsIKSolution": ("saleha.core.enri.omni_studio", "RoboticsIKSolution"),
    "SalehaOmniStudio": ("saleha.core.enri.omni_studio", "SalehaOmniStudio"),
    "VisionAnalysisResult": ("saleha.core.enri.omni_studio", "VisionAnalysisResult"),
    "WeatherPhysicsEstimate": ("saleha.core.enri.omni_studio", "WeatherPhysicsEstimate"),
    "DispatchOutcome": ("saleha.core.enri.cognitive_dispatcher", "DispatchOutcome"),
    "ENRICognitiveDispatcher": ("saleha.core.enri.cognitive_dispatcher", "ENRICognitiveDispatcher"),
    "ENRIDNAManager": ("saleha.core.enri.digital_dna", "ENRIDNAManager"),
    "ENRIGenome": ("saleha.core.enri.digital_dna", "ENRIGenome"),
    "ENRISimulator": ("saleha.core.enri.enri_simulator", "ENRISimulator"),
    "StepResult": ("saleha.core.enri.enri_simulator", "StepResult"),
    "default_enri_genome": ("saleha.core.enri.enri_simulator", "default_enri_genome"),
    "ENRIEvent": ("saleha.core.enri.event_engine", "ENRIEvent"),
    "EventEngine": ("saleha.core.enri.event_engine", "EventEngine"),
    "ExperimentResult": ("saleha.core.enri.experiments", "ExperimentResult"),
    "run_all_experiments": ("saleha.core.enri.experiments", "run_all_experiments"),
    "ENRIKnowledgeEngine": ("saleha.core.enri.knowledge_engine", "ENRIKnowledgeEngine"),
    "KnowledgeContext": ("saleha.core.enri.knowledge_engine", "KnowledgeContext"),
    "SearchVerifyResult": ("saleha.core.enri.knowledge_engine", "SearchVerifyResult"),
    "ErrorClass": ("saleha.core.enri.recursive_evaluator", "ErrorClass"),
    "EvaluationMetrics": ("saleha.core.enri.recursive_evaluator", "EvaluationMetrics"),
    "GateDecision": ("saleha.core.enri.recursive_evaluator", "GateDecision"),
    "RecursiveEvaluator": ("saleha.core.enri.recursive_evaluator", "RecursiveEvaluator"),
    "RESEARCH_ENGINE_CATALOG": ("saleha.core.enri.research_registry", "RESEARCH_ENGINE_CATALOG"),
    "ENRIResearchRegistry": ("saleha.core.enri.research_registry", "ENRIResearchRegistry"),
    "ResearchEngineSpec": ("saleha.core.enri.research_registry", "ResearchEngineSpec"),
    "ResearchProbeResult": ("saleha.core.enri.research_registry", "ResearchProbeResult"),
    "ResourceBudget": ("saleha.core.enri.resource_controller", "ResourceBudget"),
    "ResourceBudgetExceeded": ("saleha.core.enri.resource_controller", "ResourceBudgetExceeded"),
    "ResourceController": ("saleha.core.enri.resource_controller", "ResourceController"),
    "ENRINativeRustBridge": ("saleha.core.enri.rust_bridge", "ENRINativeRustBridge"),
    "RustAnchorReceipt": ("saleha.core.enri.rust_bridge", "RustAnchorReceipt"),
    "RustNativeStatus": ("saleha.core.enri.rust_bridge", "RustNativeStatus"),
    "ENRISubstrateBridge": ("saleha.core.enri.substrate_bridge", "ENRISubstrateBridge"),
    "SubstrateStepReport": ("saleha.core.enri.substrate_bridge", "SubstrateStepReport"),
    "isolated_hdc_path": ("saleha.core.enri.substrate_bridge", "isolated_hdc_path"),
    "HypergraphEdge": ("saleha.core.enri.topology_engine", "HypergraphEdge"),
    "PersistencePoint": ("saleha.core.enri.topology_engine", "PersistencePoint"),
    "TopologyEdge": ("saleha.core.enri.topology_engine", "TopologyEdge"),
    "TopologyEngine": ("saleha.core.enri.topology_engine", "TopologyEngine"),
    "TopologyMetrics": ("saleha.core.enri.topology_engine", "TopologyMetrics"),
    "DistillationExportReport": ("saleha.core.enri.training_distiller", "DistillationExportReport"),
    "QLoRALaunchResult": ("saleha.core.enri.training_distiller", "QLoRALaunchResult"),
    "HarnessEvalScore": ("saleha.core.enri.rule_evolve", "HarnessEvalScore"),
    "HarnessRuleVariant": ("saleha.core.enri.rule_evolve", "HarnessRuleVariant"),
    "DynamicStateField": ("saleha.core.enri.procedure_discovery", "DynamicStateField"),
    "DiscoveredProcedure": ("saleha.core.enri.procedure_discovery", "DiscoveredProcedure"),
    "EvolutionModelOutcome": ("saleha.core.enri.procedure_discovery", "EvolutionModelOutcome"),
    "ProcedureTask": ("saleha.core.enri.procedure_discovery", "ProcedureTask"),
    "StateFieldRegion": ("saleha.core.enri.procedure_discovery", "StateFieldRegion"),
    "ZeroLLMProcedureSynthesizer": (
        "saleha.core.enri.procedure_discovery",
        "ZeroLLMProcedureSynthesizer",
    ),
    "compare_evolution_models": (
        "saleha.core.enri.procedure_discovery",
        "compare_evolution_models",
    ),
    "RuleEvolutionReport": ("saleha.core.enri.rule_evolve", "RuleEvolutionReport"),
    "RuleEvolveEngine": ("saleha.core.enri.rule_evolve", "RuleEvolveEngine"),
    "SelfImprovementMemory": ("saleha.core.enri.rule_evolve", "SelfImprovementMemory"),
    "export_verified_trajectories": (
        "saleha.core.enri.training_distiller",
        "export_verified_trajectories",
    ),
    "launch_qlora_training": ("saleha.core.enri.training_distiller", "launch_qlora_training"),
}

__all__ = sorted(_EXPORT_MAP)


def __getattr__(name: str) -> Any:
    if name in _EXPORT_MAP:
        mod_path, attr = _EXPORT_MAP[name]
        mod = importlib.import_module(mod_path)
        return getattr(mod, attr)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
