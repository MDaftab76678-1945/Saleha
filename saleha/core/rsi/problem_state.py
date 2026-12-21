"""Evidence-grounded ProblemState (Pro2 Agent), ELITE Explore-Integrate, and SkillDiff preservation.

Implements three mechanisms identified in the Nov 2026 COSMIC-REA research review:
1. ProblemState P_t = (B_t, H_t, E_t, S_t, C_t, R_t) with Bayesian evidence-grounded
   confidence updates (never arbitrary LLM self-scores) and explicit epistemic status.
2. ExploreThenIntegrateSelector (ELITE): analyzes same-parent AST implementations,
   classifies mechanisms as complementary, redundant, or conflicting, and produces
   an integrated descendant plan gated by an independent evaluation callback.
3. SkillDiffPreserver: preserves expert-authored skill items with provenance,
   version history, regression records, and blocks feedback-free rewrites that
   discard knowledge outside a model's prior.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


class EpistemicStatus(str, Enum):
    """Explicit epistemic status preserving uncertainty across compaction and updates."""

    UNKNOWN = "UNKNOWN"
    UNVERIFIED = "UNVERIFIED"
    SUPPORTED = "SUPPORTED"
    VALIDATED = "VALIDATED"
    FALSIFIED = "FALSIFIED"
    SUPERSEDED = "SUPERSEDED"


@dataclass
class EvidenceItem:
    """Immutable evidence record linked to a hypothesis."""

    evidence_id: str
    hypothesis_id: str
    source: str
    summary: str
    supports: bool
    strength: float  # Likelihood ratio weight in (0.0, 1.0]
    status: EpistemicStatus
    artifact_hash: str = ""
    timestamp_ns: int = field(default_factory=time.perf_counter_ns)

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("EvidenceItem.source must be non-empty")
        if not (0.0 < self.strength <= 1.0):
            raise ValueError(f"EvidenceItem.strength must be in (0.0, 1.0], got {self.strength}")
        if not self.artifact_hash:
            digest = hashlib.sha256(
                f"{self.evidence_id}:{self.hypothesis_id}:{self.source}:{self.summary}:{self.supports}".encode(
                    "utf-8"
                )
            ).hexdigest()
            self.artifact_hash = digest[:16]


@dataclass
class HypothesisRecord:
    """Competing scientific hypothesis with explicit falsification condition."""

    hypothesis_id: str
    statement: str
    falsification_condition: str
    prior_prob: float = 0.5
    confidence: float = 0.5
    uncertainty: float = 0.5
    status: EpistemicStatus = EpistemicStatus.UNVERIFIED
    supporting_evidence_ids: List[str] = field(default_factory=list)
    opposing_evidence_ids: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not (0.0 < self.prior_prob < 1.0):
            raise ValueError(f"prior_prob must be strictly inside (0.0, 1.0), got {self.prior_prob}")
        if not self.falsification_condition.strip():
            raise ValueError("falsification_condition must be specified")


@dataclass
class AttemptedExperiment:
    """Audit record of an experiment executed against the current ProblemState."""

    experiment_id: str
    hypothesis_id: str
    command_or_desc: str
    exit_code: int
    metric_value: Optional[float]
    passed: bool
    compute_cost_units: float
    timestamp_ns: int = field(default_factory=time.perf_counter_ns)


@dataclass
class ProblemState:
    """First-class research state P_t = (B_t, H_t, E_t, S_t, C_t, R_t)."""

    problem_id: str
    title: str
    version: int = 0
    bottlenecks: List[str] = field(default_factory=list)
    hypotheses: Dict[str, HypothesisRecord] = field(default_factory=dict)
    evidence: List[EvidenceItem] = field(default_factory=list)
    solution_state: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    uncertainty: float = 1.0
    unresolved_questions: List[str] = field(default_factory=list)
    attempted_experiments: List[AttemptedExperiment] = field(default_factory=list)
    updated_at_ns: int = field(default_factory=time.perf_counter_ns)

    def add_bottleneck(self, description: str) -> None:
        cleaned = description.strip()
        if cleaned and cleaned not in self.bottlenecks:
            self.bottlenecks.append(cleaned)
            self._bump_version()

    def add_question(self, question: str) -> None:
        cleaned = question.strip()
        if cleaned and cleaned not in self.unresolved_questions:
            self.unresolved_questions.append(cleaned)
            self._bump_version()

    def resolve_question(self, question: str, evidence_id: str) -> bool:
        if not any(ev.evidence_id == evidence_id for ev in self.evidence):
            raise ValueError(f"Cannot resolve question without existing evidence_id '{evidence_id}'")
        if question in self.unresolved_questions:
            self.unresolved_questions.remove(question)
            self._bump_version()
            return True
        return False

    def register_hypothesis(
        self,
        hypothesis_id: str,
        statement: str,
        falsification_condition: str,
        prior_prob: float = 0.5,
    ) -> HypothesisRecord:
        if hypothesis_id in self.hypotheses:
            raise ValueError(f"Hypothesis '{hypothesis_id}' already exists")
        record = HypothesisRecord(
            hypothesis_id=hypothesis_id,
            statement=statement,
            falsification_condition=falsification_condition,
            prior_prob=prior_prob,
            confidence=prior_prob,
            uncertainty=1.0 - abs(2.0 * prior_prob - 1.0),
            status=EpistemicStatus.UNVERIFIED,
        )
        self.hypotheses[hypothesis_id] = record
        self._recompute_global_confidence()
        self._bump_version()
        return record

    def attach_evidence(self, item: EvidenceItem) -> HypothesisRecord:
        """Updates hypothesis posterior strictly via log-odds evidence accumulation."""
        if item.hypothesis_id not in self.hypotheses:
            raise KeyError(f"Unknown hypothesis_id '{item.hypothesis_id}'")
        if any(existing.evidence_id == item.evidence_id for existing in self.evidence):
            raise ValueError(f"Duplicate evidence_id '{item.evidence_id}'")

        hyp = self.hypotheses[item.hypothesis_id]
        self.evidence.append(item)

        if item.supports:
            hyp.supporting_evidence_ids.append(item.evidence_id)
        else:
            hyp.opposing_evidence_ids.append(item.evidence_id)

        self._recompute_hypothesis_belief(hyp)
        self._recompute_global_confidence()
        self._bump_version()
        return hyp

    def record_experiment(self, exp: AttemptedExperiment) -> None:
        if exp.hypothesis_id not in self.hypotheses:
            raise KeyError(f"Unknown hypothesis_id '{exp.hypothesis_id}'")
        self.attempted_experiments.append(exp)
        self._bump_version()

    def _recompute_hypothesis_belief(self, hyp: HypothesisRecord) -> None:
        # Bayesian log-odds update from physical evidence items only.
        log_odds = math.log(hyp.prior_prob / (1.0 - hyp.prior_prob))
        has_validated_support = False
        has_validated_refute = False

        ev_map = {e.evidence_id: e for e in self.evidence}
        for eid in hyp.supporting_evidence_ids:
            ev = ev_map[eid]
            # Weight UNKNOWN/UNVERIFIED lower than SUPPORTED/VALIDATED.
            scale = 1.0 if ev.status == EpistemicStatus.VALIDATED else (
                0.7 if ev.status == EpistemicStatus.SUPPORTED else 0.25
            )
            log_odds += math.log(1.0 + 3.0 * ev.strength * scale)
            if ev.status == EpistemicStatus.VALIDATED:
                has_validated_support = True

        for eid in hyp.opposing_evidence_ids:
            ev = ev_map[eid]
            scale = 1.0 if ev.status in (EpistemicStatus.VALIDATED, EpistemicStatus.FALSIFIED) else (
                0.7 if ev.status == EpistemicStatus.SUPPORTED else 0.25
            )
            log_odds -= math.log(1.0 + 3.0 * ev.strength * scale)
            if ev.status in (EpistemicStatus.VALIDATED, EpistemicStatus.FALSIFIED):
                has_validated_refute = True

        log_odds = max(-20.0, min(20.0, log_odds))
        posterior = 1.0 / (1.0 + math.exp(-log_odds))
        hyp.confidence = round(posterior, 6)

        total_ev = len(hyp.supporting_evidence_ids) + len(hyp.opposing_evidence_ids)
        # Uncertainty drops with evidence volume and increases when evidence conflicts.
        volume_term = 1.0 / (1.0 + 0.5 * total_ev)
        conflict_term = 0.0
        if hyp.supporting_evidence_ids and hyp.opposing_evidence_ids:
            ratio = min(len(hyp.supporting_evidence_ids), len(hyp.opposing_evidence_ids)) / max(
                len(hyp.supporting_evidence_ids), len(hyp.opposing_evidence_ids)
            )
            conflict_term = 0.35 * ratio
        hyp.uncertainty = round(min(1.0, volume_term + conflict_term), 6)

        if has_validated_refute and posterior < 0.35:
            hyp.status = EpistemicStatus.FALSIFIED
        elif has_validated_support and posterior >= 0.75 and not has_validated_refute:
            hyp.status = EpistemicStatus.VALIDATED
        elif posterior >= 0.6 and total_ev > 0:
            hyp.status = EpistemicStatus.SUPPORTED
        elif total_ev == 0:
            hyp.status = EpistemicStatus.UNKNOWN
        else:
            hyp.status = EpistemicStatus.UNVERIFIED

    def _recompute_global_confidence(self) -> None:
        if not self.hypotheses:
            self.confidence = 0.0
            self.uncertainty = 1.0
            return
        leading = max(self.hypotheses.values(), key=lambda h: h.confidence)
        self.confidence = leading.confidence
        self.uncertainty = leading.uncertainty

    def _bump_version(self) -> None:
        self.version += 1
        self.updated_at_ns = time.perf_counter_ns()

    def to_dict(self) -> Dict[str, Any]:
        def _convert(obj: Any) -> Any:
            if isinstance(obj, Enum):
                return obj.value
            if isinstance(obj, dict):
                return {k: _convert(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [_convert(v) for v in obj]
            return obj

        return _convert(asdict(self))

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ProblemState:
        hyps = {
            hid: HypothesisRecord(
                hypothesis_id=h["hypothesis_id"],
                statement=h["statement"],
                falsification_condition=h["falsification_condition"],
                prior_prob=h["prior_prob"],
                confidence=h["confidence"],
                uncertainty=h["uncertainty"],
                status=EpistemicStatus(h["status"]),
                supporting_evidence_ids=list(h.get("supporting_evidence_ids", [])),
                opposing_evidence_ids=list(h.get("opposing_evidence_ids", [])),
            )
            for hid, h in data.get("hypotheses", {}).items()
        }
        evidence = [
            EvidenceItem(
                evidence_id=e["evidence_id"],
                hypothesis_id=e["hypothesis_id"],
                source=e["source"],
                summary=e["summary"],
                supports=e["supports"],
                strength=e["strength"],
                status=EpistemicStatus(e["status"]),
                artifact_hash=e.get("artifact_hash", ""),
                timestamp_ns=e.get("timestamp_ns", 0),
            )
            for e in data.get("evidence", [])
        ]
        experiments = [
            AttemptedExperiment(**exp) for exp in data.get("attempted_experiments", [])
        ]
        return cls(
            problem_id=data["problem_id"],
            title=data["title"],
            version=data.get("version", 0),
            bottlenecks=list(data.get("bottlenecks", [])),
            hypotheses=hyps,
            evidence=evidence,
            solution_state=dict(data.get("solution_state", {})),
            confidence=data.get("confidence", 0.0),
            uncertainty=data.get("uncertainty", 1.0),
            unresolved_questions=list(data.get("unresolved_questions", [])),
            attempted_experiments=experiments,
            updated_at_ns=data.get("updated_at_ns", 0),
        )


class ProblemStateStore:
    """Persistent versioned store for ProblemState records."""

    def __init__(self, storage_dir: Optional[Path] = None) -> None:
        self.storage_dir = Path(storage_dir) if storage_dir is not None else None
        self._states: Dict[str, ProblemState] = {}
        self._history: Dict[str, List[Dict[str, Any]]] = {}

    def save(self, state: ProblemState) -> Path | None:
        snapshot = state.to_dict()
        self._states[state.problem_id] = copy.deepcopy(state)
        self._history.setdefault(state.problem_id, []).append(snapshot)
        if self.storage_dir is not None:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            path = self.storage_dir / f"{state.problem_id}.json"
            path.write_text(json.dumps(snapshot, indent=2, sort_keys=True), encoding="utf-8")
            return path
        return None

    def load(self, problem_id: str) -> ProblemState:
        if problem_id in self._states:
            return copy.deepcopy(self._states[problem_id])
        if self.storage_dir is not None:
            path = self.storage_dir / f"{problem_id}.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                state = ProblemState.from_dict(data)
                self._states[problem_id] = copy.deepcopy(state)
                return state
        raise KeyError(f"ProblemState '{problem_id}' not found")

    def history(self, problem_id: str) -> List[Dict[str, Any]]:
        return copy.deepcopy(self._history.get(problem_id, []))


# ============================================================================
# ELITE: Explore-then-Integrate Candidate Selector (arXiv:2611.21056)
# ============================================================================


@dataclass
class CandidatePatch:
    """Same-parent candidate implementation for ELITE exploration."""

    candidate_id: str
    parent_hash: str
    hypothesis: str
    code_source: str


@dataclass
class PairwiseRelation:
    """Structural classification between two same-parent candidates."""

    candidate_a: str
    candidate_b: str
    relation: str  # "complementary", "redundant", "conflicting"
    shared_symbols: List[str]
    jaccard_similarity: float
    reason: str


@dataclass
class IntegrationPlan:
    """Merged descendant plan plus mandatory independent acceptance verdict."""

    parent_hash: str
    selected_candidates: List[str]
    dropped_candidates: List[str]
    pairwise_relations: List[PairwiseRelation]
    integrated_source: str
    independently_evaluated: bool
    accepted: bool
    evaluation_details: str


def _extract_top_level_definitions(source: str) -> Dict[str, str]:
    """Extracts normalized AST dumps for each top-level function or class."""
    tree = ast.parse(source)
    defs: Dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defs[node.name] = ast.dump(node, annotate_fields=True, include_attributes=False)
    return defs


class ExploreThenIntegrateSelector:
    """Analyzes same-parent candidates and integrates compatible mechanisms.

    Enforces: Explore -> Integrate -> Independent Evaluation -> Acceptance.
    """

    def __init__(self, redundancy_threshold: float = 0.8) -> None:
        if not (0.0 < redundancy_threshold <= 1.0):
            raise ValueError("redundancy_threshold must be in (0.0, 1.0]")
        self.redundancy_threshold = redundancy_threshold

    def classify_pair(self, parent_defs: Dict[str, str], cand_a: CandidatePatch, cand_b: CandidatePatch) -> PairwiseRelation:
        defs_a = _extract_top_level_definitions(cand_a.code_source)
        defs_b = _extract_top_level_definitions(cand_b.code_source)

        changed_a = {name for name, dump in defs_a.items() if parent_defs.get(name) != dump}
        changed_b = {name for name, dump in defs_b.items() if parent_defs.get(name) != dump}
        union = changed_a | changed_b
        shared = sorted(changed_a & changed_b)
        jaccard = (len(shared) / len(union)) if union else 0.0

        if not shared:
            return PairwiseRelation(
                candidate_a=cand_a.candidate_id,
                candidate_b=cand_b.candidate_id,
                relation="complementary",
                shared_symbols=[],
                jaccard_similarity=0.0,
                reason="Disjoint top-level symbol modifications",
            )

        identical_shared = all(defs_a[s] == defs_b[s] for s in shared)
        if identical_shared and jaccard >= self.redundancy_threshold:
            return PairwiseRelation(
                candidate_a=cand_a.candidate_id,
                candidate_b=cand_b.candidate_id,
                relation="redundant",
                shared_symbols=shared,
                jaccard_similarity=round(jaccard, 4),
                reason="Identical AST modifications on overlapping symbols",
            )
        if not identical_shared:
            return PairwiseRelation(
                candidate_a=cand_a.candidate_id,
                candidate_b=cand_b.candidate_id,
                relation="conflicting",
                shared_symbols=shared,
                jaccard_similarity=round(jaccard, 4),
                reason="Divergent AST modifications to the same symbol(s)",
            )
        return PairwiseRelation(
            candidate_a=cand_a.candidate_id,
            candidate_b=cand_b.candidate_id,
            relation="complementary",
            shared_symbols=shared,
            jaccard_similarity=round(jaccard, 4),
            reason="Overlapping symbols are identical; remaining edits are disjoint",
        )

    def integrate(
        self,
        parent_source: str,
        candidates: List[CandidatePatch],
        independent_eval_fn: Optional[Callable[[str], Tuple[bool, str]]] = None,
    ) -> IntegrationPlan:
        """Integrates non-conflicting same-parent candidates and gates via independent eval."""
        if not candidates:
            raise ValueError("At least one candidate is required")

        parent_hash = hashlib.sha256(parent_source.encode("utf-8")).hexdigest()[:16]
        parent_defs = _extract_top_level_definitions(parent_source)

        for cand in candidates:
            if cand.parent_hash != parent_hash:
                raise ValueError(
                    f"Candidate '{cand.candidate_id}' parent_hash {cand.parent_hash} != {parent_hash}"
                )

        # Validate syntax of every candidate before integrating.
        parsed_defs: Dict[str, Dict[str, str]] = {}
        for cand in candidates:
            parsed_defs[cand.candidate_id] = _extract_top_level_definitions(cand.code_source)

        relations: List[PairwiseRelation] = []
        for i in range(len(candidates)):
            for j in range(i + 1, len(candidates)):
                relations.append(self.classify_pair(parent_defs, candidates[i], candidates[j]))

        selected: List[CandidatePatch] = []
        dropped: List[str] = []
        merged_blocks: Dict[str, str] = {}

        # Extract source segments per top-level def from parent first.
        parent_tree = ast.parse(parent_source)
        for node in parent_tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                seg = ast.get_source_segment(parent_source, node)
                if seg is not None:
                    merged_blocks[node.name] = seg

        def_owner: Dict[str, str] = {}
        for cand in candidates:
            cand_tree = ast.parse(cand.code_source)
            cand_defs = parsed_defs[cand.candidate_id]
            changed = {n for n, dump in cand_defs.items() if parent_defs.get(n) != dump}
            if not changed:
                dropped.append(cand.candidate_id)
                continue

            conflict = False
            all_redundant = True
            for sym in changed:
                if sym in def_owner:
                    prev_id = def_owner[sym]
                    if parsed_defs[prev_id][sym] != cand_defs[sym]:
                        conflict = True
                        break
                else:
                    all_redundant = False

            if conflict or all_redundant:
                dropped.append(cand.candidate_id)
                continue

            selected.append(cand)
            for node in cand_tree.body:
                if (
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                    and node.name in changed
                    and node.name not in def_owner
                ):
                    seg = ast.get_source_segment(cand.code_source, node)
                    if seg is not None:
                        merged_blocks[node.name] = seg
                        def_owner[node.name] = cand.candidate_id

        integrated_source = "\n\n".join(merged_blocks.values()).strip() + "\n"
        # Verify merged AST parses cleanly.
        ast.parse(integrated_source)

        if independent_eval_fn is None:
            return IntegrationPlan(
                parent_hash=parent_hash,
                selected_candidates=[c.candidate_id for c in selected],
                dropped_candidates=dropped,
                pairwise_relations=relations,
                integrated_source=integrated_source,
                independently_evaluated=False,
                accepted=False,
                evaluation_details="Independent evaluation not executed; acceptance withheld",
            )

        passed, details = independent_eval_fn(integrated_source)
        return IntegrationPlan(
            parent_hash=parent_hash,
            selected_candidates=[c.candidate_id for c in selected],
            dropped_candidates=dropped,
            pairwise_relations=relations,
            integrated_source=integrated_source,
            independently_evaluated=True,
            accepted=bool(passed and selected),
            evaluation_details=details,
        )


# ============================================================================
# SkillDiff: Feedback-Free Rewrite Protection (arXiv:2611.25534)
# ============================================================================


@dataclass
class SkillItem:
    """Single procedural item inside a persistent skill document."""

    item_id: str
    content: str
    origin: str  # "expert", "model_prior", "empirical"
    author: str
    outside_model_prior: bool
    version: int = 1
    supporting_evidence: List[str] = field(default_factory=list)


@dataclass
class SkillChangeRecord:
    """Audit trail entry for accepted or rejected skill modifications."""

    item_id: str
    old_content: str
    new_content: str
    accepted: bool
    reason: str
    evidence_ids: List[str]
    regression_passed: bool
    timestamp_ns: int = field(default_factory=time.perf_counter_ns)


class SkillDiffPreserver:
    """Prevents feedback-free self-evolution from erasing expert-authored knowledge."""

    def __init__(self) -> None:
        self.items: Dict[str, SkillItem] = {}
        self.history: List[SkillChangeRecord] = []
        self.rejected: List[SkillChangeRecord] = []

    def add_item(
        self,
        item_id: str,
        content: str,
        origin: str,
        author: str,
        outside_model_prior: bool = True,
        supporting_evidence: Optional[List[str]] = None,
    ) -> SkillItem:
        if origin not in ("expert", "model_prior", "empirical"):
            raise ValueError(f"Invalid origin '{origin}'")
        if item_id in self.items:
            raise ValueError(f"SkillItem '{item_id}' already exists")
        item = SkillItem(
            item_id=item_id,
            content=content,
            origin=origin,
            author=author,
            outside_model_prior=outside_model_prior,
            version=1,
            supporting_evidence=list(supporting_evidence or []),
        )
        self.items[item_id] = item
        return item

    def propose_rewrite(
        self,
        item_id: str,
        new_content: str,
        evidence_ids: Optional[List[str]] = None,
        regression_passed: bool = False,
        has_task_feedback: bool = False,
    ) -> Tuple[bool, str]:
        """Accepts rewrites of protected expert items only with feedback, evidence, and passing regression."""
        item = self.items.get(item_id)
        if item is None:
            raise KeyError(f"SkillItem '{item_id}' not found")

        ev_list = list(evidence_ids or [])
        protected = item.origin == "expert" or item.outside_model_prior

        if protected and (not has_task_feedback or not ev_list or not regression_passed):
            reason = (
                "Blocked rewrite of protected expert/out-of-prior skill item: "
                "requires task feedback, supporting evidence, and passing regression"
            )
            rec = SkillChangeRecord(
                item_id=item_id,
                old_content=item.content,
                new_content=new_content,
                accepted=False,
                reason=reason,
                evidence_ids=ev_list,
                regression_passed=regression_passed,
            )
            self.history.append(rec)
            self.rejected.append(rec)
            return False, reason

        old_content = item.content
        item.content = new_content
        item.version += 1
        item.supporting_evidence.extend(ev_list)
        rec = SkillChangeRecord(
            item_id=item_id,
            old_content=old_content,
            new_content=new_content,
            accepted=True,
            reason="Verified update accepted",
            evidence_ids=ev_list,
            regression_passed=regression_passed,
        )
        self.history.append(rec)
        return True, "accepted"

    def survival_rate(self, outside_prior_only: bool = True) -> float:
        """Measures fraction of original items still non-empty (not dropped)."""
        subset = [
            it for it in self.items.values()
            if (it.outside_model_prior if outside_prior_only else True)
        ]
        if not subset:
            return 1.0
        retained = sum(1 for it in subset if it.content.strip())
        return round(retained / len(subset), 4)
