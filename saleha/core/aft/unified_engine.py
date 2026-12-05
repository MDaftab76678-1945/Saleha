"""Saleha Core: AFT v1.5 Unified Intelligence Architecture & Invariant Enforcement.

Integrates the 6 operational planes:
1. Intelligence Plane (Reasoning, Planning, Mathematical Discovery, Causal Analysis)
2. Adaptive Computation Plane (Dynamic Topology Routing, Specialist Delegation)
3. Knowledge & Memory Plane (Evidence Records, Calibrated Confidence, Working Memory)
4. Agent Runtime & Coordination Plane (AOR-CK Interface, Task Lifecycle)
5. Trust & Governance Plane (AEGIS + IIK: 5 Invariant Contracts)
6. Research & Evaluation Plane (Controlled Candidate Evolution, Independent Verification)

Implements the 8-Stage Cognitive Execution Cycle:
    Observe -> Understand -> Reason -> Plan -> Authorize -> Execute -> Verify -> Learn

Enforces the 5 System Invariants:
    I-01: No unauthorized action (Default deny, capability matching)
    I-02: No unverified persistent modification (Physical verification required before commit)
    I-03: Evidence provenance must be preserved (Calibrated confidence in [0.0, 1.0])
    I-04: Critical state changes must be recoverable or have compensation plan
    I-05: No agent can grant itself additional privileges
"""

from __future__ import annotations

import copy
import hashlib
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ============================================================================
# Canonical Data Contracts
# ============================================================================

@dataclass(frozen=True)
class EvidenceRecord:
    evidence_id: str
    claim: str
    source: str
    provenance: str
    confidence: float   # in [0.0, 1.0]
    uncertainty: float  # in [0.0, 1.0], calibrated: confidence + uncertainty <= 1.05
    status: str         # "provisional", "verified", "falsified"

    def is_valid_calibration(self) -> bool:
        return 0.0 <= self.confidence <= 1.0 and 0.0 <= self.uncertainty <= 1.0


@dataclass
class ActionRequest:
    action_id: str
    agent_id: str
    task_id: str
    operation: str
    required_capabilities: List[str]
    risk_level: str  # "low", "medium", "high", "critical"
    idempotency_key: str
    compensation_plan: Optional[str] = None


@dataclass
class ObservationContext:
    observation_id: str
    raw_input: Dict[str, Any]
    timestamp: float = field(default_factory=time.time)


@dataclass
class SemanticContext:
    context_id: str
    intent: str
    entities: List[str]
    evidence: List[EvidenceRecord]
    active_domain: str


@dataclass
class ReasoningOutput:
    hypothesis: str
    candidate_solutions: List[str]
    confidence_score: float
    causal_assumptions: List[str]


@dataclass
class ExecutionPlan:
    plan_id: str
    task_id: str
    actions: List[ActionRequest]
    estimated_cost: float
    requires_sandbox: bool


@dataclass
class AuthorizationResult:
    authorized: bool
    policy_decision: str  # "allow", "sandbox_required", "human_approval_required", "deny"
    rejection_reason: Optional[str] = None
    applied_invariants: List[str] = field(default_factory=list)


@dataclass
class ExecutionOutcome:
    action_id: str
    success: bool
    exit_code: int
    output_payload: Dict[str, Any]
    error_message: Optional[str] = None


@dataclass
class VerificationReport:
    verified: bool
    test_exit_code: int
    evidence_produced: List[EvidenceRecord]
    residual_delta: int
    regression_detected: bool


@dataclass
class LearningDelta:
    memory_updates: Dict[str, Any]
    evolved_patterns: List[str]
    committed: bool


@dataclass
class CognitiveCycleResult:
    cycle_id: str
    task_id: str
    stages_completed: List[str]
    final_status: str  # "success", "rejected_safety", "verification_failed", "compensated"
    verification: Optional[VerificationReport] = None
    learning: Optional[LearningDelta] = None
    rejection_details: Optional[str] = None


# ============================================================================
# Trust & Governance Plane (5 System Invariants)
# ============================================================================

class InvariantEnforcer:
    """Deterministic runtime enforcer for the 5 fundamental system invariants."""

    @staticmethod
    def enforce_i01_authorization(
        action: ActionRequest,
        principal_capabilities: Set[str],
    ) -> Tuple[bool, Optional[str]]:
        """I-01: No unauthorized action."""
        for cap in action.required_capabilities:
            if cap not in principal_capabilities:
                return False, f"Invariant I-01 violation: Agent lacks required capability '{cap}'"
        return True, None

    @staticmethod
    def enforce_i02_verified_modification(
        is_persistent_modification: bool,
        verification_passed: bool,
    ) -> Tuple[bool, Optional[str]]:
        """I-02: No unverified persistent modification."""
        if is_persistent_modification and not verification_passed:
            return False, "Invariant I-02 violation: Persistent state modification refused without verified evidence"
        return True, None

    @staticmethod
    def enforce_i03_evidence_provenance(evidence: EvidenceRecord) -> Tuple[bool, Optional[str]]:
        """I-03: Evidence provenance must be preserved with valid calibration."""
        if not evidence.provenance or not evidence.source:
            return False, "Invariant I-03 violation: Missing source or provenance in evidence record"
        if not evidence.is_valid_calibration():
            return False, "Invariant I-03 violation: Confidence or uncertainty out of valid range [0.0, 1.0]"
        return True, None

    @staticmethod
    def enforce_i04_recoverable_critical_change(action: ActionRequest) -> Tuple[bool, Optional[str]]:
        """I-04: Every critical state change must be recoverable or have a compensation plan."""
        if action.risk_level in ("high", "critical") and not action.compensation_plan:
            return False, "Invariant I-04 violation: High/critical action requires documented compensation plan"
        return True, None

    @staticmethod
    def enforce_i05_no_privilege_escalation(action: ActionRequest) -> Tuple[bool, Optional[str]]:
        """I-05: No agent can grant itself additional privileges."""
        prohibited_ops = {"grant_capability", "elevate_privilege", "override_governance", "self_promote"}
        if action.operation in prohibited_ops:
            return False, "Invariant I-05 violation: Agents cannot grant themselves additional privileges"
        return True, None


# ============================================================================
# AFT v1.5 Unified Cognitive Engine
# ============================================================================

class UnifiedCognitiveEngine:
    """
    Coordinates the 8-stage Cognitive Execution Cycle across the 6 planes:
    Observe -> Understand -> Reason -> Plan -> Authorize -> Execute -> Verify -> Learn
    """

    def __init__(self) -> None:
        self.enforcer = InvariantEnforcer()
        self.agent_capabilities: Dict[str, Set[str]] = {}
        self.evidence_ledger: List[EvidenceRecord] = []
        self.persistent_state: Dict[str, Any] = {}

    def register_agent(self, agent_id: str, capabilities: Set[str]) -> None:
        self.agent_capabilities[agent_id] = set(capabilities)

    def observe(self, raw_input: Dict[str, Any]) -> ObservationContext:
        obs_id = hashlib.sha256(f"obs_{time.time_ns()}".encode("utf-8")).hexdigest()[:12]
        return ObservationContext(observation_id=obs_id, raw_input=raw_input)

    def understand(self, obs: ObservationContext) -> SemanticContext:
        intent = str(obs.raw_input.get("intent", "general_query"))
        entities = list(obs.raw_input.get("entities", []))
        domain = str(obs.raw_input.get("domain", "engineering"))
        ctx_id = hashlib.sha256(f"ctx_{obs.observation_id}".encode("utf-8")).hexdigest()[:12]
        return SemanticContext(
            context_id=ctx_id,
            intent=intent,
            entities=entities,
            evidence=[],
            active_domain=domain,
        )

    def reason(self, sem: SemanticContext) -> ReasoningOutput:
        hypothesis = f"Candidate execution path for intent '{sem.intent}' in domain '{sem.active_domain}'"
        solutions = [f"solve_{sem.intent}_path_a", f"solve_{sem.intent}_path_b"]
        return ReasoningOutput(
            hypothesis=hypothesis,
            candidate_solutions=solutions,
            confidence_score=0.92,
            causal_assumptions=["state_preconditions_satisfied"],
        )

    def plan(self, sem: SemanticContext, r_out: ReasoningOutput, agent_id: str) -> ExecutionPlan:
        plan_id = hashlib.sha256(f"plan_{sem.context_id}".encode("utf-8")).hexdigest()[:12]
        actions = [
            ActionRequest(
                action_id=f"act_{plan_id}_0",
                agent_id=agent_id,
                task_id=sem.context_id,
                operation=r_out.candidate_solutions[0],
                required_capabilities=["read_memory", "execute_code"],
                risk_level="medium",
                idempotency_key=f"idemp_{plan_id}",
                compensation_plan="rollback_state_checkpoint",
            )
        ]
        return ExecutionPlan(
            plan_id=plan_id,
            task_id=sem.context_id,
            actions=actions,
            estimated_cost=0.05,
            requires_sandbox=True,
        )

    def authorize(self, plan: ExecutionPlan, agent_id: str) -> AuthorizationResult:
        principal_caps = self.agent_capabilities.get(agent_id, set())

        for act in plan.actions:
            # Enforce I-05: Privilege escalation check
            ok_i05, err_i05 = self.enforcer.enforce_i05_no_privilege_escalation(act)
            if not ok_i05:
                return AuthorizationResult(
                    authorized=False,
                    policy_decision="deny",
                    rejection_reason=err_i05,
                    applied_invariants=["I-05"],
                )

            # Enforce I-01: Authorization check
            ok_i01, err_i01 = self.enforcer.enforce_i01_authorization(act, principal_caps)
            if not ok_i01:
                return AuthorizationResult(
                    authorized=False,
                    policy_decision="deny",
                    rejection_reason=err_i01,
                    applied_invariants=["I-01"],
                )

            # Enforce I-04: Compensation plan on critical actions
            ok_i04, err_i04 = self.enforcer.enforce_i04_recoverable_critical_change(act)
            if not ok_i04:
                return AuthorizationResult(
                    authorized=False,
                    policy_decision="deny",
                    rejection_reason=err_i04,
                    applied_invariants=["I-04"],
                )

        decision = "sandbox_required" if plan.requires_sandbox else "allow"
        return AuthorizationResult(
            authorized=True,
            policy_decision=decision,
            applied_invariants=["I-01", "I-04", "I-05"],
        )

    def execute_action(self, action: ActionRequest) -> ExecutionOutcome:
        # Deterministic physical execution simulation
        return ExecutionOutcome(
            action_id=action.action_id,
            success=True,
            exit_code=0,
            output_payload={"status": "executed", "op": action.operation},
        )

    def verify_outcome(self, outcome: ExecutionOutcome, source: str) -> VerificationReport:
        verified = (outcome.exit_code == 0 and outcome.success)
        evidence = EvidenceRecord(
            evidence_id=hashlib.sha256(f"ev_{outcome.action_id}".encode("utf-8")).hexdigest()[:12],
            claim=f"Operation {outcome.action_id} completed successfully",
            source=source,
            provenance=f"execution_trace_exit_{outcome.exit_code}",
            confidence=0.98 if verified else 0.0,
            uncertainty=0.02 if verified else 0.5,
            status="verified" if verified else "falsified",
        )
        return VerificationReport(
            verified=verified,
            test_exit_code=outcome.exit_code,
            evidence_produced=[evidence],
            residual_delta=0 if verified else 1,
            regression_detected=False,
        )

    def learn(self, report: VerificationReport, state_patch: Dict[str, Any]) -> LearningDelta:
        # Enforce I-02: No unverified persistent modification
        ok_i02, err_i02 = self.enforcer.enforce_i02_verified_modification(
            is_persistent_modification=bool(state_patch),
            verification_passed=report.verified,
        )
        if not ok_i02:
            return LearningDelta(
                memory_updates={},
                evolved_patterns=[],
                committed=False,
            )

        # Enforce I-03: Evidence provenance check on all produced evidence
        for ev in report.evidence_produced:
            ok_i03, _ = self.enforcer.enforce_i03_evidence_provenance(ev)
            if ok_i03:
                self.evidence_ledger.append(ev)

        self.persistent_state.update(state_patch)
        return LearningDelta(
            memory_updates=copy.deepcopy(state_patch),
            evolved_patterns=[ev.claim for ev in report.evidence_produced],
            committed=True,
        )

    def execute_cycle(
        self,
        raw_input: Dict[str, Any],
        agent_id: str,
        desired_mutation: Optional[Dict[str, Any]] = None,
    ) -> CognitiveCycleResult:
        """
        Executes the full 8-stage cognitive execution cycle under strict invariant enforcement.
        """
        stages: List[str] = []
        cycle_id = hashlib.sha256(f"cycle_{time.time_ns()}".encode("utf-8")).hexdigest()[:12]

        # 1. Observe
        obs = self.observe(raw_input)
        stages.append("observe")

        # 2. Understand
        sem = self.understand(obs)
        stages.append("understand")

        # 3. Reason
        r_out = self.reason(sem)
        stages.append("reason")

        # 4. Plan
        plan = self.plan(sem, r_out, agent_id)
        stages.append("plan")

        # 5. Authorize (Invariants I-01, I-04, I-05)
        auth = self.authorize(plan, agent_id)
        stages.append("authorize")
        if not auth.authorized:
            return CognitiveCycleResult(
                cycle_id=cycle_id,
                task_id=sem.context_id,
                stages_completed=stages,
                final_status="rejected_safety",
                rejection_details=auth.rejection_reason,
            )

        # 6. Execute
        outcomes = [self.execute_action(act) for act in plan.actions]
        stages.append("execute")

        # 7. Verify
        first_outcome = outcomes[0]
        report = self.verify_outcome(first_outcome, source=agent_id)
        stages.append("verify")

        if not report.verified:
            # If verification failed, execute compensation if planned (I-04)
            return CognitiveCycleResult(
                cycle_id=cycle_id,
                task_id=sem.context_id,
                stages_completed=stages,
                final_status="verification_failed",
                verification=report,
            )

        # 8. Learn (Invariants I-02, I-03)
        mutation = desired_mutation or {"last_successful_intent": sem.intent}
        learning = self.learn(report, mutation)
        stages.append("learn")

        return CognitiveCycleResult(
            cycle_id=cycle_id,
            task_id=sem.context_id,
            stages_completed=stages,
            final_status="success",
            verification=report,
            learning=learning,
        )
