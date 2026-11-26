"""Bridge connecting ENRI Core v0.1 to Saleha's real cognitive substrates.

Connects:
- HDCMemoryStore for associative pattern storage and O(1) recall
- CellularSheafLaplacianEngine for topological dissonance / obstruction checks
- CausalInterventionalDebugger for Pearl do-calculus root-cause verification
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.enri.enri_simulator import ENRISimulator, StepResult
from saleha.core.enri.recursive_evaluator import ErrorClass
from saleha.core.memory.hdc_memory import HDCMemoryStore
from saleha.core.research.sheaf_laplacian_engine import CellularSheafLaplacianEngine
from saleha.core.verification.causal_debugger import (
    CausalDiagnosis,
    CausalInterventionalDebugger,
)


@dataclass(frozen=True)
class SubstrateStepReport:
    """Combined ENRI simulator step + real substrate diagnostics."""

    step: StepResult
    causal_diagnosis: Optional[CausalDiagnosis]
    hdc_recall: Optional[Dict[str, Any]]
    sheaf_dirichlet_energy: float
    sheaf_obstructions: Tuple[Tuple[str, str, float], ...]


class ENRISubstrateBridge:
    """Wires ENRISimulator to HDC memory, Sheaf Laplacian, and Causal Debugger."""

    def __init__(
        self,
        simulator: Optional[ENRISimulator] = None,
        hdc_path: Optional[Path] = None,
    ) -> None:
        self.simulator = simulator or ENRISimulator()
        self.hdc = HDCMemoryStore(storage_path=hdc_path) if hdc_path else HDCMemoryStore()
        self.causal = CausalInterventionalDebugger()

    def process_diagnostic_event(
        self,
        subject: str,
        action: str,
        obj: str = "",
        context: Optional[Dict[str, Any]] = None,
        compute_cost: float = 1.0,
        node_beliefs: Optional[Dict[str, List[float]]] = None,
    ) -> SubstrateStepReport:
        """Run an ENRI step and enrich it with causal, HDC, and sheaf checks."""
        ctx = dict(context) if context is not None else {}
        step = self.simulator.step(
            subject=subject,
            action=action,
            obj=obj,
            context=ctx,
            compute_cost=compute_cost,
        )

        diagnosis: Optional[CausalDiagnosis] = None
        if "boolean_expr" in ctx and "failing_state" in ctx:
            diagnosis = self.causal.diagnose_expression_failure(
                boolean_expr=str(ctx["boolean_expr"]),
                failing_state=dict(ctx["failing_state"]),
                custom_lattices=ctx.get("custom_lattices"),
            )
            if diagnosis.is_causally_proven and step.error_class != ErrorClass.NONE:
                step = StepResult(
                    event=step.event,
                    conflict=step.conflict,
                    error_class=ErrorClass.CAUSAL_ERROR,
                    topology_metrics=step.topology_metrics,
                    compute_used=step.compute_used,
                    active_genome_hash=step.active_genome_hash,
                )

        hdc_match: Optional[Dict[str, Any]] = None
        signature = str(ctx.get("bug_signature", "")).strip()
        if signature:
            matches = self.hdc.query_memory(signature, top_k=1)
            if matches:
                score, record = matches[0]
                hdc_match = {"score": float(score), **record}
            elif "fix_pattern" in ctx:
                self.hdc.store_pattern(signature, str(ctx["fix_pattern"]))

        energy, obstructions = self.evaluate_topology_sheaf(node_beliefs or {})
        return SubstrateStepReport(
            step=step,
            causal_diagnosis=diagnosis,
            hdc_recall=hdc_match,
            sheaf_dirichlet_energy=energy,
            sheaf_obstructions=obstructions,
        )

    def evaluate_topology_sheaf(
        self,
        node_beliefs: Dict[str, List[float]],
        dim: int = 2,
    ) -> Tuple[float, Tuple[Tuple[str, str, float], ...]]:
        """Measure Sheaf Dirichlet energy and obstructions over the current topology."""
        snap = self.simulator.topology.snapshot()
        nodes = snap.get("nodes", [])
        edges = snap.get("edges", [])
        if not isinstance(nodes, list) or not isinstance(edges, list) or not edges:
            return 0.0, ()

        sheaf = CellularSheafLaplacianEngine(default_dim=dim)
        for node in nodes:
            sheaf.add_agent(str(node), dim=dim)
        for edge in edges:
            if isinstance(edge, dict):
                sheaf.add_sheaf_edge(str(edge["source"]), str(edge["target"]), edge_dim=dim)

        energy = sheaf.compute_dirichlet_energy(node_beliefs)
        obstructions = tuple(sheaf.detect_obstructions(node_beliefs))
        return energy, obstructions
