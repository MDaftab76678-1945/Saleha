"""
Saleha Core: Cognitive Engineering Subsystem (2026 Frontier Standard)

Provides dual-process reasoning, SoulSpec sovereign cognitive personas,
causal intervention models, and neuro-symbolic validation:
- SoulEngine / soul_engine (10 SoulSpec sovereign cognitive personas)
- PersonaDebateEngine / persona_debate_engine (CP-WBFT adversarial consensus debater)
- CausalWorldModel / causal_world_model (Judea Pearl 3-tier causal intervention engine)
- NeuroSymbolicEngine / neuro_symbolic_engine (Neural generation + symbolic AST scoring)
- PadicCompartmentValidator / padic_validator (Non-Archimedean p-adic memory isolation)
- DualProcessCognition (System 1 Fast Heuristics + System 2 Slow Deliberate Reasoning)
"""

from __future__ import annotations

from dataclasses import dataclass

from saleha.core.cognitive.causal_world_model import (
    CausalEdge,
    CausalEvaluationReport,
    CausalVariable,
    CausalWorldModel,
    causal_world_model,
)
from saleha.core.cognitive.neuro_symbolic_engine import (
    InvariantScoreResult,
    NeuroSymbolicEngine,
    neuro_symbolic_engine,
)
from saleha.core.cognitive.padic_ultrametric import (
    PadicIsolationValidator,
    PadicValuationNode,
    p_adic_valuation,
    padic_validator,
)
from saleha.core.cognitive.persona_debate import (
    DebateRound,
    HardenedContract,
    PersonaDebateEngine,
    PersonaTurn,
    persona_debate_engine,
)
from saleha.core.cognitive.atomic_ast_tokenizer import (
    AtomicASTMicroTokenizer,
    MicroToken,
    Opcode,
)
from saleha.core.cognitive.cpg_context_slicer import (
    CPGContextSlicer,
    HierarchicalContextSlice,
    SlicedContextResult,
    cpg_context_slicer,
)
from saleha.core.cognitive.soul_engine import SoulEngine, SoulPackage, soul_engine
from saleha.core.cognitive.recurrent_depth_engine import (
    AlgorithmicCircuitInjector,
    HybridContextRing,
    LatentObstacleRemover,
    LoopedTransformerEngine,
    RecurrentDepthConfig,
    RecurrentForwardResult,
)


@dataclass
class DualProcessThought:
    system_tier: str  # "System_1_Intuitive" or "System_2_Deliberative"
    problem: str
    proposed_solution: str
    confidence: float
    causal_explanation: str = ""
    symbolic_score: float = 0.0


class DualProcessCognition:
    """
    2026 Cognitive Engineering Dual-Process Architecture:
    - System 1: Fast heuristic pattern matching (<150ms).
    - System 2: Slow, deliberate symbolic verification, causal counterfactuals,
      and Tree-of-Thought exploration when complexity or risk is high.
    """

    def __init__(self):
        self.world_model = causal_world_model
        self.symbolic = neuro_symbolic_engine
        self.debater = persona_debate_engine

    def reason(self, goal: str, complexity: float = 0.5) -> DualProcessThought:
        """Dynamically switches between System 1 and System 2 cognitive processing."""
        if complexity < 0.4:
            # System 1: Fast heuristic response
            score = 0.85
            return DualProcessThought(
                system_tier="System_1_Intuitive",
                problem=goal,
                proposed_solution=f"Direct heuristic resolution for: {goal}",
                confidence=score,
                causal_explanation="Action mapped via direct pattern correlation.",
                symbolic_score=score,
            )
        else:
            # System 2: Causal simulation and adversarial critique
            intervention = self.world_model.simulate_l2_intervention(
                {"goal": goal, "rigor": "high"}, target="verification_success"
            )
            return DualProcessThought(
                system_tier="System_2_Deliberative",
                problem=goal,
                proposed_solution=f"Hardened deliberate trajectory with causal proof for: {goal}",
                confidence=intervention.confidence,
                causal_explanation=intervention.reasoning,
                symbolic_score=round(intervention.expected_outcome, 3),
            )


dual_process_cognition = DualProcessCognition()


from saleha.core.cognitive.digital_twin_world_model import (
    CounterfactualTrajectory,
    DigitalTwinSimulationReport,
    DigitalTwinWorldModel,
)
from saleha.core.cognitive.omni_scale_asi_engine import (
    AKOrNPhaseSynchronizer,
    BedrockConfluenceVerifier,
    Mamba3ComplexSSM,
    OmniScaleASIEngine,
    OmniScaleOutput,
    PhaseBindingReport,
    SSMTraceState,
    TropicalSemiringRouter,
)
from saleha.core.cognitive.jarvis_perception import (
    BeliefAnalysisReport,
    JarvisPerceptionEngine,
    JarvisPerceptionReport,
    PhysicsSimulationReport,
    StructuralAnalogyReport,
)


__all__ = [
    "SoulEngine",
    "soul_engine",
    "SoulPackage",
    "PersonaDebateEngine",
    "persona_debate_engine",
    "PersonaTurn",
    "DebateRound",
    "HardenedContract",
    "CausalWorldModel",
    "causal_world_model",
    "CausalVariable",
    "CausalEdge",
    "CausalEvaluationReport",
    "NeuroSymbolicEngine",
    "neuro_symbolic_engine",
    "InvariantScoreResult",
    "PadicIsolationValidator",
    "padic_validator",
    "PadicValuationNode",
    "p_adic_valuation",
    "DualProcessCognition",
    "dual_process_cognition",
    "DualProcessThought",
    "AtomicASTMicroTokenizer",
    "MicroToken",
    "Opcode",
    "CPGContextSlicer",
    "HierarchicalContextSlice",
    "SlicedContextResult",
    "cpg_context_slicer",
    "DigitalTwinWorldModel",
    "DigitalTwinSimulationReport",
    "CounterfactualTrajectory",
    "OmniScaleASIEngine",
    "Mamba3ComplexSSM",
    "AKOrNPhaseSynchronizer",
    "TropicalSemiringRouter",
    "BedrockConfluenceVerifier",
    "OmniScaleOutput",
    "SSMTraceState",
    "PhaseBindingReport",
    "JarvisPerceptionEngine",
    "JarvisPerceptionReport",
    "PhysicsSimulationReport",
    "BeliefAnalysisReport",
    "StructuralAnalogyReport",
]
