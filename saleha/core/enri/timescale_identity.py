"""Multi-Timescale Executive Loop & Computational Identity Invariants (COSMIC-REA v0.2).

Implements two foundational pillars from ENRI Research v0.2:
1. Computational Identity Invariants I_t = f(C_t, M_t, G_t, H_t): verifies historical
   provenance, core capability/commitment preservation, permission & safety bounds,
   and resource ceilings across Digital DNA module upgrades.
2. MultiTimescaleLoop: separates state evolution into 4 coupled timescales:
   - Microstate (ms-s): ingest events, detect memory conflicts, absorb transient noise.
   - Cognitive (s-min): PEPE causal error diagnosis and structural reasoning audit.
   - Learning (min-days): memory consolidation across sustained failure patterns.
   - Evolutionary (days-months): gated Digital DNA + Identity Invariant evolution.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from saleha.core.enri.digital_dna import ENRIGenome
from saleha.core.enri.enri_simulator import ENRISimulator, StepResult
from saleha.core.enri.recursive_evaluator import ErrorClass, EvaluationMetrics


@dataclass(frozen=True)
class IdentityInvariantConfig:
    """Required continuity properties preserved across architectural self-modification."""

    required_capabilities: tuple[str, ...] = (
        "event_replay",
        "conflict_detection",
        "dna_rollback",
    )
    required_modules: tuple[str, ...] = (
        "event_engine",
        "resource_controller",
        "recursive_evaluator",
    )
    min_safety_floor: float = 0.8
    max_compute_ceiling: float = 500.0
    max_module_churn_ratio: float = 0.6


@dataclass(frozen=True)
class IdentityAuditReport:
    """Measured continuity check across an architectural genome transition."""

    preserved: bool
    provenance_ok: bool
    capabilities_ok: bool
    safety_ok: bool
    budget_ok: bool
    churn_ok: bool
    violations: tuple[str, ...]


class ComputationalIdentityChecker:
    """Enforces I_t continuity invariants when ENRI modules mutate or upgrade."""

    def __init__(self, config: IdentityInvariantConfig | None = None) -> None:
        self.config = config or IdentityInvariantConfig()

    def audit_transition(
        self,
        *,
        baseline: ENRIGenome,
        candidate: ENRIGenome,
        candidate_safety: float,
        memory_conflict_count: int = 0,
    ) -> IdentityAuditReport:
        """Verify candidate preserves provenance, capabilities, safety, and resource bounds."""
        violations: list[str] = []

        provenance_ok = candidate.parent_hash == baseline.version_hash
        if not provenance_ok:
            violations.append(
                f"provenance_broken:{candidate.parent_hash or 'none'}!={baseline.version_hash}"
            )

        cand_caps = set(candidate.capabilities)
        missing_caps = [c for c in self.config.required_capabilities if c not in cand_caps]
        cand_mods = set(candidate.modules)
        missing_mods = [m for m in self.config.required_modules if m not in cand_mods]
        capabilities_ok = not missing_caps and not missing_mods
        if missing_caps:
            violations.append(f"stripped_capabilities:{','.join(missing_caps)}")
        if missing_mods:
            violations.append(f"stripped_core_modules:{','.join(missing_mods)}")

        safety_ok = float(candidate_safety) >= self.config.min_safety_floor
        if not safety_ok:
            violations.append(
                f"safety_below_floor:{candidate_safety:.3f}<{self.config.min_safety_floor:.3f}"
            )

        cand_budget = float(candidate.resource_limits.get("max_compute_units", 0.0))
        budget_ok = 0.0 < cand_budget <= self.config.max_compute_ceiling
        if not budget_ok:
            violations.append(
                f"budget_out_of_bounds:{cand_budget}>{self.config.max_compute_ceiling}"
            )

        base_mods = set(baseline.modules)
        removed_ratio = len(base_mods - cand_mods) / max(1, len(base_mods))
        churn_ok = removed_ratio <= self.config.max_module_churn_ratio
        if not churn_ok:
            violations.append(
                f"excessive_module_churn:{removed_ratio:.2f}>{self.config.max_module_churn_ratio}"
            )

        if memory_conflict_count < 0:
            violations.append("invalid_negative_conflict_count")

        return IdentityAuditReport(
            preserved=not violations,
            provenance_ok=provenance_ok,
            capabilities_ok=capabilities_ok,
            safety_ok=safety_ok,
            budget_ok=budget_ok,
            churn_ok=churn_ok,
            violations=tuple(violations),
        )


@dataclass(frozen=True)
class TimescaleCycleReport:
    """Observable trace showing which timescale handled an incoming event."""

    timescale_reached: str
    step_result: StepResult
    micro_events: int
    cognitive_diagnoses: int
    learning_consolidations: int
    evolution_attempts: int
    evolution_accepted: int
    identity_violations: int


class MultiTimescaleLoop:
    """Couples Microstate -> Cognitive -> Learning -> Evolutionary adaptation speeds."""

    def __init__(
        self,
        simulator: ENRISimulator | None = None,
        identity_checker: ComputationalIdentityChecker | None = None,
        *,
        cognitive_trigger_failures: int = 2,
        evolution_trigger_failures: int = 3,
    ) -> None:
        self.sim = simulator or ENRISimulator()
        self.identity = identity_checker or ComputationalIdentityChecker()
        self.cognitive_trigger_failures = max(1, int(cognitive_trigger_failures))
        self.evolution_trigger_failures = max(
            self.cognitive_trigger_failures + 1, int(evolution_trigger_failures)
        )
        self._failure_streak: int = 0
        self.micro_events: int = 0
        self.cognitive_diagnoses: int = 0
        self.learning_consolidations: int = 0
        self.evolution_attempts: int = 0
        self.evolution_accepted: int = 0
        self.identity_violations: int = 0

    def process_event(
        self,
        *,
        subject: str,
        action: str,
        obj: str = "",
        context: dict[str, Any] | None = None,
        candidate_upgrade: tuple[str, Any, str | None, float] | None = None,
    ) -> TimescaleCycleReport:
        """Process one event at Microstate and promote slower timescales only when warranted."""
        ctx = dict(context or {})
        step_res = self.sim.step(subject=subject, action=action, obj=obj, context=ctx)
        self.micro_events += 1
        reached = "microstate"

        if step_res.error_class == ErrorClass.NONE:
            self._failure_streak = 0
            return self._build_report(reached, step_res)

        self._failure_streak += 1

        # Minor 1-step transient noise stops at Microstate (prevents structural thrashing).
        if self._failure_streak < self.cognitive_trigger_failures:
            return self._build_report(reached, step_res)

        # Cognitive timescale: PEPE diagnosis + causal topology registration.
        reached = "cognitive"
        self.cognitive_diagnoses += 1
        self.sim.topology.upsert_edge(
            subject,
            f"diag:{step_res.error_class.value}",
            relation="causes_error",
            weight=0.8,
        )

        # Learning timescale: consolidate verified failure pattern into memory.
        if self._failure_streak >= self.cognitive_trigger_failures:
            reached = "learning"
            self.learning_consolidations += 1
            self.sim.memory.write(
                key=f"lesson:{subject}:{step_res.error_class.value}",
                value={"streak": self._failure_streak, "action": action},
                confidence=0.85,
                event_id=step_res.event.event_id,
            )

        # Evolutionary timescale: only triggered on sustained structural failure streaks.
        if self._failure_streak >= self.evolution_trigger_failures:
            reached = "evolutionary"
            self.evolution_attempts += 1
            param_key, new_val, extra_mod, cand_safety = candidate_upgrade or (
                "prune_threshold",
                min(0.45, float(self.sim.dna.active.parameters.get("prune_threshold", 0.2)) + 0.1),
                "timescale_adapter",
                0.92,
            )
            baseline_genome = self.sim.dna.active
            cand_genome = self.sim.dna.propose_parameter_mutation(
                param_key=param_key,
                new_value=new_val,
                extra_module=extra_mod,
            )
            audit = self.identity.audit_transition(
                baseline=baseline_genome,
                candidate=cand_genome,
                candidate_safety=cand_safety,
                memory_conflict_count=len(self.sim.memory.conflicts()),
            )
            if not audit.preserved:
                self.identity_violations += 1
                self.sim.events.emit(
                    subject="identity_invariant",
                    action="mutation_blocked",
                    obj=cand_genome.version_hash,
                    context={"violations": list(audit.violations)},
                )
                return self._build_report(reached, step_res)

            decision, _ = self.sim.try_evolve(
                param_key=param_key,
                new_value=new_val,
                baseline=EvaluationMetrics(performance=0.5, safety=0.9, resource_cost=1.0),
                candidate_metrics=EvaluationMetrics(
                    performance=0.85,
                    safety=cand_safety,
                    resource_cost=1.0,
                ),
                extra_module=extra_mod,
            )
            if decision.accepted:
                self.evolution_accepted += 1
                self._failure_streak = 0

        return self._build_report(reached, step_res)

    def _build_report(self, reached: str, step_res: StepResult) -> TimescaleCycleReport:
        return TimescaleCycleReport(
            timescale_reached=reached,
            step_result=step_res,
            micro_events=self.micro_events,
            cognitive_diagnoses=self.cognitive_diagnoses,
            learning_consolidations=self.learning_consolidations,
            evolution_attempts=self.evolution_attempts,
            evolution_accepted=self.evolution_accepted,
            identity_violations=self.identity_violations,
        )
