"""Master Architecture Register for Saleha.

The register reconciles the unified architecture vision with the physical
repository without deleting or renaming away legacy components:

- Unified lineage: UCIS -> COSMIC-REA -> AIEP/AIEP-X -> AFT -> AOR -> RSI + ENRI.
- Eight architecture layers.
- Nine AIEP-X research ideas with falsifiable hypotheses and validation
  protocols.
- Nine harness-engineering sub-harnesses.
- Binding architectural decisions and executable invariant probes.
- Legacy workstreams and components retained with aliases and supersession
  links.

Evidence levels are deliberately strict:
- ``implemented``: physical code exists on disk.
- ``demonstrated``: a deterministic local benchmark in the repository measures
  the claimed effect against a baseline.
- ``research``: partial mechanisms exist; scientific validation is pending.
- ``speculative``: hypothesis only, no validated implementation.
- ``unresolved``: historical claim or missing artifact not yet reconciled.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


class ArchitectureEvidence(str, Enum):
    """Honest evidence level for an architecture claim."""

    IMPLEMENTED = "implemented"
    DEMONSTRATED = "demonstrated"
    RESEARCH = "research"
    SPECULATIVE = "speculative"
    UNRESOLVED = "unresolved"


class DecisionStatus(str, Enum):
    """Binding force and lifecycle of an architectural decision."""

    BINDING = "binding"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    HISTORICAL = "historical"
    UNRESOLVED = "unresolved"


class GapStatus(str, Enum):
    """Tracking state for an open architecture or evidence gap."""

    OPEN = "open"
    RESEARCH = "research"
    UNRESOLVED = "unresolved"
    CLOSED = "closed"


_STRICT_EVIDENCE = (ArchitectureEvidence.IMPLEMENTED, ArchitectureEvidence.DEMONSTRATED)


@dataclass(frozen=True)
class ArchitectureLayer:
    layer_id: str
    name: str
    purpose: str
    boundary: str


@dataclass(frozen=True)
class AIEPXIdea:
    idea_id: str
    title: str
    thesis: str
    falsifiable_hypothesis: str
    validation_protocol: str
    subsystem_paths: Tuple[str, ...]
    evidence: ArchitectureEvidence
    status_note: str = ""


@dataclass(frozen=True)
class SubHarness:
    harness_id: str
    name: str
    responsibilities: Tuple[str, ...]
    subsystem_paths: Tuple[str, ...]
    evidence: ArchitectureEvidence
    notes: str = ""


@dataclass(frozen=True)
class ArchitecturalDecision:
    decision_id: str
    title: str
    statement: str
    status: DecisionStatus
    context: str
    evidence_paths: Tuple[str, ...] = ()
    supersedes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class ArchitectureComponent:
    component_id: str
    name: str
    legacy_names: Tuple[str, ...]
    paths: Tuple[str, ...]
    layer_id: str
    evidence: ArchitectureEvidence
    notes: str = ""
    superseded_by: Optional[str] = None


@dataclass(frozen=True)
class ArchitectureGap:
    gap_id: str
    description: str
    layer_id: str
    status: GapStatus
    needed_evidence: str
    resolution: str = ""


@dataclass(frozen=True)
class InvariantCheck:
    invariant_id: str
    title: str
    passed: bool
    detail: str


@dataclass
class RegisterVerification:
    ok: bool
    missing_paths: List[Dict[str, str]] = field(default_factory=list)
    missing_required_paths: List[str] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)
    invariant_checks: List[InvariantCheck] = field(default_factory=list)
    layer_component_counts: Dict[str, int] = field(default_factory=dict)
    idea_evidence_counts: Dict[str, int] = field(default_factory=dict)
    retained_legacy_names: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "missing_paths": list(self.missing_paths),
            "missing_required_paths": list(self.missing_required_paths),
            "issues": list(self.issues),
            "invariant_checks": [
                {
                    "invariant_id": check.invariant_id,
                    "title": check.title,
                    "passed": check.passed,
                    "detail": check.detail,
                }
                for check in self.invariant_checks
            ],
            "layer_component_counts": dict(self.layer_component_counts),
            "idea_evidence_counts": dict(self.idea_evidence_counts),
            "retained_legacy_names": self.retained_legacy_names,
        }


class MasterArchitectureRegister:
    """File-verified architecture register with invariant probes."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root)
        self.layers: Dict[str, ArchitectureLayer] = {}
        self.ideas: Dict[str, AIEPXIdea] = {}
        self.harnesses: Dict[str, SubHarness] = {}
        self.decisions: Dict[str, ArchitecturalDecision] = {}
        self.components: Dict[str, ArchitectureComponent] = {}
        self.gaps: Dict[str, ArchitectureGap] = {}
        self._duplicate_ids: List[str] = []

    # ------------------------------------------------------------------
    # Registration with physical-file verification
    # ------------------------------------------------------------------

    def _register_keyed(self, bucket: Dict[str, Any], item_id: str, item: Any, kind: str) -> None:
        if item_id in bucket:
            self._duplicate_ids.append(f"{kind}:{item_id}")
            raise ValueError(f"Duplicate {kind} id '{item_id}'")
        bucket[item_id] = item

    def _require_existing_paths(self, owner_id: str, paths: Sequence[str]) -> None:
        if not paths:
            raise ValueError(f"'{owner_id}' must cite at least one repository path")
        missing = [p for p in paths if not (self.repo_root / p).exists()]
        if missing:
            raise FileNotFoundError(f"'{owner_id}' cites missing paths: {missing}")

    def register_layer(self, layer: ArchitectureLayer) -> None:
        self._register_keyed(self.layers, layer.layer_id, layer, "layer")

    def register_idea(self, idea: AIEPXIdea) -> None:
        if not idea.falsifiable_hypothesis.strip():
            raise ValueError(f"Idea '{idea.idea_id}' must state a falsifiable hypothesis")
        if idea.evidence in _STRICT_EVIDENCE:
            self._require_existing_paths(idea.idea_id, idea.subsystem_paths)
        self._register_keyed(self.ideas, idea.idea_id, idea, "idea")

    def register_harness(self, harness: SubHarness) -> None:
        if harness.evidence in _STRICT_EVIDENCE:
            self._require_existing_paths(harness.harness_id, harness.subsystem_paths)
        self._register_keyed(self.harnesses, harness.harness_id, harness, "harness")

    def register_decision(self, decision: ArchitecturalDecision) -> None:
        if decision.status in (DecisionStatus.BINDING, DecisionStatus.ACTIVE):
            self._require_existing_paths(decision.decision_id, decision.evidence_paths)
        self._register_keyed(self.decisions, decision.decision_id, decision, "decision")

    def register_component(self, component: ArchitectureComponent) -> None:
        if component.layer_id not in self.layers:
            raise ValueError(
                f"Component '{component.component_id}' references unknown layer '{component.layer_id}'"
            )
        if component.evidence in _STRICT_EVIDENCE:
            self._require_existing_paths(component.component_id, component.paths)
        self._register_keyed(self.components, component.component_id, component, "component")

    def register_gap(self, gap: ArchitectureGap) -> None:
        if gap.layer_id not in self.layers and gap.layer_id != "cross-layer":
            raise ValueError(f"Gap '{gap.gap_id}' references unknown layer '{gap.layer_id}'")
        self._register_keyed(self.gaps, gap.gap_id, gap, "gap")

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def components_for_layer(self, layer_id: str) -> List[ArchitectureComponent]:
        return [c for c in self.components.values() if c.layer_id == layer_id]

    def open_gaps(self) -> List[ArchitectureGap]:
        return [g for g in self.gaps.values() if g.status != GapStatus.CLOSED]

    def unresolved_items(self) -> List[Dict[str, str]]:
        items: List[Dict[str, str]] = []
        for idea in self.ideas.values():
            if idea.evidence == ArchitectureEvidence.UNRESOLVED:
                items.append({"kind": "idea", "id": idea.idea_id, "title": idea.title})
        for harness in self.harnesses.values():
            if harness.evidence == ArchitectureEvidence.UNRESOLVED:
                items.append({"kind": "harness", "id": harness.harness_id, "title": harness.name})
        for component in self.components.values():
            if component.evidence == ArchitectureEvidence.UNRESOLVED:
                items.append({"kind": "component", "id": component.component_id, "title": component.name})
        for decision in self.decisions.values():
            if decision.status == DecisionStatus.UNRESOLVED:
                items.append({"kind": "decision", "id": decision.decision_id, "title": decision.title})
        return items

    def retained_legacy_names(self) -> List[Tuple[str, str]]:
        pairs: List[Tuple[str, str]] = []
        for component in self.components.values():
            for legacy in component.legacy_names:
                pairs.append((component.component_id, legacy))
        return pairs

    # ------------------------------------------------------------------
    # Invariant probes (physical, executable checks)
    # ------------------------------------------------------------------

    def _check_solver_improver_separation(self) -> InvariantCheck:
        try:
            from saleha.core.rsi.six_loop_architecture import EditOutcome, SolverImproverEvaluator

            outcomes = [EditOutcome("editor", "task", True, False, 0.1, 100)]
            with_solver_pass = SolverImproverEvaluator.evaluate_editor(
                "editor", [(True, 100)], outcomes
            )
            with_solver_fail = SolverImproverEvaluator.evaluate_editor(
                "editor", [(False, 100)], outcomes
            )
            passed = (
                with_solver_pass.f_solver_accuracy > with_solver_fail.f_solver_accuracy
                and with_solver_pass.f_improver_accept_rate
                == with_solver_fail.f_improver_accept_rate
                and with_solver_pass.improver_outperformed_baseline is None
            )
            detail = (
                "solver accuracy changed "
                f"{with_solver_fail.f_solver_accuracy}->{with_solver_pass.f_solver_accuracy} "
                "while improver accept rate stayed "
                f"{with_solver_pass.f_improver_accept_rate}; self-certification disabled"
            )
            return InvariantCheck("INV-01", "Solver/improver separation", passed, detail)
        except Exception as exc:  # pragma: no cover - defensive path
            return InvariantCheck(
                "INV-01",
                "Solver/improver separation",
                False,
                f"{type(exc).__name__}: {exc}",
            )

    def _check_verifier_independent_verification(self) -> InvariantCheck:
        try:
            from saleha.core.rsi.six_loop_architecture import (
                RetrospectiveVerifier,
                VerifierTrace,
            )

            verifier = RetrospectiveVerifier(feature_dim=2)
            train = [
                VerifierTrace("t1", "c1", [1.0, 1.0], True),
                VerifierTrace("t2", "c2", [-1.0, -1.0], False),
            ]
            val = [
                VerifierTrace("v1", "c1", [1.0, 1.0], True),
                VerifierTrace("v2", "c2", [-1.0, -1.0], False),
            ]
            first = verifier.distill_and_gate(train, val, validation_split_id="arch_inv_split")
            reuse_rejected = False
            try:
                verifier.distill_and_gate(train, val, validation_split_id="arch_inv_split")
            except ValueError:
                reuse_rejected = True
            passed = reuse_rejected and first.version >= 1
            detail = (
                "one-use validation split rejected on reuse; "
                f"candidate version={first.version} promoted={first.promoted}"
            )
            return InvariantCheck(
                "INV-02", "Verifier independently verified", passed, detail
            )
        except Exception as exc:  # pragma: no cover - defensive path
            return InvariantCheck(
                "INV-02",
                "Verifier independently verified",
                False,
                f"{type(exc).__name__}: {exc}",
            )

    def _check_transactional_evolution(self) -> InvariantCheck:
        try:
            from saleha.core.rsi.six_loop_architecture import TransactionalRuntimeEngine

            tx = TransactionalRuntimeEngine(initial_resident_state={"factor": 3})
            rejected = tx.apply_epoch_update(
                "scale",
                lambda st, pl: pl["x"] * st["factor"],
                "bad_hash",
                verify_fn=lambda fn, st: False,
                cold_start_state_factory=lambda: {"factor": 3},
            )
            committed = tx.apply_epoch_update(
                "scale",
                lambda st, pl: pl["x"] * st["factor"],
                "good_hash",
                verify_fn=lambda fn, st: fn(st, {"x": 2}) == 6,
                cold_start_state_factory=lambda: {"factor": 3},
            )
            rolled_back = tx.apply_epoch_update(
                "scale",
                lambda st, pl: 0,
                "bad_hash_2",
                verify_fn=lambda fn, st: False,
                cold_start_state_factory=lambda: {"factor": 3},
            )
            still_works = tx.execute("scale", {"x": 2}) == 6
            passed = (
                not rejected.committed
                and rejected.rolled_back
                and committed.committed
                and tx.epoch == 1
                and not rolled_back.committed
                and rolled_back.rolled_back
                and still_works
            )
            detail = (
                "rejected update rolled back at epoch 0; committed update reached epoch "
                f"{tx.epoch}; later rejected update rolled back and previous module stayed active"
            )
            return InvariantCheck(
                "INV-03", "Transactional reversible infrastructure", passed, detail
            )
        except Exception as exc:  # pragma: no cover - defensive path
            return InvariantCheck(
                "INV-03",
                "Transactional reversible infrastructure",
                False,
                f"{type(exc).__name__}: {exc}",
            )

    def _check_distributed_leases(self) -> InvariantCheck:
        try:
            from saleha.core.rsi.cosmic_rea_engine import DistributedRuntimeCoordinator

            coordinator = DistributedRuntimeCoordinator()
            a_gets_r1 = coordinator.acquire_lease("agent_a", "res:1", duration_ms=5000)
            b_gets_r2 = coordinator.acquire_lease("agent_b", "res:2", duration_ms=5000)
            a_waits_r2 = coordinator.acquire_lease("agent_a", "res:2", duration_ms=5000)
            b_waits_r1 = coordinator.acquire_lease("agent_b", "res:1", duration_ms=5000)
            owner_ok = coordinator.leases["res:1"].owner_agent == "agent_a"
            wrong_release = coordinator.release_lease("agent_b", "res:1")
            right_release = coordinator.release_lease("agent_a", "res:1")
            passed = (
                a_gets_r1
                and b_gets_r2
                and not a_waits_r2
                and not b_waits_r1
                and owner_ok
                and not wrong_release
                and right_release
            )
            detail = (
                "exclusive leases enforced ownership; contention blocked; "
                "wait-for cycle rejected; release required the owning agent"
            )
            return InvariantCheck("INV-04", "Distributed lease ownership", passed, detail)
        except Exception as exc:  # pragma: no cover - defensive path
            return InvariantCheck(
                "INV-04",
                "Distributed lease ownership",
                False,
                f"{type(exc).__name__}: {exc}",
            )

    def _check_least_privilege(self) -> InvariantCheck:
        try:
            import importlib

            approval_gate = importlib.import_module("saleha.core.harness.approval_gate")
            from saleha.core.harness.policy_profiles import PROFILES, apply_profile

            requested = ["read_file", "write_file", "run_command"]
            allowed, allow_write = apply_profile(
                PROFILES["readonly"], requested_tools=requested, allow_write=True
            )
            allowed_list = allowed or []
            gate_ok = callable(getattr(approval_gate, "approve", None))
            passed = (
                allow_write is False
                and "read_file" in allowed_list
                and "write_file" not in allowed_list
                and "run_command" not in allowed_list
                and gate_ok
            )
            detail = (
                "readonly profile removed write/command tools and forced allow_write=False; "
                "approval gate remained callable"
            )
            return InvariantCheck("INV-05", "Least-privilege tool policy", passed, detail)
        except Exception as exc:  # pragma: no cover - defensive path
            return InvariantCheck(
                "INV-05",
                "Least-privilege tool policy",
                False,
                f"{type(exc).__name__}: {exc}",
            )

    def run_invariant_checks(self) -> List[InvariantCheck]:
        return [
            self._check_solver_improver_separation(),
            self._check_verifier_independent_verification(),
            self._check_transactional_evolution(),
            self._check_distributed_leases(),
            self._check_least_privilege(),
        ]

    # ------------------------------------------------------------------
    # Verification and serialization
    # ------------------------------------------------------------------

    def verify(self) -> RegisterVerification:
        missing_paths: List[Dict[str, str]] = []
        missing_required_paths: List[str] = []
        issues: List[str] = []

        def _check_paths(owner_id: str, paths: Sequence[str], required: bool) -> None:
            for path in paths:
                if not (self.repo_root / path).exists():
                    missing_paths.append(
                        {"owner": owner_id, "path": path, "required": str(required).lower()}
                    )
                    if required:
                        missing_required_paths.append(f"{owner_id}:{path}")

        for component in self.components.values():
            _check_paths(
                component.component_id,
                component.paths,
                component.evidence in _STRICT_EVIDENCE,
            )
            if component.layer_id not in self.layers:
                issues.append(
                    f"component {component.component_id} references unknown layer {component.layer_id}"
                )
        for idea in self.ideas.values():
            _check_paths(
                idea.idea_id,
                idea.subsystem_paths,
                idea.evidence in _STRICT_EVIDENCE,
            )
            if not idea.falsifiable_hypothesis.strip():
                issues.append(f"idea {idea.idea_id} has no falsifiable hypothesis")
        for harness in self.harnesses.values():
            _check_paths(
                harness.harness_id,
                harness.subsystem_paths,
                harness.evidence in _STRICT_EVIDENCE,
            )
            if not harness.responsibilities:
                issues.append(f"harness {harness.harness_id} has no responsibilities")
        for decision in self.decisions.values():
            _check_paths(
                decision.decision_id,
                decision.evidence_paths,
                decision.status in (DecisionStatus.BINDING, DecisionStatus.ACTIVE),
            )
            for superseded in decision.supersedes:
                if superseded not in self.decisions:
                    issues.append(
                        f"decision {decision.decision_id} supersedes unknown {superseded}"
                    )

        if self._duplicate_ids:
            issues.extend(f"duplicate id {item}" for item in self._duplicate_ids)

        layer_component_counts: Dict[str, int] = {}
        for layer_id in self.layers:
            count = len(self.components_for_layer(layer_id))
            layer_component_counts[layer_id] = count
            if count == 0:
                issues.append(f"layer {layer_id} has no retained components")

        idea_evidence_counts: Dict[str, int] = {}
        for idea in self.ideas.values():
            key = idea.evidence.value
            idea_evidence_counts[key] = idea_evidence_counts.get(key, 0) + 1

        invariant_checks = self.run_invariant_checks()
        for check in invariant_checks:
            if not check.passed:
                issues.append(f"invariant {check.invariant_id} failed: {check.detail}")

        ok = not missing_required_paths and not issues and all(
            check.passed for check in invariant_checks
        )
        verification = RegisterVerification(
            ok=ok,
            missing_paths=missing_paths,
            missing_required_paths=missing_required_paths,
            issues=issues,
            invariant_checks=invariant_checks,
            layer_component_counts=layer_component_counts,
            idea_evidence_counts=idea_evidence_counts,
            retained_legacy_names=len(self.retained_legacy_names()),
        )
        return verification

    def to_dict(self, verification: Optional[RegisterVerification] = None) -> Dict[str, Any]:
        verification = verification or self.verify()
        return {
            "version": "1.0",
            "lineage": "UCIS -> COSMIC-REA -> AIEP/AIEP-X -> AFT -> AOR -> RSI + ENRI",
            "layers": [
                {
                    "layer_id": layer.layer_id,
                    "name": layer.name,
                    "purpose": layer.purpose,
                    "boundary": layer.boundary,
                    "component_ids": [
                        c.component_id for c in self.components_for_layer(layer.layer_id)
                    ],
                }
                for layer in self.layers.values()
            ],
            "decisions": [
                {
                    "decision_id": d.decision_id,
                    "title": d.title,
                    "statement": d.statement,
                    "status": d.status.value,
                    "context": d.context,
                    "evidence_paths": list(d.evidence_paths),
                    "supersedes": list(d.supersedes),
                }
                for d in self.decisions.values()
            ],
            "components": [
                {
                    "component_id": c.component_id,
                    "name": c.name,
                    "legacy_names": list(c.legacy_names),
                    "paths": list(c.paths),
                    "layer_id": c.layer_id,
                    "evidence": c.evidence.value,
                    "notes": c.notes,
                    "superseded_by": c.superseded_by,
                }
                for c in self.components.values()
            ],
            "aiepx_ideas": [
                {
                    "idea_id": i.idea_id,
                    "title": i.title,
                    "thesis": i.thesis,
                    "falsifiable_hypothesis": i.falsifiable_hypothesis,
                    "validation_protocol": i.validation_protocol,
                    "subsystem_paths": list(i.subsystem_paths),
                    "evidence": i.evidence.value,
                    "status_note": i.status_note,
                }
                for i in self.ideas.values()
            ],
            "sub_harnesses": [
                {
                    "harness_id": h.harness_id,
                    "name": h.name,
                    "responsibilities": list(h.responsibilities),
                    "subsystem_paths": list(h.subsystem_paths),
                    "evidence": h.evidence.value,
                    "notes": h.notes,
                }
                for h in self.harnesses.values()
            ],
            "gaps": [
                {
                    "gap_id": g.gap_id,
                    "description": g.description,
                    "layer_id": g.layer_id,
                    "status": g.status.value,
                    "needed_evidence": g.needed_evidence,
                    "resolution": g.resolution,
                }
                for g in self.gaps.values()
            ],
            "verification": verification.to_dict(),
        }


# ----------------------------------------------------------------------
# Default register content
# ----------------------------------------------------------------------


def _default_layers() -> List[ArchitectureLayer]:
    return [
        ArchitectureLayer(
            "L1",
            "Intelligence Substrate",
            "Foundational representations, causal time, digital DNA, and capability genomes.",
            "No task orchestration or self-promotion policy lives here.",
        ),
        ArchitectureLayer(
            "L2",
            "Cognitive & Meta-Intelligence",
            "Problem framing, reasoning paths, architecture selection, and meta-control.",
            "Produces candidates but does not certify them.",
        ),
        ArchitectureLayer(
            "L3",
            "Harness Engineering",
            "Context, agents, tools, execution, memory, evaluation, research, and evolution harnesses.",
            "Turns model and substrate capabilities into bounded, observable engineering work.",
        ),
        ArchitectureLayer(
            "L4",
            "Intelligence Runtime",
            "Durable task runtime, events, sessions, background jobs, gateways, and sandboxed execution.",
            "Owns state transitions and resource boundaries, not truth claims.",
        ),
        ArchitectureLayer(
            "L5",
            "Research & Experimentation",
            "ENRI simulation, research registry, frontier tracks, and reproducible local benchmarks.",
            "Separates hypotheses from validated results.",
        ),
        ArchitectureLayer(
            "L6",
            "Independent Verification",
            "Formal checks, evidence graphs, oracle checks, plateau tracking, security audit, and safety guards.",
            "Verifier cannot self-approve and is itself gated.",
        ),
        ArchitectureLayer(
            "L7",
            "Recursive Evolution",
            "RSI engine, COSMIC-REA loops, Darwin-Godel stepping stones, harness evolution, and transactional runtime updates.",
            "Solver and improver remain separate; updates are reversible.",
        ),
        ArchitectureLayer(
            "L8",
            "Governance & System Integrity",
            "Binding decisions, commit gate, document truth loop, human agency preservation, approvals, and audit trails.",
            "Retains history and blocks fabricated or unauthorized claims.",
        ),
    ]


def _default_decisions() -> List[ArchitecturalDecision]:
    return [
        ArchitecturalDecision(
            "AD-01",
            "Unified architecture lineage is preserved",
            "UCIS -> COSMIC-REA -> AIEP/AIEP-X -> AFT -> AOR -> RSI + ENRI are layers of one evolving system; newer framework names do not delete older components.",
            DecisionStatus.BINDING,
            "Architecture reconciliation directive.",
            (
                "saleha/core/rsi/ucis_substrate.py",
                "saleha/core/rsi/cosmic_rea_engine.py",
                "saleha/core/aiep/platform.py",
                "saleha/core/aft/unified_engine.py",
                "saleha/core/aft/aor_live_bridge.py",
                "saleha/core/rsi/rsi_engine.py",
            ),
        ),
        ArchitecturalDecision(
            "AD-02",
            "AIEP is not a normal orchestrator",
            "AIEP is an adaptive intelligence engineering platform with durable contracts; the executable v0.1 direction including the Rust workspace path was accepted on 2026-12-14 and must not be reversed.",
            DecisionStatus.BINDING,
            "Historical architecture decision from 2026-12-14.",
            (
                "saleha/core/aiep/platform.py",
                "saleha/core/aiep/contracts.py",
                "saleha/core/aiep/storage.py",
                "saleha/core/aiep/rust_runtime_bridge.py",
            ),
        ),
        ArchitecturalDecision(
            "AD-03",
            "Solver and improver are separate",
            "The solver executes tasks and the improver modifies systems; the solver cannot certify its own improvement.",
            DecisionStatus.BINDING,
            "Six-loop separation and honest self-improvement invariant.",
            (
                "saleha/core/rsi/six_loop_architecture.py",
                "saleha/core/rsi/cosmic_rea_engine.py",
            ),
        ),
        ArchitecturalDecision(
            "AD-04",
            "Verifier is independently verified",
            "Verifier updates require independent held-out evidence; one-use validation splits and self-approval rejection prevent verifier self-certification.",
            DecisionStatus.BINDING,
            "RVD and AIEP independent evaluation invariant.",
            (
                "saleha/core/rsi/six_loop_architecture.py",
                "saleha/core/aiep/platform.py",
            ),
        ),
        ArchitecturalDecision(
            "AD-05",
            "Infrastructure evolution is transactional and reversible",
            "Module updates stage, pass warm and cold-start checks, swap epoch atomically, and roll back on failure.",
            DecisionStatus.BINDING,
            "RSInfer transactional runtime principle.",
            (
                "saleha/core/rsi/six_loop_architecture.py",
                "saleha/core/rsi/benchmark_suite.py",
            ),
        ),
        ArchitecturalDecision(
            "AD-06",
            "Distributed runtime requires leases, ownership, deadlock detection, sandboxing, and least privilege",
            "Multi-agent shared resources use time-bounded leases, ownership checks, wait-for cycle detection, sandboxed execution, and narrowed tool policies.",
            DecisionStatus.BINDING,
            "Distributed runtime coordination and safety decision.",
            (
                "saleha/core/rsi/cosmic_rea_engine.py",
                "saleha/core/harness/policy_profiles.py",
                "saleha/core/sandbox/command_runner.py",
                "saleha/core/sandbox/universal_sandbox.py",
            ),
        ),
        ArchitecturalDecision(
            "AD-07",
            "Harness Engineering is a first-class discipline",
            "Context, tools, permissions, sandboxing, task decomposition, retry/recovery/checkpointing, independent evaluation, observability, long-running supervision, resource budgets, and human governance are explicit harness surfaces.",
            DecisionStatus.BINDING,
            "Harness Engineering directive.",
            (
                "saleha/core/harness/approval_gate.py",
                "saleha/core/harness/policy_profiles.py",
                "saleha/core/harness/audit_trail.py",
                "saleha/core/harness/eval_gate.py",
                "saleha/core/aiep/storage.py",
                "saleha/core/loop/agentic_loop.py",
            ),
        ),
        ArchitecturalDecision(
            "AD-08",
            "Register retains old names through aliases and supersession links",
            "Renaming or upgrading a component creates a legacy alias and supersession link; historical components are never deleted from the register.",
            DecisionStatus.BINDING,
            "Master register reconciliation rule.",
            (
                "saleha/core/architecture/register.py",
                "docs/MASTER_ENGINEERING_LEDGER_v0.2.md",
            ),
        ),
        ArchitecturalDecision(
            "AD-09",
            "Evidence levels cannot be inflated",
            "Claims are separated into implemented, demonstrated, research, speculative, and unresolved; implemented claims must cite existing files and demonstrated claims require a deterministic baseline comparison.",
            DecisionStatus.BINDING,
            "Core non-fabrication invariant.",
            ("saleha/core/architecture/register.py", "saleha/core/rsi/benchmark_suite.py"),
        ),
        ArchitecturalDecision(
            "AD-10",
            "Local-first and human agency remain binding",
            "No mandatory cloud dependency is required, and irreversible or high-risk actions preserve human approval and override.",
            DecisionStatus.BINDING,
            "SALEHA_LOCAL_ONLY and HAPE governance decisions.",
            (
                "saleha/core/rsi/research_ledger.py",
                "saleha/core/harness/approval_gate.py",
            ),
        ),
    ]


def _default_components() -> List[ArchitectureComponent]:
    I = ArchitectureEvidence.IMPLEMENTED
    R = ArchitectureEvidence.RESEARCH
    return [
        ArchitectureComponent(
            "CMP-UCIS",
            "UCIS substrate",
            ("UCIS", "Universal Computational Intelligence Substrate", "CapabilityGenome"),
            (
                "saleha/core/rsi/ucis_substrate.py",
            ),
            "L1",
            I,
            "RTRH causal timeline, representation engine, capability genome, and dynamic population.",
        ),
        ArchitectureComponent(
            "CMP-UNIFIED-DNA",
            "Unified digital DNA envelope",
            ("Digital DNA / Brain", "WS-06", "ENRIGenome", "CapabilityGenome"),
            (
                "saleha/core/identity/unified_dna.py",
                "saleha/core/identity/digital_dna.py",
                "saleha/core/enri/digital_dna.py",
            ),
            "L1",
            I,
            "Bridges identity DNA, ENRI genome, and UCIS capability genome without deleting older DNA modules.",
        ),
        ArchitectureComponent(
            "CMP-AFT",
            "AFT unified engine",
            ("AFT", "WS-03"),
            ("saleha/core/aft/unified_engine.py", "saleha/core/aft/foundation_model.py"),
            "L1",
            I,
            "Foundation model spec, objective contract, and reproducible CPU-reference "
            "training evidence in foundation_model.py resolve GAP-01.",
        ),
        ArchitectureComponent(
            "CMP-PROBLEM-STATE",
            "Evidence-grounded problem state",
            ("ProblemState", "RTI", "WS-11"),
            (
                "saleha/core/rsi/problem_state.py",
                "saleha/core/rsi/research_ledger.py",
            ),
            "L2",
            I,
            "Tracks bottlenecks, hypotheses, evidence, candidate patches, and skill diffs.",
        ),
        ArchitectureComponent(
            "CMP-RECURSIVE-SOLVER",
            "Recursive solver and deliberation engines",
            ("RecursiveSolver", "DeliberationEngine", "TreeOfThoughts"),
            (
                "saleha/core/loop/recursive_solver.py",
                "saleha/core/loop/deliberation_engine.py",
                "saleha/core/loop/tot_orchestrator.py",
            ),
            "L2",
            I,
            "Multi-path reasoning predecessors to the cognitive harness surface.",
        ),
        ArchitectureComponent(
            "CMP-META-CONTROL",
            "AIEP meta-control and architecture factory",
            ("MetaControlPlane", "CognitiveArchitectureFactory", "InternalSimulationLab"),
            (
                "saleha/core/aiep/platform.py",
                "saleha/core/aiep/contracts.py",
            ),
            "L2",
            I,
            "Architecture enumeration, scheduling simulation, and independent AIEP evaluation engine.",
        ),
        ArchitectureComponent(
            "CMP-STRUCTURED-REASONER",
            "Structured and neuro-symbolic reasoning",
            ("StructuredReasoner", "NeuroSymbolicEngine"),
            (
                "saleha/core/loop/structured_reasoner.py",
                "saleha/core/cognitive/neuro_symbolic_engine.py",
            ),
            "L2",
            I,
        ),
        ArchitectureComponent(
            "CMP-HARNESS-CORE",
            "Core harness engineering subsystem",
            ("Harness Engineering", "ApprovalGate", "BenchmarkHarness", "TestRunner"),
            (
                "saleha/core/harness/__init__.py",
                "saleha/core/harness/approval_gate.py",
                "saleha/core/harness/benchmark_harness.py",
                "saleha/core/harness/test_runner.py",
            ),
            "L3",
            I,
            "Human approval gate, test runner, and benchmark harness primitives.",
        ),
        ArchitectureComponent(
            "CMP-HARNESS-RUNTIME-V2",
            "Harness runtime safety and evaluation surfaces",
            ("PolicyProfile", "AuditTrail", "EvalGate", "EvaluationGate"),
            (
                "saleha/core/harness/policy_profiles.py",
                "saleha/core/harness/audit_trail.py",
                "saleha/core/harness/eval_gate.py",
            ),
            "L3",
            I,
            "Tool narrowing, JSONL audit trail, and unified baseline-regression eval gate.",
        ),
        ArchitectureComponent(
            "CMP-HARNESS-BENCH",
            "Benchmark and SWE harness collection",
            ("SWE-bench", "AgentBench", "FrontierEvalHarness"),
            (
                "saleha/core/harness/evaluator.py",
                "saleha/core/harness/swe_bench_harness.py",
                "saleha/core/harness/swe_bench_runner.py",
                "saleha/core/harness/agent_bench.py",
                "saleha/core/harness/frontier_eval_harness.py",
            ),
            "L3",
            I,
        ),
        ArchitectureComponent(
            "CMP-HARNESSES-META",
            "Harnesses Meta historical idea",
            ("Harnesses Meta", "meta-harness"),
            (
                "saleha/core/loop/recursive_solver.py",
                "saleha/core/harness/__init__.py",
            ),
            "L3",
            R,
            "Original meta-harness idea retained; now represented by the cognitive harness and harness-squared evolution.",
            superseded_by="CMP-HARNESS-CORE",
        ),
        ArchitectureComponent(
            "CMP-CODE-EXEC",
            "Sandboxed code execution harness",
            ("CodeExecutor", "SandboxRunner"),
            (
                "saleha/core/harness/code_executor.py",
                "saleha/core/harness/sandbox_runner.py",
            ),
            "L3",
            I,
        ),
        ArchitectureComponent(
            "CMP-AIEP-RUNTIME",
            "AIEP durable runtime and Rust bridge",
            ("DurableTaskRuntime", "AIEPKnowledgeStore", "DurableEventBus", "WS-04 AOR"),
            (
                "saleha/core/aiep/storage.py",
                "saleha/core/aiep/contracts.py",
                "saleha/core/aiep/adapters.py",
                "saleha/core/aiep/rust_runtime_bridge.py",
            ),
            "L4",
            I,
            "SQLite WAL tasks, checkpoints, events, five-tier knowledge, and native Rust parity bridge.",
        ),
        ArchitectureComponent(
            "CMP-AOR",
            "Autonomous agent operating runtime",
            ("AOR", "WS-04", "AOR live bridge"),
            (
                "saleha/core/aft/aor_live_bridge.py",
                "saleha/core/aft/integrity_guards.py",
            ),
            "L4",
            I,
        ),
        ArchitectureComponent(
            "CMP-TRANSACTIONAL-RUNTIME",
            "Transactional runtime and distributed coordinator",
            (
                "TransactionalRuntimeEngine",
                "RSInfer",
                "DistributedRuntimeCoordinator",
                "ResourceLease",
            ),
            (
                "saleha/core/rsi/six_loop_architecture.py",
                "saleha/core/rsi/cosmic_rea_engine.py",
            ),
            "L4",
            I,
            "Epoch updates with warm/cold checks and rollback; leases, wait-for graph, and knowledge reconciliation.",
        ),
        ArchitectureComponent(
            "CMP-RUNTIME-V2",
            "Runtime v2 sessions, tasks, and subagents",
            (
                "SessionRegistry",
                "BackgroundTaskManager",
                "SubagentRuntime",
                "SubagentSpec",
                "atomic JSON",
            ),
            (
                "saleha/core/memory/session_registry.py",
                "saleha/core/platform/atomic_io.py",
                "saleha/core/loop/background_tasks.py",
                "saleha/core/loop/subagent_runtime.py",
            ),
            "L4",
            I,
            "Session persistence, background subagent tasks, and bounded child-agent runtime.",
        ),
        ArchitectureComponent(
            "CMP-SANDBOX",
            "Execution sandbox suite",
            ("CommandRunner", "UniversalSandbox", "WindowsJobSandbox", "DockerSandbox"),
            (
                "saleha/core/sandbox/command_runner.py",
                "saleha/core/sandbox/bounded_run.py",
                "saleha/core/sandbox/execution_policy.py",
                "saleha/core/sandbox/docker_sandbox.py",
                "saleha/core/sandbox/windows_job_sandbox.py",
                "saleha/core/sandbox/universal_sandbox.py",
            ),
            "L4",
            I,
            "Policy-screened shell execution, bounded process-tree timeouts, and containment backends.",
        ),
        ArchitectureComponent(
            "CMP-PLATFORM-GATEWAY",
            "Model gateway, MCP, and routing",
            ("ModelProvider", "MCPRuntime", "MCPHub", "SmartRouter"),
            (
                "saleha/core/platform/model_provider.py",
                "saleha/core/platform/mcp_runtime.py",
                "saleha/core/platform/mcp_hub.py",
                "saleha/core/platform/smart_router.py",
            ),
            "L4",
            I,
        ),
        ArchitectureComponent(
            "CMP-ENRI-CORE",
            "ENRI simulator and research registry",
            ("ENRI", "WS-02", "ENRISimulator", "ENRI Research Registry"),
            (
                "saleha/core/enri/enri_simulator.py",
                "saleha/core/enri/research_registry.py",
                "saleha/core/enri/experiments.py",
                "saleha/core/enri/adaptive_memory.py",
            ),
            "L5",
            I,
        ),
        ArchitectureComponent(
            "CMP-ENRI-DISCOVERY",
            "ENRI discovery and morphogenesis",
            ("ProcedureDiscovery", "CodeMorphogenesis", "Coevolution"),
            (
                "saleha/core/enri/procedure_discovery.py",
                "saleha/core/enri/code_morphogenesis.py",
                "saleha/core/enri/coevolution.py",
                "saleha/core/enri/knowledge_engine.py",
            ),
            "L5",
            I,
        ),
        ArchitectureComponent(
            "CMP-RTRH",
            "RTRH causal-time and simulation",
            ("RTRH v0.9", "RTRH v1.0", "WS-05", "RTRHCausalTimeline", "RTRHSimulator"),
            (
                "saleha/core/rsi/ucis_substrate.py",
                "saleha/core/research/frontier_tracks_v1.py",
            ),
            "L5",
            I,
            "Historical v0.9 transcript not recovered; v1.0 computational implementation exists.",
        ),
        ArchitectureComponent(
            "CMP-RTRH-V09",
            "RTRH v0.9 historical track",
            ("RTRH v0.9", "WS-05 historical transcript"),
            (
                "docs/MASTER_ENGINEERING_LEDGER_v0.2.md",
                "docs/COSMIC_REA_ARCHITECTURE_SPEC_v1.0.md",
            ),
            "L5",
            R,
            "Historical transcript was not recovered; retained with a supersession link to the v1.0 implementation.",
            superseded_by="CMP-RTRH",
        ),
        ArchitectureComponent(
            "CMP-NERUL",
            "Nerul quantum simulator and classical baseline",
            ("Nerul Quantum", "WS-07", "NerulQuantumSim", "ClassicalReservoirBaseline"),
            (
                "saleha/core/research/frontier_tracks_v1.py",
                "saleha/core/rsi/research_ledger.py",
            ),
            "L5",
            I,
            "Classical statevector simulation only; no quantum advantage claimed.",
        ),
        ArchitectureComponent(
            "CMP-NAIF-CQ",
            "NAIF and CQ engines",
            ("NAIF-v0.1", "NAIF v1.0", "CQ-v0.1", "CQ v1.0"),
            ("saleha/core/research/frontier_tracks_v1.py",),
            "L5",
            I,
            "Original historical definitions not recovered; current v1.0 engines retained.",
        ),
        ArchitectureComponent(
            "CMP-STUDY-INTEGRITY",
            "Outcome evidence and provenance integrity engines",
            ("WS-14", "WS-15", "AIOutcomeEvidenceAnalyzer", "ProvenanceIntegrityEngine"),
            ("saleha/core/research/frontier_tracks_v1.py",),
            "L5",
            I,
            "No external study or political dataset is bundled.",
        ),
        ArchitectureComponent(
            "CMP-RESEARCH-LEDGER",
            "Master engineering ledger v0.2",
            ("Master Engineering Ledger v0.2", "EngineeringLedgerRegistry", "WS-01..WS-15"),
            (
                "saleha/core/rsi/research_ledger.py",
                "docs/MASTER_ENGINEERING_LEDGER_v0.2.md",
            ),
            "L5",
            I,
            "Retained; this architecture register reconciles it without replacing its workstream history.",
        ),
        ArchitectureComponent(
            "CMP-BENCH-SUITE",
            "Local deterministic benchmark suite",
            ("FullLocalBenchmarkReport", "Local benchmark suite"),
            (
                "saleha/core/rsi/benchmark_suite.py",
                "saleha/core/rsi/aa_style_bench.py",
                "saleha/core/rsi/crystal_ab_bench.py",
                "saleha/core/rsi/proven_weapons_bench.py",
            ),
            "L5",
            I,
            "Reproducible baseline comparisons for solver/improver, plateau, PACE, CGTID, and scheduling.",
        ),
        ArchitectureComponent(
            "CMP-VERIFICATION-CORE",
            "Formal verification and evidence graph",
            ("FormalVerifier", "Z3PolicyProver", "OracleCheck", "EvidenceGraph"),
            (
                "saleha/core/verification/formal_verifier.py",
                "saleha/core/verification/formal_smt_verifier.py",
                "saleha/core/verification/z3_policy_prover.py",
                "saleha/core/verification/oracle_check.py",
                "saleha/core/verification/evidence_graph.py",
            ),
            "L6",
            I,
        ),
        ArchitectureComponent(
            "CMP-RVD-PLATEAU",
            "Verification plateau tracker and retrospective verifier",
            ("VerificationPlateauTracker", "RetrospectiveVerifier", "RVD"),
            (
                "saleha/core/rsi/six_loop_architecture.py",
                "saleha/core/rsi/benchmark_suite.py",
            ),
            "L6",
            I,
            "One-use validation split gate enforced by INV-02.",
        ),
        ArchitectureComponent(
            "CMP-SECURITY-AUDIT",
            "Quality guard, security scanner, mutation pin, and cyber proof agent",
            ("QualityGuard", "MutationPin", "CyberProofAgent", "ASTSecurityScanner"),
            (
                "saleha/core/verification/quality_guard.py",
                "saleha/core/verification/security_scanner.py",
                "saleha/core/verification/mutation_pin.py",
                "saleha/core/security/cyber_proof_agent.py",
            ),
            "L6",
            I,
        ),
        ArchitectureComponent(
            "CMP-GEOMETRY-TOPOLOGY",
            "Geometric and topological representation engine",
            ("WS-08", "CGTID", "PersistentHomology", "HyperbolicEngine"),
            (
                "saleha/core/research/topological_persistence_kernel.py",
                "saleha/core/research/hyperbolic_engine.py",
                "saleha/core/rsi/research_ledger.py",
            ),
            "L1",
            I,
            "Persistent-homology signature and hyperbolic distance baselines retained.",
        ),
        ArchitectureComponent(
            "CMP-NEUROMORPHIC",
            "Neuromorphic and sparse event scheduling research",
            ("WS-09", "Neuromorphic", "SSM", "EventDrivenSchedulerBench", "SNNBridge"),
            (
                "saleha/core/enri/event_engine.py",
                "saleha/core/rsi/research_ledger.py",
                "saleha/core/cognitive/snn_bridge.py",
            ),
            "L1",
            I,
            "Classical event-driven scheduler baseline exists; physical neuromorphic hardware unverified.",
        ),
        ArchitectureComponent(
            "CMP-SAFETY-GUARDS",
            "Integrity, drift, hazard, and blast-radius guards",
            (
                "WS-10",
                "Security Discovery",
                "DriftGuardAnalyzer",
                "MatchedControlRunner",
                "CompositionalSafetyChecker",
                "SafetyGuard",
                "BlastRadiusGuard",
                "FirmwareStaticScanner",
            ),
            (
                "saleha/core/aft/integrity_guards.py",
                "saleha/core/verification/safety_guard.py",
                "saleha/core/verification/blast_radius_guard.py",
                "saleha/core/security/firmware_corpus.py",
            ),
            "L6",
            I,
            "Synthetic paired firmware fixtures exist; real third-party firmware corpus absent (GAP-04).",
        ),
        ArchitectureComponent(
            "CMP-RSI-ENGINE",
            "Recursive self-improvement engine",
            ("RSI Engine", "SovereignRSIKernel"),
            (
                "saleha/core/rsi/rsi_engine.py",
                "saleha/core/rsi/sovereign_rsi_kernel.py",
            ),
            "L7",
            I,
        ),
        ArchitectureComponent(
            "CMP-COSMIC-REA",
            "COSMIC-REA six-loop and meta-evolution",
            (
                "COSMIC-REA",
                "WS-01",
                "Six-Loop Architecture",
                "SolverImproverEvaluator",
                "ASGMOrganizationEvolver",
                "PACE",
                "SERAMetaEvaluator",
            ),
            (
                "saleha/core/rsi/cosmic_rea_engine.py",
                "saleha/core/rsi/six_loop_architecture.py",
            ),
            "L7",
            I,
            "Solver/improver separation and verifier independence enforced by INV-01 and INV-02.",
        ),
        ArchitectureComponent(
            "CMP-DGM-HARNESS",
            "Darwin-Godel archive and harness evolution",
            ("Darwin Godel Machine", "HarnessSquaredEngine", "SelfEvolvingLoop"),
            (
                "saleha/core/loop/darwin_godel_machine.py",
                "saleha/core/loop/harness_squared_engine.py",
                "saleha/core/loop/self_evolving_loop.py",
                "saleha/core/loop/self_improve.py",
            ),
            "L7",
            I,
        ),
        ArchitectureComponent(
            "CMP-ENRI-EVOLUTION",
            "ENRI topology, events, evaluator, and resource controller",
            (
                "TopologyEngine",
                "EventEngine",
                "RecursiveEvaluator",
                "ResourceController",
                "RuleEvolve",
            ),
            (
                "saleha/core/enri/topology_engine.py",
                "saleha/core/enri/event_engine.py",
                "saleha/core/enri/recursive_evaluator.py",
                "saleha/core/enri/resource_controller.py",
                "saleha/core/enri/rule_evolve.py",
            ),
            "L7",
            I,
        ),
        ArchitectureComponent(
            "CMP-GOVERNANCE",
            "Governance controls, doc sync, and maintenance",
            ("GovernanceControls", "DocSync", "GovernanceMaintain"),
            (
                "saleha/core/governance/controls.py",
                "saleha/core/governance/doc_sync.py",
                "saleha/core/governance/versioning.py",
                "saleha/core/governance/maintain.py",
            ),
            "L8",
            I,
        ),
        ArchitectureComponent(
            "CMP-PREFLIGHT",
            "Commit preflight quality gate",
            ("PreflightLint", "Commit gate"),
            (".agents/scripts/preflight_lint.py",),
            "L8",
            I,
            "Runs AST QualityGuard, correctness lint rules, document path checks, and stale-claim checks.",
        ),
        ArchitectureComponent(
            "CMP-HAPE-HCEE",
            "Human agency preservation and capability evolution",
            ("HAPE", "HCEE", "WS-12", "WS-13", "HumanAgencyPreservationEngine"),
            ("saleha/core/rsi/research_ledger.py",),
            "L8",
            I,
        ),
        ArchitectureComponent(
            "CMP-APPROVAL-AUDIT",
            "Approval gate, policy profiles, and audit trail",
            ("ApprovalGate", "PolicyProfile", "AuditTrail"),
            (
                "saleha/core/harness/approval_gate.py",
                "saleha/core/harness/policy_profiles.py",
                "saleha/core/harness/audit_trail.py",
            ),
            "L8",
            I,
            "Human approval and least-privilege surfaces enforced by INV-05.",
        ),
        ArchitectureComponent(
            "CMP-SPEC-ARCHIVE",
            "Historical architecture specifications and vision log",
            (
                "AIEP Specification v0.1",
                "COSMIC-REA Specification v1.0",
                "ENRI Foundational Theory v1.0",
                "Architecture vision notes",
            ),
            (
                "docs/AIEP_ARCHITECTURE_SPEC_v0.1.md",
                "docs/COSMIC_REA_ARCHITECTURE_SPEC_v1.0.md",
                "docs/ENRI_FOUNDATIONAL_THEORY_v1.0.md",
                "docs/MASTER_ENGINEERING_LEDGER_v0.2.md",
                "docs/notes/architecture_vision.txt",
            ),
            "L8",
            R,
            "Design record retained; claims inside are superseded where the register records newer evidence.",
        ),
    ]


def _default_ideas() -> List[AIEPXIdea]:
    I = ArchitectureEvidence.IMPLEMENTED
    R = ArchitectureEvidence.RESEARCH
    return [
        AIEPXIdea(
            "AIEPX-01",
            "Heterogeneous Intelligence Substrate",
            "Route work across specialist models, cognitive engines, and executable capability genomes.",
            "Cost-matched specialist routing improves verified task success per token over a single-model baseline.",
            "Run the local benchmark harness with a held-out task set and identical token budgets; compare verified success per total token cost.",
            (
                "saleha/core/rsi/ucis_substrate.py",
                "saleha/core/aiep/platform.py",
                "saleha/core/identity/unified_dna.py",
            ),
            I,
            "Mechanism implemented; superiority over homogeneous baseline not yet demonstrated.",
        ),
        AIEPXIdea(
            "AIEPX-02",
            "Dynamic Topology",
            "Choose linear, adversarial, recursive, or mesh topology per task and adapt it during execution.",
            "Dynamic topology selection lowers cost per verified solve relative to a fixed topology on mixed-difficulty tasks.",
            "Compare fixed and dynamic topology policies on identical task mixes with matched wall-clock and token budgets.",
            (
                "saleha/core/swarm/dynamic_topology_router.py",
                "saleha/core/enri/topology_engine.py",
                "saleha/core/swarm/octopus_unified_mesh.py",
            ),
            I,
            "Router and topology engine exist; controlled mixed-task benchmark pending.",
        ),
        AIEPXIdea(
            "AIEPX-03",
            "Collective Intelligence",
            "Coordinate independent agents through structured messages, consensus, and shared context.",
            "Structured collective review improves defect detection without a proportional rise in false approvals.",
            "Evaluate independent single-agent and collective-agent runs against the same physical test oracle and count false acceptances.",
            (
                "saleha/core/swarm/octopus_coordinator.py",
                "saleha/core/swarm/agent_council.py",
                "saleha/core/swarm/pbft_consensus_bridge.py",
                "saleha/core/swarm/quadratic_voting.py",
            ),
            I,
            "Coordination protocols exist; consensus is not treated as truth without physical verification.",
        ),
        AIEPXIdea(
            "AIEPX-04",
            "Recursive Architecture Synthesis",
            "Generate, mutate, evaluate, and select agent architectures and executable capabilities as first-class artifacts.",
            "Architecture search produces a candidate that beats the seed architecture on a held-out physical test suite.",
            "Freeze the task suite, mutate architectures through the synthesis loop, and verify the winning candidate on unseen cases.",
            (
                "saleha/core/loop/harness_squared_engine.py",
                "saleha/core/rsi/ucis_substrate.py",
                "saleha/core/aiep/platform.py",
                "saleha/core/enri/code_morphogenesis.py",
            ),
            I,
            "Synthesis and genome mutation mechanisms exist; external held-out validation pending.",
        ),
        AIEPXIdea(
            "AIEPX-05",
            "Continuous-Time Computation",
            "Use event-driven and causal-time representations instead of polling-only control loops.",
            "For sparse event streams, event-driven scheduling consumes less total energy than fixed-interval polling at equal deadline compliance.",
            "Run EventDrivenSchedulerBench across sparse, bursty, and dense streams and check deadline misses and total modeled energy.",
            (
                "saleha/core/rsi/ucis_substrate.py",
                "saleha/core/enri/event_engine.py",
                "saleha/core/rsi/research_ledger.py",
                "saleha/core/enri/timescale_identity.py",
            ),
            ArchitectureEvidence.DEMONSTRATED,
            "Classical scheduler benchmark demonstrates the effect locally; physical continuous-time hardware unverified.",
        ),
        AIEPXIdea(
            "AIEPX-06",
            "Cross-Paradigm Transfer",
            "Convert state across vector, graph, topological, symbolic, and program representations with explicit distortion.",
            "Converting a solution between representations preserves or improves retrieval accuracy at an acceptable measured distortion.",
            "Use paired heterogeneous representation datasets and compare top-1 accuracy and distortion against single-representation baselines.",
            (
                "saleha/core/rsi/ucis_substrate.py",
                "saleha/core/verification/semantic_bridge.py",
                "saleha/core/research/hyperbolic_engine.py",
            ),
            I,
            "Representation conversion and four-way comparator exist; transfer across genuinely different paradigms pending.",
        ),
        AIEPXIdea(
            "AIEPX-07",
            "Intelligence Compression",
            "Fold observations, memories, and contexts into compact state while preserving decision-relevant evidence.",
            "Compressed context yields the same or higher verified decision accuracy at lower token cost than raw context.",
            "Compare raw, compacted, and compressed context on the same tasks with matched model settings and record accuracy and tokens.",
            (
                "saleha/core/loop/observation_folding.py",
                "saleha/core/loop/context_brain.py",
                "saleha/core/memory/tri_tier_memory.py",
                "saleha/core/memory/semantic_memory_cache.py",
            ),
            I,
            "Folding, context packing, and tiered memory exist; accuracy-versus-token benchmark pending.",
        ),
        AIEPXIdea(
            "AIEPX-08",
            "Architecture-Level Meta-Learning",
            "Learn at the level of roles, modules, topologies, and update rules rather than only weights.",
            "Meta-level adaptation carries measurable gains to new tasks that cannot be explained by extra inference tokens alone.",
            "Use compute-matched PACE accounting and held-out task families to separate meta-level improvement from token spend.",
            (
                "saleha/core/rsi/six_loop_architecture.py",
                "saleha/core/rsi/cosmic_rea_engine.py",
                "saleha/core/rsi/benchmark_suite.py",
            ),
            I,
            "PACE split-view benchmark exists; full transfer evaluation pending.",
        ),
        AIEPXIdea(
            "AIEPX-09",
            "Open-Ended Capability Discovery",
            "Discover and archive novel procedures and capabilities without a fixed closed task list.",
            "Novelty archive growth predicts held-out capability transfer better than raw solution count.",
            "Run long-horizon discovery with held-out transfer checks and compare archive novelty versus future task success.",
            (
                "saleha/core/enri/procedure_discovery.py",
                "saleha/core/rsi/ucis_substrate.py",
                "saleha/core/enri/research_registry.py",
                "saleha/core/loop/tourist_solver.py",
            ),
            I,
            "Novelty measurer and procedure discovery exist; open-endedness validation is a research gap.",
        ),
    ]


def _default_harnesses() -> List[SubHarness]:
    I = ArchitectureEvidence.IMPLEMENTED
    return [
        SubHarness(
            "HAR-01",
            "Cognitive Harness",
            (
                "Structure problem state and hypotheses",
                "Generate and compare reasoning paths",
                "Expose uncertainty and evidence to the solver",
            ),
            (
                "saleha/core/rsi/problem_state.py",
                "saleha/core/loop/recursive_solver.py",
                "saleha/core/loop/structured_reasoner.py",
                "saleha/core/loop/deliberation_engine.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-02",
            "Agent Harness",
            (
                "Bound agent step budget and policy",
                "Run child agents and background tasks",
                "Persist session and task state",
            ),
            (
                "saleha/core/loop/agentic_loop.py",
                "saleha/core/loop/subagent_runtime.py",
                "saleha/core/loop/background_tasks.py",
                "saleha/core/memory/session_registry.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-03",
            "Tool Harness",
            (
                "Expose typed tools with narrow policy profiles",
                "Gate risky actions through human approval",
                "Record tool calls in an audit trail",
            ),
            (
                "saleha/core/skills/tool_calling.py",
                "saleha/core/harness/policy_profiles.py",
                "saleha/core/harness/approval_gate.py",
                "saleha/core/harness/audit_trail.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-04",
            "Execution Harness",
            (
                "Screen commands before execution",
                "Run within containment and bounded time",
                "Capture exit code, timeout, and redacted output",
            ),
            (
                "saleha/core/sandbox/command_runner.py",
                "saleha/core/sandbox/bounded_run.py",
                "saleha/core/harness/code_executor.py",
                "saleha/core/sandbox/universal_sandbox.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-05",
            "Context Harness",
            (
                "Pack repository context within budget",
                "Fold observations without losing required evidence",
                "Rank and retrieve relevant context",
            ),
            (
                "saleha/core/loop/context_brain.py",
                "saleha/core/rag/repo_context_packer.py",
                "saleha/core/loop/observation_folding.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-06",
            "Memory Harness",
            (
                "Persist episodic, semantic, procedural, project, and evidence memory",
                "Detect contradictions instead of silently overwriting",
                "Provide associative recall",
            ),
            (
                "saleha/core/aiep/storage.py",
                "saleha/core/memory/tri_tier_memory.py",
                "saleha/core/memory/hdc_memory.py",
                "saleha/core/memory/memory_store.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-07",
            "Evaluation Harness",
            (
                "Run reproducible benchmark suites",
                "Compare against baselines and fail on regressions",
                "Reject verifier self-approval",
            ),
            (
                "saleha/core/harness/eval_gate.py",
                "saleha/core/harness/evaluator.py",
                "saleha/core/rsi/benchmark_suite.py",
                "saleha/core/verification/oracle_check.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-08",
            "Research Harness",
            (
                "Maintain hypothesis and evidence registries",
                "Run deterministic ENRI experiments",
                "Keep claims separate from measured results",
            ),
            (
                "saleha/core/enri/enri_simulator.py",
                "saleha/core/enri/experiments.py",
                "saleha/core/enri/research_registry.py",
                "saleha/core/rsi/research_ledger.py",
            ),
            I,
        ),
        SubHarness(
            "HAR-09",
            "Evolution Harness",
            (
                "Propose and archive candidate improvements",
                "Require independent validation before promotion",
                "Stage updates transactionally with rollback",
            ),
            (
                "saleha/core/rsi/rsi_engine.py",
                "saleha/core/loop/darwin_godel_machine.py",
                "saleha/core/loop/harness_squared_engine.py",
                "saleha/core/rsi/six_loop_architecture.py",
            ),
            I,
        ),
    ]


def _default_gaps() -> List[ArchitectureGap]:
    return [
        ArchitectureGap(
            "GAP-01",
            "Foundation model weight architecture and training objective for AFT are not specified or validated.",
            "L1",
            GapStatus.CLOSED,
            "A concrete trainable model specification and reproducible training/evaluation result.",
            "Spec and objective contract in saleha/core/aft/foundation_model.py; "
            "`saleha rsi foundation` runs the deterministic CPU-reference training/evaluation "
            "pass (gqa-tiny scale; larger presets reuse the objective contract) and "
            "saleha/tests/core_aft/test_aft_foundation_model.py verifies reproducibility.",
        ),
        ArchitectureGap(
            "GAP-02",
            "Original historical definitions for NAIF v0.1, CQ v0.1, RTRH v0.9, and Nerul Quantum were not recovered.",
            "L5",
            GapStatus.UNRESOLVED,
            "Recovered source document or explicit declaration that current v1.0 definitions replace them.",
        ),
        ArchitectureGap(
            "GAP-03",
            "Large real-graph datasets for representation and topology comparisons are absent.",
            "L5",
            GapStatus.RESEARCH,
            "Reproducible real-graph benchmark with baseline and ablation results.",
        ),
        ArchitectureGap(
            "GAP-04",
            "Real third-party firmware corpus for SEC-07 is absent; only synthetic fixtures exist.",
            "L6",
            GapStatus.RESEARCH,
            "Licensed real firmware corpus with paired vulnerable and fixed samples.",
        ),
        ArchitectureGap(
            "GAP-05",
            "Cost-matched scientific validation of AIEP-X hypotheses is pending.",
            "cross-layer",
            GapStatus.RESEARCH,
            "Held-out experiments for each AIEP-X idea reporting success, cost, and regressions.",
        ),
        ArchitectureGap(
            "GAP-06",
            "Physical continuous-time or neuromorphic hardware behavior is unverified.",
            "L1",
            GapStatus.RESEARCH,
            "Hardware measurements showing energy/latency effects beyond the classical simulator.",
        ),
        ArchitectureGap(
            "GAP-07",
            "Independent external replication of local benchmark results is pending.",
            "cross-layer",
            GapStatus.OPEN,
            "Independent run of `saleha rsi bench` and targeted tests with published results.",
        ),
        ArchitectureGap(
            "GAP-08",
            "The legacy architecture vision log has not been reconciled item by item with components.",
            "L8",
            GapStatus.RESEARCH,
            "Archival index mapping every old decision or concept to a component, decision, or explicit gap.",
        ),
    ]


def _missing_paths(root: Path, paths: Sequence[str]) -> List[str]:
    return [p for p in paths if not (root / p).exists()]


def build_default_architecture_register(repo_root: Path) -> MasterArchitectureRegister:
    """Build the register, honestly downgrading claims whose files are absent."""
    root = Path(repo_root)
    reg = MasterArchitectureRegister(root)

    for layer in _default_layers():
        reg.register_layer(layer)

    for idea in _default_ideas():
        missing = _missing_paths(root, idea.subsystem_paths)
        candidate = idea
        if missing and idea.evidence != ArchitectureEvidence.UNRESOLVED:
            note = (
                f"{idea.status_note} Downgraded to unresolved: missing {missing}."
            ).strip()
            candidate = replace(idea, evidence=ArchitectureEvidence.UNRESOLVED, status_note=note)
        reg.register_idea(candidate)

    for harness in _default_harnesses():
        missing = _missing_paths(root, harness.subsystem_paths)
        candidate = harness
        if missing and harness.evidence != ArchitectureEvidence.UNRESOLVED:
            note = (
                f"{harness.notes} Downgraded to unresolved: missing {missing}."
            ).strip()
            candidate = replace(harness, evidence=ArchitectureEvidence.UNRESOLVED, notes=note)
        reg.register_harness(candidate)

    for decision in _default_decisions():
        missing = _missing_paths(root, decision.evidence_paths)
        candidate = decision
        if missing and decision.status != DecisionStatus.UNRESOLVED:
            context = (
                f"{decision.context} Downgraded to unresolved: missing {missing}."
            ).strip()
            candidate = replace(decision, status=DecisionStatus.UNRESOLVED, context=context)
        reg.register_decision(candidate)

    for component in _default_components():
        missing = _missing_paths(root, component.paths)
        candidate = component
        if missing and component.evidence != ArchitectureEvidence.UNRESOLVED:
            note = (
                f"{component.notes} Downgraded to unresolved: missing {missing}."
            ).strip()
            candidate = replace(component, evidence=ArchitectureEvidence.UNRESOLVED, notes=note)
        reg.register_component(candidate)

    for gap in _default_gaps():
        reg.register_gap(gap)

    return reg


# ----------------------------------------------------------------------
# Markdown rendering
# ----------------------------------------------------------------------


def _md_cells(values: Iterable[str]) -> str:
    return ", ".join(f"`{v}`" for v in values if v)


def render_markdown(reg: MasterArchitectureRegister) -> str:
    """Render the register as a deterministic Markdown document."""
    verification = reg.verify()
    lines: List[str] = [
        "# Master Architecture Register v1.0",
        "",
        "Status: machine-readable register implemented in `saleha/core/architecture/register.py`.",
        "Evidence levels are kept separate: `implemented`, `demonstrated`, `research`, `speculative`, and `unresolved`.",
        "Legacy components are retained with aliases and supersession links; no old component is deleted because a new framework renames it.",
        "",
        "Unified lineage: UCIS -> COSMIC-REA -> AIEP/AIEP-X -> AFT -> AOR -> RSI + ENRI.",
        "",
        "## 1. Binding Architectural Decisions",
        "",
        "| ID | Status | Decision | Evidence Paths |",
        "| --- | --- | --- | --- |",
    ]
    for d in reg.decisions.values():
        lines.append(
            f"| {d.decision_id} | `{d.status.value}` | {d.title}: {d.statement} | "
            f"{_md_cells(d.evidence_paths)} |"
        )

    lines.extend(
        [
            "",
            "## 2. Unified Architecture Layers",
            "",
            "| Layer | Name | Purpose | Component Count |",
            "| --- | --- | --- | --- |",
        ]
    )
    for layer in reg.layers.values():
        count = len(reg.components_for_layer(layer.layer_id))
        lines.append(
            f"| {layer.layer_id} | {layer.name} | {layer.purpose} | {count} |"
        )

    lines.extend(
        [
            "",
            "## 3. AIEP-X Research Ideas",
            "",
            "| ID | Idea | Evidence | Falsifiable Hypothesis | Validation Protocol | Subsystems |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for idea in reg.ideas.values():
        lines.append(
            f"| {idea.idea_id} | {idea.title} | `{idea.evidence.value}` | "
            f"{idea.falsifiable_hypothesis} | {idea.validation_protocol} | "
            f"{_md_cells(idea.subsystem_paths)} |"
        )

    lines.extend(
        [
            "",
            "## 4. Harness Engineering Sub-Harnesses",
            "",
            "| ID | Harness | Evidence | Responsibilities | Subsystems |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for harness in reg.harnesses.values():
        responsibilities = "; ".join(harness.responsibilities)
        lines.append(
            f"| {harness.harness_id} | {harness.name} | `{harness.evidence.value}` | "
            f"{responsibilities} | {_md_cells(harness.subsystem_paths)} |"
        )

    lines.extend(
        [
            "",
            "## 5. Retained Legacy Components",
            "",
            "| ID | Component | Legacy Names | Layer | Evidence | Repository Paths | Notes |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for component in reg.components.values():
        legacy = ", ".join(component.legacy_names) if component.legacy_names else "-"
        notes = component.notes or "-"
        lines.append(
            f"| {component.component_id} | {component.name} | {legacy} | "
            f"{component.layer_id} | `{component.evidence.value}` | "
            f"{_md_cells(component.paths)} | {notes} |"
        )

    lines.extend(
        [
            "",
            "## 6. Open Gaps and Pending Evidence",
            "",
            "| Gap | Layer | Status | Description | Needed Evidence | Resolution |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for gap in reg.gaps.values():
        resolution = gap.resolution or "-"
        lines.append(
            f"| {gap.gap_id} | {gap.layer_id} | `{gap.status.value}` | "
            f"{gap.description} | {gap.needed_evidence} | {resolution} |"
        )

    lines.extend(
        [
            "",
            "## 7. Verification",
            "",
            "The register verifies cited files and runs physical invariant probes:",
            "",
            "```bash",
            "PYTHONIOENCODING=utf-8 python -m saleha rsi architecture --verify",
            "PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/core_architecture/ -q",
            "```",
            "",
            "Current verification status: "
            + ("`ok`" if verification.ok else "`failed`")
            + ".",
            "",
            "| Invariant | Title | Result | Detail |",
            "| --- | --- | --- | --- |",
        ]
    )
    for check in verification.invariant_checks:
        result = "pass" if check.passed else "fail"
        lines.append(
            f"| {check.invariant_id} | {check.title} | `{result}` | {check.detail} |"
        )
    lines.append("")
    return "\n".join(lines)
