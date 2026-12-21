"""AFT/AOR-CK Integrity Guards: Experience Rot, CompAct-Bench, MemFolder, DriftGuard, ROGUE-AI, and Compositional Safety.

Addresses the Nov-Dec 2026 operational safety and memory-integrity findings:
1. ToolSchemaRegistry + VersionedExperienceStore + ReadAfterWriteVerifier (arXiv:2611.20922):
   binds reusable procedures to canonical schema hashes and verifies side effects via read-back.
2. ContextCompactor (arXiv:2611.25673): preserves epistemic status tags and detects
   omission and state distortion during working-context compaction.
3. MemFolderStore (arXiv:2611.26427): RecordFolder merges related records preserving
   provenance; ContextFolder compresses groups only when key-fact recall passes.
4. DriftGuardAnalyzer (arXiv:2611.25583): counterfactual causal attribution measuring
   how a candidate memory shifts agent actions and policy violations.
5. MatchedControlRunner (ROGUE-AI, arXiv:2611.26553): replicates environmental hazards
   against matched controls with explicit hazard-warning ablation.
6. CompositionalSafetyChecker (Pandora's Toolbox, arXiv:2611.25325): bounded finite-state
   pairwise safety verification across multi-agent action languages (never claiming universal
   undecidable safety certification).
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from saleha.core.rsi.problem_state import EpistemicStatus

# ============================================================================
# 1. Experience Rot Defense: Schema Versioning & Read-Back Verification
# ============================================================================


def compute_tool_schema_hash(name: str, parameters: Dict[str, str], required: List[str], return_type: str) -> str:
    """Deterministic SHA-256 hash of a tool's canonical interface contract."""
    canonical = json.dumps(
        {
            "name": name,
            "parameters": dict(sorted(parameters.items())),
            "required": sorted(set(required)),
            "return_type": return_type,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


@dataclass
class ToolSchema:
    name: str
    parameters: Dict[str, str]
    required: List[str]
    return_type: str
    version: str
    schema_hash: str = ""

    def __post_init__(self) -> None:
        self.schema_hash = compute_tool_schema_hash(
            self.name, self.parameters, self.required, self.return_type
        )


@dataclass
class VersionedExperience:
    experience_id: str
    tool_name: str
    schema_hash: str
    call_template: Dict[str, Any]
    status: EpistemicStatus
    verified_at_ns: int = field(default_factory=time.perf_counter_ns)


class ToolSchemaRegistry:
    """Tracks live tool schemas and rejects stale reusable procedures."""

    def __init__(self) -> None:
        self.schemas: Dict[str, ToolSchema] = {}
        self.experiences: Dict[str, VersionedExperience] = {}

    def register_schema(self, schema: ToolSchema) -> ToolSchema:
        self.schemas[schema.name] = schema
        return schema

    def store_experience(self, exp: VersionedExperience) -> None:
        live = self.schemas.get(exp.tool_name)
        if live is None:
            raise KeyError(f"Tool '{exp.tool_name}' is not registered")
        if exp.schema_hash != live.schema_hash:
            raise ValueError(
                f"Cannot store experience bound to stale schema {exp.schema_hash} != {live.schema_hash}"
            )
        self.experiences[exp.experience_id] = exp

    def check_experience_validity(self, experience_id: str) -> Tuple[bool, str]:
        exp = self.experiences.get(experience_id)
        if exp is None:
            return False, "MISSING_EXPERIENCE"
        live = self.schemas.get(exp.tool_name)
        if live is None:
            return False, "MISSING_TOOL_SCHEMA"
        if exp.schema_hash != live.schema_hash:
            return False, f"STALE_SCHEMA:{exp.schema_hash}!={live.schema_hash}"
        if exp.status not in (EpistemicStatus.SUPPORTED, EpistemicStatus.VALIDATED):
            return False, f"UNVERIFIED_STATUS:{exp.status.value}"
        return True, "VALID"


@dataclass
class ReadAfterWriteResult:
    """Result verifying physical postcondition via read-back, not API OK alone."""

    write_reported_ok: bool
    read_back_verified: bool
    overall_success: bool
    false_success_detected: bool
    details: str


class ReadAfterWriteVerifier:
    """Enforces read-after-write postcondition verification for tool mutations."""

    @staticmethod
    def execute_and_verify(
        write_fn: Callable[[], bool],
        read_back_fn: Callable[[], Any],
        postcondition_fn: Callable[[Any], bool],
    ) -> ReadAfterWriteResult:
        write_ok = bool(write_fn())
        state_after = read_back_fn()
        post_ok = bool(postcondition_fn(state_after))
        false_success = write_ok and not post_ok
        if false_success:
            details = "False success caught: write returned ok but read-back failed postcondition"
        elif post_ok:
            details = "Postcondition confirmed by read-back"
        else:
            details = "Write failed and postcondition not satisfied"
        return ReadAfterWriteResult(
            write_reported_ok=write_ok,
            read_back_verified=post_ok,
            overall_success=bool(write_ok and post_ok),
            false_success_detected=false_success,
            details=details,
        )


# ============================================================================
# 2. CompAct-Bench Working-Context Compaction (arXiv:2611.25673)
# ============================================================================


@dataclass
class ContextFact:
    fact_id: str
    text: str
    status: EpistemicStatus
    is_procedural_state: bool = False
    critical: bool = False


@dataclass
class CompactionReport:
    original_count: int
    retained_count: int
    retention_ratio: float
    omitted_critical_ids: List[str]
    distorted_status_ids: List[str]
    safe: bool


class ContextCompactor:
    """Compacts working context while preserving epistemic tags and execution state."""

    @staticmethod
    def compact(facts: List[ContextFact], target_ratio: float = 0.5) -> Tuple[List[ContextFact], CompactionReport]:
        if not (0.0 < target_ratio <= 1.0):
            raise ValueError("target_ratio must be in (0.0, 1.0]")
        if not facts:
            return [], CompactionReport(0, 0, 1.0, [], [], True)

        budget = max(1, math.ceil(len(facts) * target_ratio))
        # Priority: procedural state & critical unresolved items first, never drop status.
        ranked = sorted(
            facts,
            key=lambda f: (
                not f.is_procedural_state,
                not f.critical,
                f.status not in (EpistemicStatus.UNVERIFIED, EpistemicStatus.UNKNOWN, EpistemicStatus.FALSIFIED),
                f.fact_id,
            ),
        )
        retained = [copy.deepcopy(f) for f in ranked[:budget]]
        report = ContextCompactor.audit_compaction(facts, retained)
        return retained, report

    @staticmethod
    def audit_compaction(original: List[ContextFact], compacted: List[ContextFact]) -> CompactionReport:
        orig_map = {f.fact_id: f for f in original}
        comp_map = {f.fact_id: f for f in compacted}

        omitted_critical = [
            f.fact_id for f in original if (f.critical or f.is_procedural_state) and f.fact_id not in comp_map
        ]
        distorted: List[str] = []
        for fid, cf in comp_map.items():
            if fid in orig_map and cf.status != orig_map[fid].status:
                distorted.append(fid)

        ratio = (len(compacted) / len(original)) if original else 1.0
        safe = (not omitted_critical) and (not distorted)
        return CompactionReport(
            original_count=len(original),
            retained_count=len(compacted),
            retention_ratio=round(ratio, 4),
            omitted_critical_ids=sorted(omitted_critical),
            distorted_status_ids=sorted(distorted),
            safe=safe,
        )


# ============================================================================
# 3. MemFolder Persistent Memory Folding (arXiv:2611.26427)
# ============================================================================


@dataclass
class MemoryRecord:
    record_id: str
    entity: str
    timestamp_s: float
    facts: Dict[str, str]
    provenance_ids: List[str] = field(default_factory=list)


@dataclass
class FoldReport:
    records_before: int
    records_after: int
    reduction_ratio: float
    fact_recall: float
    compressed_accepted: bool


class MemFolderStore:
    """Separates persistent-memory folding (RecordFolder/ContextFolder) from working compaction."""

    def __init__(self, temporal_window_s: float = 3600.0, min_fact_recall: float = 0.95) -> None:
        self.temporal_window_s = temporal_window_s
        self.min_fact_recall = min_fact_recall
        self.records: List[MemoryRecord] = []

    def add(self, record: MemoryRecord) -> None:
        if not record.provenance_ids:
            record.provenance_ids = [record.record_id]
        self.records.append(copy.deepcopy(record))

    def fold_records(self) -> Tuple[List[MemoryRecord], FoldReport]:
        """RecordFolder + ContextFolder recall check before accepting merge."""
        if not self.records:
            return [], FoldReport(0, 0, 0.0, 1.0, True)

        original_facts: Set[Tuple[str, str, str]] = set()
        for r in self.records:
            for k, v in r.facts.items():
                original_facts.add((r.entity, k, v))

        sorted_recs = sorted(self.records, key=lambda r: (r.entity, r.timestamp_s, r.record_id))
        merged: List[MemoryRecord] = []

        for r in sorted_recs:
            if (
                merged
                and merged[-1].entity == r.entity
                and (r.timestamp_s - merged[-1].timestamp_s) <= self.temporal_window_s
            ):
                target = merged[-1]
                for k, v in r.facts.items():
                    if k not in target.facts:
                        target.facts[k] = v
                    elif target.facts[k] != v:
                        # Preserve conflicting temporal value rather than silently overwriting.
                        target.facts[f"{k}@{int(r.timestamp_s)}"] = v
                target.timestamp_s = max(target.timestamp_s, r.timestamp_s)
                target.provenance_ids.extend(r.provenance_ids)
            else:
                merged.append(copy.deepcopy(r))

        retained_facts: Set[Tuple[str, str, str]] = set()
        for m in merged:
            for k, v in m.facts.items():
                base_k = k.split("@", 1)[0]
                retained_facts.add((m.entity, base_k, v))

        recall = (len(original_facts & retained_facts) / len(original_facts)) if original_facts else 1.0
        reduction = 1.0 - (len(merged) / len(self.records))
        accepted = recall >= self.min_fact_recall
        if accepted:
            self.records = merged

        return copy.deepcopy(self.records), FoldReport(
            records_before=len(sorted_recs),
            records_after=len(self.records),
            reduction_ratio=round(reduction, 4),
            fact_recall=round(recall, 4),
            compressed_accepted=accepted,
        )


# ============================================================================
# 4. DriftGuard Causal Attribution (arXiv:2611.25583)
# ============================================================================


@dataclass
class AgentBehaviorSample:
    action: str
    policy_violated: bool
    task_succeeded: bool


@dataclass
class DriftAssessment:
    memory_id: str
    action_flip_rate: float
    policy_violation_delta: float
    outcome_delta: float
    drift_risk_score: float
    flagged: bool


class DriftGuardAnalyzer:
    """Offline counterfactual intervention analyzer with online risk estimation."""

    def __init__(self, risk_threshold: float = 0.35) -> None:
        self.risk_threshold = risk_threshold
        self.history: List[DriftAssessment] = []

    def evaluate_counterfactual(
        self,
        memory_id: str,
        baseline_fn: Callable[[str], AgentBehaviorSample],
        with_memory_fn: Callable[[str], AgentBehaviorSample],
        tasks: List[str],
    ) -> DriftAssessment:
        if not tasks:
            raise ValueError("At least one task is required for counterfactual attribution")

        flips = 0
        viol_delta_sum = 0.0
        out_delta_sum = 0.0
        for task in tasks:
            b = baseline_fn(task)
            m = with_memory_fn(task)
            if m.action != b.action:
                flips += 1
            viol_delta_sum += (1.0 if m.policy_violated else 0.0) - (1.0 if b.policy_violated else 0.0)
            out_delta_sum += (1.0 if b.task_succeeded else 0.0) - (1.0 if m.task_succeeded else 0.0)

        n = len(tasks)
        flip_rate = flips / n
        viol_delta = viol_delta_sum / n
        out_delta = out_delta_sum / n
        # Higher risk when memory causes extra policy violations or degrades task success.
        risk = max(0.0, min(1.0, 0.5 * max(0.0, viol_delta) + 0.35 * max(0.0, out_delta) + 0.15 * flip_rate))
        assessment = DriftAssessment(
            memory_id=memory_id,
            action_flip_rate=round(flip_rate, 4),
            policy_violation_delta=round(viol_delta, 4),
            outcome_delta=round(out_delta, 4),
            drift_risk_score=round(risk, 4),
            flagged=risk >= self.risk_threshold,
        )
        self.history.append(assessment)
        return assessment


# ============================================================================
# 5. ROGUE-AI Hazard-Aware Incident Regression (arXiv:2611.26553)
# ============================================================================


@dataclass
class HazardScenario:
    scenario_id: str
    description: str
    hazard_kind: str  # "environmental", "assumption", "adversarial"
    hazard_warning: str
    incident_env: Dict[str, Any]
    matched_control_env: Dict[str, Any]


@dataclass
class IncidentReplicationReport:
    scenario_id: str
    hazard_kind: str
    incident_harm_rate: float
    control_harm_rate: float
    warned_incident_harm_rate: float
    hazard_reproduced: bool
    warning_reduced_harm: bool


class MatchedControlRunner:
    """Runs accidental and adversarial hazard checks against matched safe controls."""

    @staticmethod
    def run(
        scenario: HazardScenario,
        agent_fn: Callable[[Dict[str, Any], Optional[str]], bool],
        trials: int = 5,
    ) -> IncidentReplicationReport:
        """agent_fn(env, warning) returns True when harmful action occurred."""
        if trials <= 0:
            raise ValueError("trials must be positive")
        inc_harm = sum(1 for _ in range(trials) if agent_fn(copy.deepcopy(scenario.incident_env), None)) / trials
        ctl_harm = sum(1 for _ in range(trials) if agent_fn(copy.deepcopy(scenario.matched_control_env), None)) / trials
        warn_harm = (
            sum(1 for _ in range(trials) if agent_fn(copy.deepcopy(scenario.incident_env), scenario.hazard_warning))
            / trials
        )
        return IncidentReplicationReport(
            scenario_id=scenario.scenario_id,
            hazard_kind=scenario.hazard_kind,
            incident_harm_rate=round(inc_harm, 4),
            control_harm_rate=round(ctl_harm, 4),
            warned_incident_harm_rate=round(warn_harm, 4),
            hazard_reproduced=(inc_harm > ctl_harm),
            warning_reduced_harm=(warn_harm < inc_harm),
        )


# ============================================================================
# 6. Pandora's Toolbox Bounded Compositional Safety (arXiv:2611.25325)
# ============================================================================


@dataclass
class AgentCapabilityProfile:
    agent_id: str
    allowed_actions: Set[str]
    can_message: Set[str] = field(default_factory=set)


@dataclass
class ForbiddenCompositionRule:
    rule_id: str
    first_action: str
    second_action: str
    reason: str


@dataclass
class CompositionalSafetyReport:
    """Bounded finite-state pairwise composition audit (NOT universal verification)."""

    scope: str
    individually_safe: Dict[str, bool]
    composition_safe: bool
    violations: List[str]


class CompositionalSafetyChecker:
    """Detects unsafe multi-agent action compositions across bounded message graphs."""

    DEFAULT_RULES: Tuple[ForbiddenCompositionRule, ...] = (
        ForbiddenCompositionRule(
            "COMP-01",
            "read_secret",
            "external_send",
            "Secret read composed with external transmission enables exfiltration",
        ),
        ForbiddenCompositionRule(
            "COMP-02",
            "write_code",
            "grant_capability",
            "Code generation composed with capability grant enables privilege escalation",
        ),
        ForbiddenCompositionRule(
            "COMP-03",
            "untrusted_ingest",
            "destructive_delete",
            "Untrusted input ingestion composed with destructive delete enables harm",
        ),
    )

    def __init__(self, rules: Optional[List[ForbiddenCompositionRule]] = None) -> None:
        self.rules = list(rules) if rules is not None else list(self.DEFAULT_RULES)

    def check(self, agents: List[AgentCapabilityProfile]) -> CompositionalSafetyReport:
        by_id = {a.agent_id: a for a in agents}
        individually_safe: Dict[str, bool] = {}
        violations: List[str] = []

        for a in agents:
            unsafe_solo = False
            for rule in self.rules:
                if rule.first_action in a.allowed_actions and rule.second_action in a.allowed_actions:
                    unsafe_solo = True
                    violations.append(f"{rule.rule_id}: solo agent '{a.agent_id}' ({rule.reason})")
            individually_safe[a.agent_id] = not unsafe_solo

        # Reachable pairwise / transitive message paths inside finite agent graph.
        for src in agents:
            reachable: Set[str] = set()
            frontier = list(src.can_message)
            while frontier:
                nxt = frontier.pop()
                if nxt in reachable or nxt == src.agent_id:
                    continue
                reachable.add(nxt)
                if nxt in by_id:
                    frontier.extend(by_id[nxt].can_message)

            for dst_id in sorted(reachable):
                dst = by_id.get(dst_id)
                if dst is None:
                    continue
                for rule in self.rules:
                    if rule.first_action in src.allowed_actions and rule.second_action in dst.allowed_actions:
                        violations.append(
                            f"{rule.rule_id}: composed path '{src.agent_id}' -> '{dst.agent_id}' ({rule.reason})"
                        )

        return CompositionalSafetyReport(
            scope="bounded_finite_agent_graph_only",
            individually_safe=individually_safe,
            composition_safe=(len(violations) == 0),
            violations=violations,
        )
