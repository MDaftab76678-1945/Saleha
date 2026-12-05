"""Saleha Core: Digital Epigenetics -- Dynamic runtime gene activation and silencing.

Provides runtime modulation of Digital DNA capabilities without altering the underlying
cryptographically hashed genome (SHA-256). The immutable DNA sequence remains identical,
while epigenetic factors dynamically express, attenuate, or silence features based on
environmental stressors, task domains, memory pressure, and safety levels.

Mathematical formulation:
    e_i(t) = sigma(w_i^T x_t + b_i)
where:
    x_t is the normalized environmental context vector,
    w_i is the sensitivity weight vector for gene i,
    b_i is the basal transcription bias for gene i,
    sigma(z) is the numerically stable logistic sigmoid yielding e_i in [0.0, 1.0].
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from saleha.core.identity.digital_dna import DigitalDNA


def _sigmoid(z: float) -> float:
    """Numerically stable logistic sigmoid bounded in [0.0, 1.0]."""
    if z >= 35.0:
        return 1.0
    if z <= -35.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# Standard environmental context dimensions
CONTEXT_DIMENSIONS: Tuple[str, ...] = (
    "task_complexity",       # 0.0 (trivial) to 1.0 (extreme reasoning)
    "resource_pressure",     # 0.0 (abundant memory/CPU) to 1.0 (starved)
    "error_frequency",       # 0.0 (clean passes) to 1.0 (repeated failures)
    "security_criticality",  # 0.0 (unrestricted sandbox) to 1.0 (strict sovereign)
    "latency_sensitivity",   # 0.0 (offline batch) to 1.0 (hard real-time)
)


@dataclass(frozen=True)
class GeneDefinition:
    """Definition of a single functional epigenetic gene."""

    gene_id: str
    category: str  # "architecture", "intelligence", "memory", "communication", "energy", "evolution"
    name: str
    description: str
    target_path: str  # Dot-separated path into DNA sections, e.g. "models.exploration_temperature"
    weights: Tuple[float, ...]  # Sensitivity to CONTEXT_DIMENSIONS
    bias: float
    min_expression: float = 0.0
    max_expression: float = 1.0


# Canonical gene repertoire matching Saleha's operational spectrum
DEFAULT_GENE_CATALOG: Tuple[GeneDefinition, ...] = (
    GeneDefinition(
        gene_id="gene_arch_parallel_mesh",
        category="architecture",
        name="Parallel Mesh Coordination",
        description="Enables concurrent multi-agent swarm processing over serial execution.",
        target_path="architecture.topology",
        weights=(0.8, -0.6, 0.3, -0.2, 0.7),
        bias=0.0,
    ),
    GeneDefinition(
        gene_id="gene_intel_deep_formal_prover",
        category="intelligence",
        name="Formal SMT Verification Engine",
        description="Activates Z3 theorem proving and mathematical contract validation.",
        target_path="intelligence.formal_smt",
        weights=(0.9, -0.3, 0.5, 0.8, -0.5),
        bias=-0.2,
    ),
    GeneDefinition(
        gene_id="gene_intel_mcts_depth",
        category="intelligence",
        name="MCTS Tree Search Expansion",
        description="Deepens Monte Carlo Tree Search rollouts for complex problem spaces.",
        target_path="intelligence.mcts_budget",
        weights=(0.9, -0.7, 0.2, 0.4, -0.6),
        bias=-0.1,
    ),
    GeneDefinition(
        gene_id="gene_mem_crdt_sync",
        category="memory",
        name="Bare-Metal CRDT State Synchronization",
        description="Synchronizes state vectors across concurrent agents without locks.",
        target_path="memory.crdt_sync",
        weights=(0.4, -0.2, 0.3, 0.6, 0.5),
        bias=0.1,
    ),
    GeneDefinition(
        gene_id="gene_mem_hdc_associative",
        category="memory",
        name="Hyperdimensional Associative Recall",
        description="Activates 10,000-dimensional binary hypervector memory lookup.",
        target_path="memory.hdc_enabled",
        weights=(0.6, -0.4, 0.1, 0.3, 0.6),
        bias=0.2,
    ),
    GeneDefinition(
        gene_id="gene_comm_bft_strictness",
        category="communication",
        name="Byzantine Fault Tolerant Voting Gate",
        description="Requires 2/3 + 1 supermajority quorum across heterogeneous models.",
        target_path="governance.bft_quorum",
        weights=(0.7, -0.3, 0.8, 0.9, -0.4),
        bias=-0.3,
    ),
    GeneDefinition(
        gene_id="gene_energy_conservative_throttle",
        category="energy",
        name="Low-Power Computational Throttling",
        description="Throttles token generation and disables speculative exploration under load.",
        target_path="runtime.energy_throttle",
        weights=(-0.4, 0.9, -0.2, 0.1, -0.5),
        bias=-0.5,
    ),
    GeneDefinition(
        gene_id="gene_evo_hyper_mutation",
        category="evolution",
        name="Adaptive Hyper-Mutation Trigger",
        description="Elevates AST mutation temperature when trapped in cyclic error states.",
        target_path="evolution.mutation_rate",
        weights=(0.3, -0.2, 0.9, -0.3, -0.2),
        bias=-0.4,
    ),
)


@dataclass
class EpigeneticExpressionState:
    """Current expressed phenotype generated from epigenetic computation."""

    timestamp: str
    context_vector: Dict[str, float]
    expression_levels: Dict[str, float]  # gene_id -> float in [0.0, 1.0]
    silenced_genes: List[str]
    active_genes: List[str]
    effective_parameters: Dict[str, Any]


class EpigeneticController:
    """
    Controls dynamic epigenetic expression of Saleha's functional genes.

    Maintains complete decoupling between immutable DigitalDNA (genotype) and
    runtime execution parameters (phenotype).
    """

    def __init__(
        self,
        gene_catalog: Optional[Sequence[GeneDefinition]] = None,
        activation_threshold: float = 0.5,
        silencing_threshold: float = 0.2,
    ) -> None:
        self.catalog: Dict[str, GeneDefinition] = {
            g.gene_id: g for g in (gene_catalog if gene_catalog is not None else DEFAULT_GENE_CATALOG)
        }
        self.activation_threshold = activation_threshold
        self.silencing_threshold = silencing_threshold
        self._manual_silenced: Dict[str, bool] = {}
        self._history: List[EpigeneticExpressionState] = []

    def silence_gene(self, gene_id: str) -> None:
        """Manually force-silence a specific gene."""
        if gene_id not in self.catalog:
            raise KeyError(f"Gene '{gene_id}' does not exist in catalog")
        self._manual_silenced[gene_id] = True

    def unsilence_gene(self, gene_id: str) -> None:
        """Remove manual silence lock from a gene."""
        self._manual_silenced.pop(gene_id, None)

    def compute_expression(
        self,
        context: Mapping[str, float],
    ) -> EpigeneticExpressionState:
        """
        Compute epigenetic expression vector e_i(t) = sigma(w_i^T x_t + b_i).
        """
        # Vectorize context according to CONTEXT_DIMENSIONS
        x_vec: List[float] = [
            float(context.get(dim, 0.0)) for dim in CONTEXT_DIMENSIONS
        ]

        expression_levels: Dict[str, float] = {}
        silenced_list: List[str] = []
        active_list: List[str] = []
        effective_params: Dict[str, Any] = {}

        for gene_id, gene in self.catalog.items():
            if self._manual_silenced.get(gene_id, False):
                expr = 0.0
            else:
                # Dot product w_i^T x_t + b_i
                dot = sum(w * x for w, x in zip(gene.weights, x_vec, strict=True)) + gene.bias
                raw_expr = _sigmoid(dot)
                # Clamp within gene min/max bounds
                expr = max(gene.min_expression, min(gene.max_expression, raw_expr))

            expression_levels[gene_id] = round(expr, 4)

            if expr <= self.silencing_threshold:
                silenced_list.append(gene_id)
            elif expr >= self.activation_threshold:
                active_list.append(gene_id)

            effective_params[gene.target_path] = round(expr, 4)

        state = EpigeneticExpressionState(
            timestamp=_utc_now(),
            context_vector={dim: val for dim, val in zip(CONTEXT_DIMENSIONS, x_vec, strict=True)},
            expression_levels=expression_levels,
            silenced_genes=sorted(silenced_list),
            active_genes=sorted(active_list),
            effective_parameters=effective_params,
        )

        self._history.append(state)
        return state

    def modulate_dna_phenotype(
        self,
        dna: DigitalDNA,
        context: Mapping[str, float],
    ) -> Tuple[Dict[str, Any], EpigeneticExpressionState]:
        """
        Applies epigenetic modulation to generate an effective runtime configuration
        from an immutable DigitalDNA instance.

        The DNA's genome_id and sha256 checksum are NOT modified.
        """
        expression_state = self.compute_expression(context)
        phenotype_sections: Dict[str, Any] = copy.deepcopy(dict(dna.sections))

        # Modulate sections based on expressed genes
        for path, expr_val in expression_state.effective_parameters.items():
            parts = path.split(".")
            target_dict = phenotype_sections
            for part in parts[:-1]:
                if part not in target_dict or not isinstance(target_dict[part], dict):
                    target_dict[part] = {}
                target_dict = target_dict[part]
            target_dict[parts[-1]] = expr_val

        # Add epigenetic tracking metadata
        phenotype_sections["_epigenetics"] = {
            "source_genome_id": dna.genome_id,
            "active_genes_count": len(expression_state.active_genes),
            "silenced_genes_count": len(expression_state.silenced_genes),
            "timestamp": expression_state.timestamp,
        }

        return phenotype_sections, expression_state

    def format_epigenetic_prompt_header(self, state: EpigeneticExpressionState) -> str:
        """
        Renders a concise, deterministic epigenetic state indicator for the LLM prompt.
        """
        lines = [
            "[EPIGENETIC RUNTIME MODULATION]",
            f"Active Genes: {', '.join(state.active_genes) if state.active_genes else 'none'}",
            f"Silenced Genes: {', '.join(state.silenced_genes) if state.silenced_genes else 'none'}",
        ]
        return "\n".join(lines)
