"""Six-Loop COSMIC-REA Architecture Components (Dec 2026 Research Synthesis).

Implements the coupled-loop building blocks that keep recursive self-improvement
honest, measurable, and transactionally safe:
1. Waiting for Godel (arXiv:2612.06167): separates solver fitness F_solver from
   improver/editor fitness F_improver on identical frozen targets.
2. Verification Plateau & Retrospective Verifier Distillation (arXiv:2612.12902):
   tracks coverage vs selection vs realized accuracy and distills a lightweight
   logistic verifier gated by a one-use held-out validation set.
3. PACE Compute-Matched Evaluator (arXiv:2611.17610): compares multi-agent systems
   against compute-matched single-agent baselines and flags split-view evidence.
4. ASGM Organization Evolver (arXiv:2612.12732): evolves multi-agent role graphs
   under strict non-inheritance of privileges (new roles start with empty caps).
5. RSInfer Transactional Runtime Engine (arXiv:2612.05815): separates immutable
   resident state identities from hot-reloadable stateless modules with epoch
   transactions, deterministic rollback, and isolated cold-start verification.
"""

from __future__ import annotations

import copy
import hashlib
import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

# ============================================================================
# 1. Solver vs Improver Split (Waiting for Godel, arXiv:2612.06167)
# ============================================================================


@dataclass
class EditOutcome:
    """Outcome of asking an editor version to improve a frozen target system."""

    editor_id: str
    target_id: str
    accepted: bool
    regressed: bool
    score_delta: float
    tokens_used: int


@dataclass
class SolverImproverReport:
    """Independent metrics distinguishing F_solver from F_improver."""

    editor_id: str
    f_solver_accuracy: float
    f_solver_tokens_per_task: float
    f_improver_accept_rate: float
    f_improver_regression_rate: float
    f_improver_mean_delta: float
    f_improver_tokens_per_accepted: float
    improver_outperformed_baseline: Optional[bool] = None


class SolverImproverEvaluator:
    """Evaluates whether an evolved agent actually improves at improving."""

    @staticmethod
    def evaluate_editor(
        editor_id: str,
        solver_results: List[Tuple[bool, int]],
        edit_outcomes: List[EditOutcome],
        baseline_report: Optional[SolverImproverReport] = None,
    ) -> SolverImproverReport:
        if solver_results:
            solver_acc = sum(1 for ok, _ in solver_results if ok) / len(solver_results)
            solver_tok = sum(t for _, t in solver_results) / len(solver_results)
        else:
            solver_acc = 0.0
            solver_tok = 0.0

        relevant = [e for e in edit_outcomes if e.editor_id == editor_id]
        if relevant:
            accepted_list = [e for e in relevant if e.accepted]
            accept_rate = len(accepted_list) / len(relevant)
            reg_rate = sum(1 for e in relevant if e.regressed) / len(relevant)
            mean_delta = sum(e.score_delta for e in relevant) / len(relevant)
            total_tokens = sum(e.tokens_used for e in relevant)
            tok_per_acc = (total_tokens / len(accepted_list)) if accepted_list else math.inf
        else:
            accept_rate = 0.0
            reg_rate = 0.0
            mean_delta = 0.0
            tok_per_acc = math.inf

        outperformed: Optional[bool] = None
        if baseline_report is not None:
            # Strict RSI criterion: higher accept rate or higher mean delta with no regression spike.
            outperformed = (
                (accept_rate > baseline_report.f_improver_accept_rate or mean_delta > baseline_report.f_improver_mean_delta)
                and reg_rate <= baseline_report.f_improver_regression_rate
            )

        return SolverImproverReport(
            editor_id=editor_id,
            f_solver_accuracy=round(solver_acc, 4),
            f_solver_tokens_per_task=round(solver_tok, 2),
            f_improver_accept_rate=round(accept_rate, 4),
            f_improver_regression_rate=round(reg_rate, 4),
            f_improver_mean_delta=round(mean_delta, 4),
            f_improver_tokens_per_accepted=(round(tok_per_acc, 2) if math.isfinite(tok_per_acc) else math.inf),
            improver_outperformed_baseline=outperformed,
        )


# ============================================================================
# 2. Verification Plateau & Retrospective Verifier Distillation (arXiv:2612.12902)
# ============================================================================


@dataclass
class VerifierTrace:
    """Post-execution evidence record for one candidate in a pool."""

    task_id: str
    candidate_id: str
    features: List[float]  # e.g. [exit_ok, ast_ok, norm_tests, -norm_diff, -error_flag]
    actually_passed: bool
    selected_by_verifier: bool = False


@dataclass
class PlateauMetrics:
    """Three distinct accuracy metrics exposing the verification plateau gap."""

    tasks_evaluated: int
    candidate_coverage: float
    selection_accuracy: float
    realized_accuracy: float
    plateau_gap: float
    false_acceptance_rate: float
    false_rejection_rate: float
    calibration_ece: float


class VerificationPlateauTracker:
    """Computes oracle coverage, selection accuracy, realized accuracy, and ECE."""

    @staticmethod
    def compute(
        traces: List[VerifierTrace],
        predicted_probs: Optional[Dict[Tuple[str, str], float]] = None,
        num_bins: int = 5,
    ) -> PlateauMetrics:
        by_task: Dict[str, List[VerifierTrace]] = {}
        for tr in traces:
            by_task.setdefault(tr.task_id, []).append(tr)

        if not by_task:
            return PlateauMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

        n_tasks = len(by_task)
        covered = 0
        selected_when_covered = 0
        realized = 0
        false_accepts = 0
        total_selected = 0
        false_rejects = 0
        total_passing = 0

        for pool in by_task.values():
            has_pass = any(t.actually_passed for t in pool)
            chosen = [t for t in pool if t.selected_by_verifier]
            total_passing += sum(1 for t in pool if t.actually_passed)
            if has_pass:
                covered += 1
            if chosen:
                pick = chosen[0]
                total_selected += 1
                if pick.actually_passed:
                    realized += 1
                    if has_pass:
                        selected_when_covered += 1
                else:
                    false_accepts += 1
                    if has_pass:
                        false_rejects += 1
            elif has_pass:
                false_rejects += 1

        coverage = covered / n_tasks
        sel_acc = (selected_when_covered / covered) if covered else 0.0
        realized_acc = realized / n_tasks
        gap = coverage - realized_acc
        far = (false_accepts / total_selected) if total_selected else 0.0
        frr = (false_rejects / covered) if covered else 0.0

        ece = 0.0
        if predicted_probs:
            bins: List[List[Tuple[float, float]]] = [[] for _ in range(num_bins)]
            for tr in traces:
                key = (tr.task_id, tr.candidate_id)
                if key in predicted_probs:
                    p = max(0.0, min(1.0, predicted_probs[key]))
                    idx = min(num_bins - 1, int(p * num_bins))
                    bins[idx].append((p, 1.0 if tr.actually_passed else 0.0))
            total_n = sum(len(b) for b in bins)
            if total_n > 0:
                for b in bins:
                    if b:
                        mean_p = sum(x[0] for x in b) / len(b)
                        mean_y = sum(x[1] for x in b) / len(b)
                        ece += (len(b) / total_n) * abs(mean_p - mean_y)

        return PlateauMetrics(
            tasks_evaluated=n_tasks,
            candidate_coverage=round(coverage, 4),
            selection_accuracy=round(sel_acc, 4),
            realized_accuracy=round(realized_acc, 4),
            plateau_gap=round(gap, 4),
            false_acceptance_rate=round(far, 4),
            false_rejection_rate=round(frr, 4),
            calibration_ece=round(ece, 4),
        )


def _sigmoid(z: float) -> float:
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


@dataclass
class VerifierUpdateVerdict:
    """Result of the one-use validation gate when updating the distilled verifier."""

    promoted: bool
    version: int
    old_selection_accuracy: float
    new_selection_accuracy: float
    old_false_acceptance: float
    new_false_acceptance: float
    reason: str


class RetrospectiveVerifier:
    """Lightweight logistic verifier distilled from post-execution evidence.

    Enforces a one-use held-out validation gate: once a validation split ID is
    consumed to decide promotion, it cannot be reused for later updates.
    """

    def __init__(self, feature_dim: int) -> None:
        if feature_dim <= 0:
            raise ValueError("feature_dim must be positive")
        self.feature_dim = feature_dim
        self.weights: List[float] = [0.0] * feature_dim
        self.bias: float = 0.0
        self.version: int = 1
        self._consumed_validation_splits: Set[str] = set()

    def predict_proba(self, features: List[float]) -> float:
        if len(features) != self.feature_dim:
            raise ValueError(f"Expected {self.feature_dim} features, got {len(features)}")
        return _sigmoid(self.bias + sum(w * x for w, x in zip(self.weights, features, strict=True)))

    def select_best(self, pool: List[VerifierTrace]) -> Optional[VerifierTrace]:
        if not pool:
            return None
        return max(pool, key=lambda tr: self.predict_proba(tr.features))

    def _evaluate_pool(
        self,
        weights: List[float],
        bias: float,
        val_traces: List[VerifierTrace],
    ) -> Tuple[float, float]:
        by_task: Dict[str, List[VerifierTrace]] = {}
        for tr in val_traces:
            by_task.setdefault(tr.task_id, []).append(tr)

        covered = 0
        correct_sel = 0
        false_acc = 0
        total_sel = 0
        for pool in by_task.values():
            has_pass = any(t.actually_passed for t in pool)
            if has_pass:
                covered += 1
            best = max(
                pool,
                key=lambda t: _sigmoid(bias + sum(w * x for w, x in zip(weights, t.features, strict=True))),
            )
            total_sel += 1
            if best.actually_passed:
                if has_pass:
                    correct_sel += 1
            else:
                false_acc += 1
        sel_acc = (correct_sel / covered) if covered else 0.0
        far = (false_acc / total_sel) if total_sel else 0.0
        return sel_acc, far

    def distill_and_gate(
        self,
        train_traces: List[VerifierTrace],
        val_traces: List[VerifierTrace],
        validation_split_id: str,
        learning_rate: float = 0.25,
        epochs: int = 80,
        l2_reg: float = 0.01,
    ) -> VerifierUpdateVerdict:
        """Trains candidate weights and promotes only if one-use validation improves."""
        if validation_split_id in self._consumed_validation_splits:
            raise ValueError(
                f"Validation split '{validation_split_id}' was already consumed (one-use gate)"
            )
        if not train_traces or not val_traces:
            raise ValueError("Both train_traces and val_traces must be non-empty")

        self._consumed_validation_splits.add(validation_split_id)

        cand_w = list(self.weights)
        cand_b = self.bias
        n = len(train_traces)

        for _ in range(epochs):
            grad_w = [0.0] * self.feature_dim
            grad_b = 0.0
            for tr in train_traces:
                if len(tr.features) != self.feature_dim:
                    raise ValueError(f"Expected {self.feature_dim} features, got {len(tr.features)}")
                pred = _sigmoid(cand_b + sum(w * x for w, x in zip(cand_w, tr.features, strict=True)))
                err = pred - (1.0 if tr.actually_passed else 0.0)
                grad_b += err
                for j in range(self.feature_dim):
                    grad_w[j] += err * tr.features[j]
            cand_b -= learning_rate * (grad_b / n)
            for j in range(self.feature_dim):
                cand_w[j] -= learning_rate * ((grad_w[j] / n) + l2_reg * cand_w[j])

        old_sel, old_far = self._evaluate_pool(self.weights, self.bias, val_traces)
        new_sel, new_far = self._evaluate_pool(cand_w, cand_b, val_traces)

        if new_sel > old_sel and new_far <= old_far:
            self.weights = cand_w
            self.bias = cand_b
            self.version += 1
            return VerifierUpdateVerdict(
                promoted=True,
                version=self.version,
                old_selection_accuracy=round(old_sel, 4),
                new_selection_accuracy=round(new_sel, 4),
                old_false_acceptance=round(old_far, 4),
                new_false_acceptance=round(new_far, 4),
                reason="Candidate verifier improved selection without raising false acceptance",
            )

        return VerifierUpdateVerdict(
            promoted=False,
            version=self.version,
            old_selection_accuracy=round(old_sel, 4),
            new_selection_accuracy=round(new_sel, 4),
            old_false_acceptance=round(old_far, 4),
            new_false_acceptance=round(new_far, 4),
            reason="Candidate verifier failed one-use validation improvement gate",
        )


# ============================================================================
# 3. PACE Compute-Matched Multi-Agent Accounting (arXiv:2611.17610)
# ============================================================================


@dataclass
class RunAccounting:
    """Measured outcome and resource budget for a single- or multi-agent run."""

    system_id: str
    num_agents: int
    total_samples: int
    total_tokens: int
    accuracy: float
    split_view_evidence: bool


@dataclass
class PACEComparison:
    """Compute-matched comparison preventing unjustified agent-count inflation."""

    multi_agent_id: str
    baseline_id: str
    budget_matched: bool
    delta_accuracy: float
    split_view_used: bool
    recommendation: str


class ComputeMatchedEvaluator:
    """Compares multi-agent configurations against compute-matched single-agent baselines."""

    @staticmethod
    def compare(
        multi: RunAccounting,
        single_baseline: RunAccounting,
        budget_tolerance: float = 0.15,
    ) -> PACEComparison:
        if single_baseline.total_samples <= 0 or single_baseline.total_tokens <= 0:
            raise ValueError("Baseline samples and tokens must be positive")
        sample_ratio = abs(multi.total_samples - single_baseline.total_samples) / single_baseline.total_samples
        token_ratio = abs(multi.total_tokens - single_baseline.total_tokens) / single_baseline.total_tokens
        matched = sample_ratio <= budget_tolerance and token_ratio <= budget_tolerance
        delta = round(multi.accuracy - single_baseline.accuracy, 4)

        if not matched:
            rec = "UNMATCHED_BUDGET: rerun single-agent baseline at matched samples and tokens"
        elif delta > 0.0 and multi.split_view_evidence:
            rec = "KEEP_MULTI_AGENT: positive frontier gap with complementary split-view evidence"
        elif delta > 0.0:
            rec = "VERIFY_DUPLICATION: positive gain without split-view evidence; check variance"
        else:
            rec = "PREFER_SINGLE_AGENT: multi-agent did not beat compute-matched baseline"

        return PACEComparison(
            multi_agent_id=multi.system_id,
            baseline_id=single_baseline.system_id,
            budget_matched=matched,
            delta_accuracy=delta,
            split_view_used=multi.split_view_evidence,
            recommendation=rec,
        )


# ============================================================================
# 4. ASGM Organizational Evolution (arXiv:2612.12732)
# ============================================================================


@dataclass
class RoleNode:
    """Role definition inside an evolvable multi-agent organization."""

    role_id: str
    responsibility: str
    capabilities: Set[str] = field(default_factory=set)
    parent_role_id: Optional[str] = None


@dataclass
class OrganizationSpec:
    """Complete multi-agent topology treated as the unit of evolution."""

    org_id: str
    generation: int
    roles: Dict[str, RoleNode] = field(default_factory=dict)
    edges: List[Tuple[str, str]] = field(default_factory=list)  # (from_role, to_role)
    coordination_policy: str = "verify_before_commit"
    fitness_score: float = 0.0


class ASGMOrganizationEvolver:
    """Evolves multi-agent organization graphs without automatic privilege inheritance."""

    def __init__(self, initial_org: OrganizationSpec) -> None:
        self.lineages: Dict[str, OrganizationSpec] = {initial_org.org_id: copy.deepcopy(initial_org)}
        self.active_org_id: str = initial_org.org_id
        self.audit_log: List[str] = []

    def spawn_role(
        self,
        parent_org_id: str,
        creator_role_id: str,
        new_role_id: str,
        responsibility: str,
        connect_from: Optional[str] = None,
    ) -> OrganizationSpec:
        """Creates a descendant org with a new role starting with zero capabilities."""
        parent = self.lineages.get(parent_org_id)
        if parent is None:
            raise KeyError(f"Organization '{parent_org_id}' not found")
        if creator_role_id not in parent.roles:
            raise KeyError(f"Creator role '{creator_role_id}' not in organization")
        if new_role_id in parent.roles:
            raise ValueError(f"Role '{new_role_id}' already exists")

        desc = copy.deepcopy(parent)
        desc.generation += 1
        desc.org_id = f"{parent.org_id}_g{desc.generation}_{new_role_id}"
        # Security invariant: zero automatic capability inheritance from creator.
        desc.roles[new_role_id] = RoleNode(
            role_id=new_role_id,
            responsibility=responsibility,
            capabilities=set(),
            parent_role_id=creator_role_id,
        )
        src = connect_from or creator_role_id
        if src in desc.roles:
            desc.edges.append((src, new_role_id))

        self.lineages[desc.org_id] = desc
        self.audit_log.append(f"spawn_role:{new_role_id}:from={creator_role_id}:caps=empty")
        return desc

    def grant_role_capability(
        self,
        org_id: str,
        role_id: str,
        capability: str,
        approved_by: str,
    ) -> None:
        """Explicit governance-only capability grant (separate from role creation)."""
        org = self.lineages.get(org_id)
        if org is None:
            raise KeyError(f"Organization '{org_id}' not found")
        role = org.roles.get(role_id)
        if role is None:
            raise KeyError(f"Role '{role_id}' not found")
        if approved_by == role_id:
            raise PermissionError("Role cannot grant capabilities to itself (Invariant I-05)")
        if not approved_by.strip():
            raise PermissionError("Explicit governance approver is required")
        role.capabilities.add(capability)
        self.audit_log.append(f"grant_cap:{role_id}:{capability}:by={approved_by}")

    def remove_role(self, parent_org_id: str, role_id: str) -> OrganizationSpec:
        parent = self.lineages.get(parent_org_id)
        if parent is None:
            raise KeyError(f"Organization '{parent_org_id}' not found")
        if role_id not in parent.roles:
            raise KeyError(f"Role '{role_id}' not found")
        desc = copy.deepcopy(parent)
        desc.generation += 1
        desc.org_id = f"{parent.org_id}_g{desc.generation}_rm_{role_id}"
        del desc.roles[role_id]
        desc.edges = [(u, v) for u, v in desc.edges if u != role_id and v != role_id]
        self.lineages[desc.org_id] = desc
        self.audit_log.append(f"remove_role:{role_id}")
        return desc

    def promote_org(self, org_id: str, fitness_score: float, min_improvement: float = 0.0) -> bool:
        candidate = self.lineages.get(org_id)
        if candidate is None:
            raise KeyError(f"Organization '{org_id}' not found")
        active = self.lineages[self.active_org_id]
        candidate.fitness_score = fitness_score
        if fitness_score > active.fitness_score + min_improvement:
            self.active_org_id = org_id
            self.audit_log.append(f"promote:{org_id}:fitness={fitness_score:.4f}")
            return True
        return False


# ============================================================================
# 5. RSInfer Transactional Infrastructure Evolution (arXiv:2612.05815)
# ============================================================================


def canonical_state_hash(state: Dict[str, Any]) -> str:
    """Deterministic SHA-256 identity of resident state."""
    payload = repr(sorted(state.items())).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass
class ModuleVersion:
    """Immutable versioned stateless execution logic module."""

    module_name: str
    version: int
    fn: Callable[[Dict[str, Any], Dict[str, Any]], Any]
    code_hash: str
    created_at_ns: int = field(default_factory=time.perf_counter_ns)


@dataclass
class EpochCommitResult:
    """Outcome of a transactional module update across warm and cold-start checks."""

    committed: bool
    epoch: int
    resident_state_identity: str
    warm_check_passed: bool
    cold_start_check_passed: bool
    rolled_back: bool
    reason: str


class TransactionalRuntimeEngine:
    """Separates resident state identity from versioned stateless logic modules.

    Performs atomic epoch updates with warm validation, fresh cold-start validation
    (catching hidden module/global leaks), and deterministic rollback.
    """

    def __init__(self, initial_resident_state: Optional[Dict[str, Any]] = None) -> None:
        self._resident_state: Dict[str, Any] = copy.deepcopy(initial_resident_state or {})
        self._resident_hash: str = canonical_state_hash(self._resident_state)
        self.epoch: int = 0
        self._active_modules: Dict[str, ModuleVersion] = {}
        self._epoch_snapshots: Dict[int, Dict[str, ModuleVersion]] = {0: {}}
        self.history: List[EpochCommitResult] = []

    @property
    def resident_state_identity(self) -> str:
        return self._resident_hash

    def snapshot_resident_state(self) -> Dict[str, Any]:
        return copy.deepcopy(self._resident_state)

    def execute(self, module_name: str, payload: Dict[str, Any]) -> Any:
        mod = self._active_modules.get(module_name)
        if mod is None:
            raise KeyError(f"Module '{module_name}' is not active at epoch {self.epoch}")
        state_copy = copy.deepcopy(self._resident_state)
        result = mod.fn(state_copy, copy.deepcopy(payload))
        # Resident state must remain untouched by stateless logic execution.
        if canonical_state_hash(self._resident_state) != self._resident_hash:
            raise RuntimeError("Resident state identity mutated unexpectedly")
        return result

    def apply_epoch_update(
        self,
        module_name: str,
        candidate_fn: Callable[[Dict[str, Any], Dict[str, Any]], Any],
        code_hash: str,
        verify_fn: Callable[[Callable[[Dict[str, Any], Dict[str, Any]], Any], Dict[str, Any]], bool],
        cold_start_state_factory: Optional[Callable[[], Dict[str, Any]]] = None,
    ) -> EpochCommitResult:
        """Transactional update: stage -> warm verify -> cold-start verify -> commit or rollback."""
        prev_modules = dict(self._active_modules)
        prev_epoch = self.epoch
        next_version = (self._active_modules[module_name].version + 1) if module_name in self._active_modules else 1
        candidate = ModuleVersion(
            module_name=module_name,
            version=next_version,
            fn=candidate_fn,
            code_hash=code_hash,
        )

        # Warm verification against current resident state copy.
        try:
            warm_ok = bool(verify_fn(candidate.fn, copy.deepcopy(self._resident_state)))
        except Exception as exc:
            res = EpochCommitResult(
                committed=False,
                epoch=prev_epoch,
                resident_state_identity=self._resident_hash,
                warm_check_passed=False,
                cold_start_check_passed=False,
                rolled_back=True,
                reason=f"Warm check raised {type(exc).__name__}: {exc}",
            )
            self.history.append(res)
            return res

        if not warm_ok:
            res = EpochCommitResult(
                committed=False,
                epoch=prev_epoch,
                resident_state_identity=self._resident_hash,
                warm_check_passed=False,
                cold_start_check_passed=False,
                rolled_back=True,
                reason="Warm validation rejected candidate module",
            )
            self.history.append(res)
            return res

        # Cold-start verification against a clean un-warmed state.
        fresh_state = cold_start_state_factory() if cold_start_state_factory is not None else {}
        try:
            cold_ok = bool(verify_fn(candidate.fn, copy.deepcopy(fresh_state)))
        except Exception as exc:
            res = EpochCommitResult(
                committed=False,
                epoch=prev_epoch,
                resident_state_identity=self._resident_hash,
                warm_check_passed=True,
                cold_start_check_passed=False,
                rolled_back=True,
                reason=f"Cold-start check raised {type(exc).__name__}: {exc}",
            )
            self.history.append(res)
            return res

        if not cold_ok:
            res = EpochCommitResult(
                committed=False,
                epoch=prev_epoch,
                resident_state_identity=self._resident_hash,
                warm_check_passed=True,
                cold_start_check_passed=False,
                rolled_back=True,
                reason="Cold-start validation failed (hidden warm-state dependency)",
            )
            self.history.append(res)
            return res

        # Atomic epoch swap; verify canonical resident identity did not drift.
        staged = dict(prev_modules)
        staged[module_name] = candidate
        if canonical_state_hash(self._resident_state) != self._resident_hash:
            res = EpochCommitResult(
                committed=False,
                epoch=prev_epoch,
                resident_state_identity=self._resident_hash,
                warm_check_passed=True,
                cold_start_check_passed=True,
                rolled_back=True,
                reason="Resident state identity drifted during staging",
            )
            self.history.append(res)
            return res

        self.epoch = prev_epoch + 1
        self._active_modules = staged
        self._epoch_snapshots[self.epoch] = dict(staged)
        res = EpochCommitResult(
            committed=True,
            epoch=self.epoch,
            resident_state_identity=self._resident_hash,
            warm_check_passed=True,
            cold_start_check_passed=True,
            rolled_back=False,
            reason=f"Committed {module_name} v{next_version} at epoch {self.epoch}",
        )
        self.history.append(res)
        return res

    def rollback_to_epoch(self, target_epoch: int) -> bool:
        snapshot = self._epoch_snapshots.get(target_epoch)
        if snapshot is None:
            return False
        self._active_modules = dict(snapshot)
        self.epoch = target_epoch
        return canonical_state_hash(self._resident_state) == self._resident_hash
