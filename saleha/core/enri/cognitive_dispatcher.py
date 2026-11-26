"""General-purpose ENRI Cognitive Dispatcher.

Routes and executes diverse goals (deep research, architecture evolution,
distributed consensus, resource-adaptive routing, and causal diagnosis) through
ENRI's event-native substrate and Saleha's real execution engines.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from saleha.core.enri.enri_simulator import ENRISimulator
from saleha.core.enri.knowledge_engine import ENRIKnowledgeEngine
from saleha.core.enri.research_registry import ENRIResearchRegistry
from saleha.core.enri.resource_controller import ResourceBudget
from saleha.core.enri.substrate_bridge import ENRISubstrateBridge, SubstrateStepReport
from saleha.core.identity.digital_dna import DNAStore
from saleha.core.identity.digital_twin import TwinCheck
from saleha.core.identity.evolution import EvolutionResult, SelfEvolutionEngine
from saleha.core.platform.free_tier import FreeTierRouter, QuotaLedger, free_router
from saleha.core.research.deep_research_engine import DeepResearchEngine, DeepResearchReport
from saleha.core.swarm.octopus_unified_mesh import OctopusCentralMind, OctopusConsensusOutcome


@dataclass(frozen=True)
class DispatchOutcome:
    """Result of dispatching and executing a general goal through ENRI."""

    capability: str
    resource_tier: str
    step_report: SubstrateStepReport
    consensus: OctopusConsensusOutcome | None
    research_report: DeepResearchReport | None
    evolution_result: EvolutionResult | None
    free_tier_available: int
    recommendations: tuple[str, ...]


_CAPABILITY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("error_diagnosis", ("fix", "bug", "error", "crash", "fail", "trace", "debug")),
    ("architecture_design", ("architect", "design", "dna", "evolve", "schema", "refactor")),
    ("research_discovery", ("research", "hypothesis", "topology", "theory", "discover", "prove")),
    ("distributed_reasoning", ("consensus", "swarm", "octopus", "multi-agent", "debate")),
)


class ENRICognitiveDispatcher:
    """Multi-capability event-native dispatcher wired to Saleha's real engines."""

    def __init__(
        self,
        budget: ResourceBudget | None = None,
        hdc_path: Path | None = None,
        repo_root: Path | None = None,
        quota_ledger: QuotaLedger | None = None,
        model_family: str = "",
    ) -> None:
        self.simulator = ENRISimulator(budget=budget)
        self.bridge = ENRISubstrateBridge(
            simulator=self.simulator,
            hdc_path=hdc_path,
            model_family=model_family,
        )
        self.knowledge = ENRIKnowledgeEngine(
            hdc=self.bridge.hdc,
            topology=self.simulator.topology,
            resources=self.simulator.resources,
            repo_root=repo_root,
        )
        self.research_registry = ENRIResearchRegistry()
        self.octopus = OctopusCentralMind()
        self.repo_root = repo_root
        self.router: FreeTierRouter = free_router(ledger=quota_ledger)

    def classify_capability(self, goal: str) -> str:
        """Map a natural-language goal to an ENRI capability domain."""
        low = (goal or "").lower()
        for capability, keywords in _CAPABILITY_KEYWORDS:
            if any(kw in low for kw in keywords):
                return capability
        return "general_execution"

    def _free_available_count(self) -> int:
        """Count ready free-tier endpoints without making any network calls."""
        if not self.router.has_providers():
            return 0
        status = self.router.status()
        available = status.get("available", [])
        return len(available) if isinstance(available, list) else 0

    def select_resource_tier(
        self,
        estimated_cost: float,
        has_hdc_match: bool,
        free_available: int,
    ) -> str:
        """Choose the lowest-cost tier that satisfies current budget invariants."""
        if has_hdc_match:
            return "zero_token_hdc"
        remaining = self.simulator.resources.remaining_compute()
        if remaining < estimated_cost:
            return "blocked_budget"
        if remaining <= 20.0:
            return "local_small"
        if free_available > 0:
            return "cloud_free"
        return "local_small"

    def _maybe_run_research(
        self,
        capability: str,
        goal: str,
        ctx: dict[str, Any],
    ) -> DeepResearchReport | None:
        """Run grounded AST research when capability is research_discovery."""
        if capability != "research_discovery" or not ctx.get("execute_research", False):
            return None
        root = Path(ctx["repo_root"]) if "repo_root" in ctx else self.repo_root
        engine = DeepResearchEngine(repo_root=root)
        include_web = bool(ctx.get("include_web", False))
        if include_web and os.environ.get("SALEHA_LOCAL_ONLY", "").strip() == "1":
            include_web = False
        return engine.conduct_deep_research(
            goal,
            include_external=include_web,
            web_search_provider=ctx.get("web_search_provider") if include_web else None,
        )

    def _maybe_run_evolution(
        self,
        capability: str,
        ctx: dict[str, Any],
    ) -> EvolutionResult | None:
        """Run twin-gated Digital DNA evolution when patch and check are provided."""
        if capability != "architecture_design":
            return None
        required = ("dna_store_root", "dna_patch", "dna_workspace", "dna_check_cmd")
        if not all(k in ctx for k in required):
            return None
        store = DNAStore(Path(ctx["dna_store_root"]))
        engine = SelfEvolutionEngine(store=store)
        check = TwinCheck(
            command=tuple(ctx["dna_check_cmd"]),
            workspace=Path(ctx["dna_workspace"]),
            timeout_s=float(ctx.get("dna_timeout_seconds", 30.0)),
        )
        return engine.propose(
            changes=dict(ctx["dna_patch"]),
            check=check,
            notes=str(ctx.get("dna_reason", "enri_architecture_design")),
        )

    def dispatch(
        self,
        goal: str,
        context: dict[str, Any] | None = None,
        node_beliefs: dict[str, list[float]] | None = None,
        octopus_evidence: dict[str, Any] | None = None,
        compute_cost: float = 1.0,
    ) -> DispatchOutcome:
        """Process and execute any goal through ENRI and Saleha's real engines."""
        capability = self.classify_capability(goal)
        ctx = dict(context) if context is not None else {}
        ctx.setdefault("relation", capability)
        ctx.setdefault("memory_key", f"last_goal:{capability}")
        ctx.setdefault("memory_value", goal)

        report = self.bridge.process_diagnostic_event(
            subject="enri_dispatcher",
            action=f"dispatch_{capability}",
            obj=capability,
            context=ctx,
            compute_cost=compute_cost,
            node_beliefs=node_beliefs,
        )

        consensus: OctopusConsensusOutcome | None = None
        if capability == "distributed_reasoning" or octopus_evidence is not None:
            consensus = self.octopus.run_consensus_cycle(octopus_evidence or {})

        research_report = self._maybe_run_research(capability, goal, ctx)
        evolution_result = self._maybe_run_evolution(capability, ctx)

        free_avail = self._free_available_count()
        tier = self.select_resource_tier(
            estimated_cost=compute_cost,
            has_hdc_match=report.hdc_recall is not None,
            free_available=free_avail,
        )

        recs: list[str] = [f"capability={capability}", f"tier={tier}"]
        if report.causal_diagnosis is not None and report.causal_diagnosis.is_causally_proven:
            recs.append(f"causal_root={report.causal_diagnosis.root_cause_variable}")
        if report.sheaf_obstructions:
            recs.append(f"sheaf_obstructions={len(report.sheaf_obstructions)}")
        if consensus is not None:
            recs.append(f"octopus_decision={consensus.central_decision}")
        if research_report is not None:
            recs.append(f"research_verified={research_report.verified_claim_count}")
        if evolution_result is not None:
            recs.append(f"dna_promoted={evolution_result.promoted}")
        matched_engines = self.research_registry.match_for_goal(goal)
        if matched_engines:
            recs.append("research_engines=" + ",".join(s.key for s in matched_engines))

        return DispatchOutcome(
            capability=capability,
            resource_tier=tier,
            step_report=report,
            consensus=consensus,
            research_report=research_report,
            evolution_result=evolution_result,
            free_tier_available=free_avail,
            recommendations=tuple(recs),
        )
