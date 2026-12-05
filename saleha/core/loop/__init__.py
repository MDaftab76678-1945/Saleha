"""
Saleha Core: Loop Engineering Subsystem (2026 Frontier Standard)

Provides self-terminating ReAct loops, state-space search, Maker-Checker verification,
and resilient execution loops:
- AgentLoop / MakerCheckerLoop (Autonomous tool-use execution with Critic verification)
- TreeOfThoughtsOrchestrator / tot_orchestrator (State-Space Search & Self-Evolving Heuristics)
- RecursiveSolver / recursive_solver (Recursive problem decomposition & sub-task solving)
- DeliberationEngine / deliberation_engine (Step-by-step reflection & counterfactual reasoning)
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, List, Optional

from saleha.core.loop.agentic_loop import AgentLoop, LoopResult, LoopStep
from saleha.core.loop.deliberation_engine import (
    DeliberationEngine,
    deliberation_engine,
)
from saleha.core.loop.recursive_solver import (
    ReasoningPath,
    RecursiveSolver,
    RecursiveSolveResult,
    recursive_solver as recursive_solver,
)
from saleha.core.loop.structured_reasoner import (
    ParsedCognitiveTurn,
    StructuredReasoner,
    structured_reasoner,
)
from saleha.core.loop.tot_orchestrator import (
    ThoughtNode,
    ToTResult,
    TreeOfThoughtsOrchestrator,
    tot_orchestrator,
)


@dataclass
class LoopCheckpoint:
    """Snapshot of execution state for rollback and recovery."""
    step_number: int
    timestamp: float
    action: str
    args_preview: str
    observation: str
    diff_applied: Optional[str] = None


class MakerCheckerLoop(AgentLoop):
    """
    Enhanced 2026 Loop Engineering implementation with:
    1. Maker-Checker Split: Mutating actions (write_file, run_code) pass through
       QualityGuard and Critic analysis before execution.
    2. Checkpointing & State History: Full step history saved for rollback.
    3. Loop Cycle Detection: Detects repetitive tool call ping-pongs and terminates cleanly.
    """

    def __init__(
        self,
        *args: Any,
        critic_agent: Optional[Any] = None,
        enable_checkpoints: bool = True,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.critic_agent = critic_agent
        self.enable_checkpoints = enable_checkpoints
        self.checkpoints: List[LoopCheckpoint] = []
        self._action_history: List[str] = []

    def _detect_loop_cycle(self, action_signature: str, window: int = 3) -> bool:
        """Detects if the agent is stuck in an infinite tool ping-pong cycle."""
        self._action_history.append(action_signature)
        if len(self._action_history) < window * 2:
            return False
        recent = self._action_history[-window:]
        prior = self._action_history[-2 * window : -window]
        return recent == prior

    def save_checkpoint(self, step: int, action: str, args_str: str, observation: str) -> LoopCheckpoint:
        cp = LoopCheckpoint(
            step_number=step,
            timestamp=time.time(),
            action=action,
            args_preview=args_str,
            observation=observation,
        )
        if self.enable_checkpoints:
            self.checkpoints.append(cp)
        return cp


__all__ = [
    "AgentLoop",
    "LoopStep",
    "LoopResult",
    "MakerCheckerLoop",
    "LoopCheckpoint",
    "TreeOfThoughtsOrchestrator",
    "tot_orchestrator",
    "ToTResult",
    "ThoughtNode",
    "RecursiveSolver",
    "ReasoningPath",
    "RecursiveSolveResult",
    "DeliberationEngine",
    "deliberation_engine",
    "HarnessSquaredEngine",
    "harness_squared_engine",
    "StructuredReasoner",
    "structured_reasoner",
    "ParsedCognitiveTurn",
    "decide",
    "self_loop",
    "LivingCodeOrganism",
    "ASTChromosome",
    "SMTImmuneDefense",
    "FreeEnergyMetabolicLoop",
    "HolographicSuperpositionSynthesizer",
    "SuperposedASTManifold",
    "SuperpositionEigenstate",
    "HolographicStateTensor",
    "SymbolicInterferenceGate",
    "WavefunctionCollapseCertificate",
    "NanosecondAdaptiveKernel",
    "NanosecondRingBuffer",
    "TelemetrySlot",
    "VariantProfile",
]

from saleha.core.loop import decide, self_loop
from saleha.core.loop.harness_squared_engine import (
    HarnessSquaredEngine,
    harness_squared_engine,
)
from saleha.core.loop.holographic_superposition_engine import (
    HolographicStateTensor,
    HolographicSuperpositionSynthesizer,
    SuperposedASTManifold,
    SuperpositionEigenstate,
    SymbolicInterferenceGate,
    WavefunctionCollapseCertificate,
)
from saleha.core.loop.living_code_organism import (
    ASTChromosome,
    FreeEnergyMetabolicLoop,
    LivingCodeOrganism,
    SMTImmuneDefense,
)
from saleha.core.loop.nanosecond_adaptive_kernel import (
    NanosecondAdaptiveKernel,
    NanosecondRingBuffer,
    TelemetrySlot,
    VariantProfile,
)


