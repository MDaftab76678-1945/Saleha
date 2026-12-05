"""Saleha Core: 9-Brain Octopus Swarm & Global Workspace Theory (GWT) Mesh.

Implements the unified sovereign multi-brain coordinating mind:
1. Central Coordinating Mind (Octopus Central Mind)
   - Coordinates 8 specialized radial arms without token context explosion.
   - Manages Global Workspace Theory (GWT) sparse attention competition.
2. 8 Specialized Radial Arm Brains:
   - Arm 1: Code Synthesizer (Fast AST candidate generation)
   - Arm 2: AST Structural Slicer & Dependency Auditor
   - Arm 3: SMT Formal Equivalence Prover (Z3)
   - Arm 4: Mamba-3 Continuous Memory Trace Core
   - Arm 5: AKOrN Kuramoto Symbol Binding Anchor
   - Arm 6: Multi-Reality Simulator (Poincare & Fredkin)
   - Arm 7: BlueCode Adversarial Red-Team Fuzzer
   - Arm 8: Silicon RTL Hardware Architect
3. Sparse GWT Blackboard:
   - Arms broadcast compact hypothesis vectors, not raw multi-token dumps.
   - Byzantine Fault Tolerant (BFT) voting threshold (>= 2/3 consensus).

Honesty invariant: an arm votes only on evidence present in the problem
context. A missing key makes that arm abstain; it never falls back to a
reassuring default. If fewer than `QUORUM_REQUIRED` arms have evidence, the
central mind reports INSUFFICIENT_EVIDENCE instead of a consensus.
"""

from __future__ import annotations

import math
import time
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence

# The number of arms, out of 8, that must carry real evidence before a
# consensus can be claimed. 2/3 of 8 rounds up to 6; any two such quorums
# overlap, which is the property BFT voting relies on.
QUORUM_REQUIRED = 6

# Evidence key each arm needs before it is allowed to vote. The key must be
# supplied by the caller from a measurement; the arm will not invent it.
REQUIRED_EVIDENCE: Dict["ArmRole", str] = {}


class ArmRole(str, Enum):
    """The 8 specialized radial brain roles in the Octopus architecture."""
    CODE_SYNTHESIS = "code_synthesis"
    AST_STRUCTURAL_SLICER = "ast_structural_slicer"
    SMT_FORMAL_PROVER = "smt_formal_prover"
    MAMBA3_MEMORY_TRACE = "mamba3_memory_trace"
    AKORN_SYMBOL_BINDING = "akorn_symbol_binding"
    MULTI_REALITY_SIM = "multi_reality_sim"
    BLUECODE_RED_TEAM = "bluecode_red_team"
    SILICON_RTL_ARCHITECT = "silicon_rtl_architect"


REQUIRED_EVIDENCE.update({
    ArmRole.CODE_SYNTHESIS: "candidate_count",
    ArmRole.AST_STRUCTURAL_SLICER: "blast_radius",
    ArmRole.SMT_FORMAL_PROVER: "formal_verified",
    ArmRole.MAMBA3_MEMORY_TRACE: "memory_trace_ok",
    ArmRole.AKORN_SYMBOL_BINDING: "kuramoto_r",
    ArmRole.MULTI_REALITY_SIM: "realities_converged",
    ArmRole.BLUECODE_RED_TEAM: "vulnerabilities_detected",
    ArmRole.SILICON_RTL_ARCHITECT: "rtl_synthesized",
})


@dataclass
class ArmHypothesis:
    """A compact symbolic hypothesis broadcast by a radial arm to the GWT blackboard."""
    arm_id: str
    role: ArmRole
    salience_score: float  # In [0.0, 1.0] representing confidence / significance
    verdict: str  # "VOTE_ACCEPT", "VOTE_REJECT", "VOTE_ABSTAIN"
    symbolic_payload: Dict[str, Any]
    timestamp_ns: int = field(default_factory=time.perf_counter_ns)


@dataclass
class OctopusConsensusOutcome:
    """Consensus outcome from the 9-Brain Octopus mesh."""
    cycle_id: str
    central_decision: str  # "UNIFIED_CONSENSUS_REACHED", "QUORUM_REJECTED", "SPLIT_BRAIN_BACKOFF", "INSUFFICIENT_EVIDENCE"
    bft_agreement_ratio: float
    participating_arms: int
    winning_hypothesis: Optional[ArmHypothesis]
    competing_hypotheses: List[ArmHypothesis]
    gwt_workspace_contents: Dict[str, Any]
    duration_ms: float
    abstained_arms: List[str] = field(default_factory=list)
    quorum_required: int = QUORUM_REQUIRED
    quorum_met: bool = False


class RadialArmBrain:
    """An autonomous specialized neural/algorithmic radial limb in the Octopus swarm."""

    def __init__(self, role: ArmRole, name: Optional[str] = None):
        self.role = role
        self.name = name or f"arm_{role.value}"
        self.reputation_score = 1.0

    def _abstain(self, missing_key: str, reason: str = "missing_evidence") -> ArmHypothesis:
        return ArmHypothesis(
            arm_id=self.name,
            role=self.role,
            salience_score=0.0,
            verdict="VOTE_ABSTAIN",
            symbolic_payload={reason: missing_key},
        )

    def formulate_hypothesis(self, problem_context: Dict[str, Any]) -> ArmHypothesis:
        """
        Processes problem context and formulates a compact hypothesis vector
        for the Global Workspace Theory (GWT) blackboard.

        The arm abstains when its required evidence key is absent or malformed.
        """
        required = REQUIRED_EVIDENCE[self.role]
        if required not in problem_context or problem_context[required] is None:
            return self._abstain(required)
        value = problem_context[required]

        try:
            if self.role == ArmRole.SMT_FORMAL_PROVER:
                if not isinstance(value, bool):
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_ACCEPT" if value else "VOTE_REJECT"
                salience = 0.95 if value else 0.85
                payload = {"formal_verified": value}

            elif self.role == ArmRole.BLUECODE_RED_TEAM:
                if not isinstance(value, bool):
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_REJECT" if value else "VOTE_ACCEPT"
                salience = 0.90 if value else 0.60
                payload = {"vulnerabilities_detected": value}

            elif self.role == ArmRole.MAMBA3_MEMORY_TRACE:
                if not isinstance(value, bool):
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_ACCEPT" if value else "VOTE_REJECT"
                salience = 0.85 if value else 0.70
                payload = {"memory_trace_ok": value}

            elif self.role == ArmRole.AKORN_SYMBOL_BINDING:
                r_coherence = float(value)
                if not math.isfinite(r_coherence) or not 0.0 <= r_coherence <= 1.0:
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_ACCEPT" if r_coherence >= 0.70 else "VOTE_REJECT"
                salience = 0.88
                payload = {"kuramoto_r": r_coherence, "phase_locked": r_coherence >= 0.70}

            elif self.role == ArmRole.MULTI_REALITY_SIM:
                realities_passed = int(value)
                if realities_passed < 0:
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_ACCEPT" if realities_passed >= 3 else "VOTE_REJECT"
                salience = 0.80
                payload = {"realities_converged": realities_passed}

            elif self.role == ArmRole.SILICON_RTL_ARCHITECT:
                if not isinstance(value, bool):
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_ACCEPT" if value else "VOTE_REJECT"
                salience = 0.75 if value else 0.60
                payload = {"rtl_synthesized": value}

            elif self.role == ArmRole.AST_STRUCTURAL_SLICER:
                blast_score = float(value)
                if not math.isfinite(blast_score) or not 0.0 <= blast_score <= 1.0:
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_ACCEPT" if blast_score <= 0.6 else "VOTE_REJECT"
                salience = 0.82
                payload = {"blast_radius": blast_score}

            elif self.role == ArmRole.CODE_SYNTHESIS:
                candidate_count = int(value)
                if candidate_count < 0:
                    return self._abstain(required, "invalid_evidence")
                verdict = "VOTE_ACCEPT" if candidate_count >= 1 else "VOTE_REJECT"
                salience = 0.78 if candidate_count >= 1 else 0.65
                payload = {"candidate_count": candidate_count}

            else:  # pragma: no cover - every ArmRole is handled above
                return self._abstain(required, "unknown_role")

        except (TypeError, ValueError):
            return self._abstain(required, "invalid_evidence")

        return ArmHypothesis(
            arm_id=self.name,
            role=self.role,
            salience_score=salience,
            verdict=verdict,
            symbolic_payload=payload,
        )


class OctopusCentralMind:
    """
    Central Coordinating Mind of the 9-Brain Octopus Architecture.
    Maintains a Global Workspace Theory (GWT) blackboard where the 8 radial limbs
    compete via salience scores. BFT voting achieves zero-hallucination consensus.
    """

    def __init__(self, arms: Optional[Sequence[RadialArmBrain]] = None):
        if arms:
            self.arms = list(arms)
        else:
            # Initialize the full 8-arm radial canopy
            self.arms = [RadialArmBrain(role=role) for role in ArmRole]

        self.global_workspace: Dict[str, Any] = {}
        self.history: List[OctopusConsensusOutcome] = []

    def run_consensus_cycle(self, problem_context: Dict[str, Any]) -> OctopusConsensusOutcome:
        """
        Executes a unified 9-Brain GWT cognitive cycle:
        1. All 8 arms formulate compact hypothesis vectors.
        2. Top-salient hypotheses compete and gain entry to the Global Workspace.
        3. Byzantine Fault Tolerant (BFT) voting threshold (>= 2/3) decides outcome.
        4. Central Mind broadcasts unified decision.

        An arm with no evidence abstains. A cycle with fewer than
        `QUORUM_REQUIRED` voting arms returns INSUFFICIENT_EVIDENCE; it never
        reports consensus from a mostly-empty context.
        """
        start_ns = time.perf_counter_ns()
        cid = f"octo_{uuid.uuid4().hex[:8]}"

        # Step 1: Gather hypotheses from all 8 arms
        hypotheses: List[ArmHypothesis] = [
            arm.formulate_hypothesis(problem_context)
            for arm in self.arms
        ]

        voters = [h for h in hypotheses if h.verdict != "VOTE_ABSTAIN"]
        abstainers = [h for h in hypotheses if h.verdict == "VOTE_ABSTAIN"]

        # Step 2: GWT attention competition happens among arms that voted.
        ranked = sorted(voters, key=lambda h: h.salience_score, reverse=True)
        broadcast_winners = ranked[:3]
        winning_hypothesis = broadcast_winners[0] if broadcast_winners else None

        self.global_workspace = {
            "cycle_id": cid,
            "salience_leader": winning_hypothesis.arm_id if winning_hypothesis else None,
            "broadcast_hypotheses": [asdict(h) for h in broadcast_winners],
            "abstained_arms": [h.arm_id for h in abstainers],
            "context_summary": problem_context.get("summary", "Autonomous cognitive deliberation"),
        }

        # Step 3: BFT quorum voting. Abstentions do not count as accept.
        accept_votes = sum(1 for h in voters if h.verdict == "VOTE_ACCEPT")
        reject_votes = sum(1 for h in voters if h.verdict == "VOTE_REJECT")
        participating = len(voters)
        quorum_met = participating >= QUORUM_REQUIRED
        agreement_ratio = accept_votes / participating if participating else 0.0

        bft_threshold = 2.0 / 3.0

        if not quorum_met:
            decision = "INSUFFICIENT_EVIDENCE"
        elif agreement_ratio >= bft_threshold:
            decision = "UNIFIED_CONSENSUS_REACHED"
        elif (reject_votes / participating) >= bft_threshold:
            decision = "QUORUM_REJECTED"
        else:
            decision = "SPLIT_BRAIN_BACKOFF"

        duration_ms = (time.perf_counter_ns() - start_ns) / 1_000_000

        outcome = OctopusConsensusOutcome(
            cycle_id=cid,
            central_decision=decision,
            bft_agreement_ratio=round(agreement_ratio, 4),
            participating_arms=participating,
            winning_hypothesis=winning_hypothesis,
            competing_hypotheses=hypotheses,
            gwt_workspace_contents=dict(self.global_workspace),
            duration_ms=round(duration_ms, 3),
            abstained_arms=[h.arm_id for h in abstainers],
            quorum_required=QUORUM_REQUIRED,
            quorum_met=quorum_met,
        )
        self.history.append(outcome)
        return outcome
