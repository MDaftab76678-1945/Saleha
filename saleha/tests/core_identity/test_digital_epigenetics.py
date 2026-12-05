"""Ground-truth physical verification of Digital Epigenetics engine."""

from __future__ import annotations

from saleha.core.identity.digital_dna import DigitalDNA, default_sections
from saleha.core.identity.digital_epigenetics import (
    CONTEXT_DIMENSIONS,
    DEFAULT_GENE_CATALOG,
    EpigeneticController,
    _sigmoid,
)


def test_sigmoid_numerical_stability() -> None:
    """Assert sigmoid is strictly bounded in [0.0, 1.0] and handles extreme floats."""
    assert _sigmoid(0.0) == 0.5
    assert _sigmoid(100.0) == 1.0
    assert _sigmoid(-100.0) == 0.0
    assert 0.0 <= _sigmoid(2.5) <= 1.0
    assert 0.0 <= _sigmoid(-2.5) <= 1.0


def test_gene_catalog_invariants() -> None:
    """Assert gene catalog definitions contain required fields and categories."""
    controller = EpigeneticController()
    assert len(controller.catalog) == len(DEFAULT_GENE_CATALOG)

    valid_categories = {
        "architecture",
        "intelligence",
        "memory",
        "communication",
        "energy",
        "evolution",
    }
    for gene_id, gene in controller.catalog.items():
        assert gene_id.startswith("gene_")
        assert gene.category in valid_categories
        assert len(gene.weights) == len(CONTEXT_DIMENSIONS)
        assert 0.0 <= gene.min_expression <= gene.max_expression <= 1.0


def test_task_complexity_activation() -> None:
    """Assert high task complexity activates formal prover and MCTS genes."""
    controller = EpigeneticController()
    context = {
        "task_complexity": 1.0,
        "resource_pressure": 0.0,
        "error_frequency": 0.0,
        "security_criticality": 0.8,
        "latency_sensitivity": 0.0,
    }
    state = controller.compute_expression(context)

    # Formal SMT engine should be strongly expressed
    prover_expr = state.expression_levels["gene_intel_deep_formal_prover"]
    assert prover_expr > 0.70
    assert "gene_intel_deep_formal_prover" in state.active_genes

    # MCTS expansion should be activated
    mcts_expr = state.expression_levels["gene_intel_mcts_depth"]
    assert mcts_expr > 0.60
    assert "gene_intel_mcts_depth" in state.active_genes


def test_resource_pressure_attenuation() -> None:
    """Assert starved resources activate energy throttle and silence heavy parallel mesh."""
    controller = EpigeneticController()
    context = {
        "task_complexity": 0.1,
        "resource_pressure": 1.0,
        "error_frequency": 0.0,
        "security_criticality": 0.0,
        "latency_sensitivity": 0.0,
    }
    state = controller.compute_expression(context)

    # Energy throttle gene must be expressed
    throttle_expr = state.expression_levels["gene_energy_conservative_throttle"]
    assert throttle_expr > 0.50
    assert "gene_energy_conservative_throttle" in state.active_genes

    # Parallel mesh gene must be attenuated or silenced due to negative weight
    mesh_expr = state.expression_levels["gene_arch_parallel_mesh"]
    assert mesh_expr < 0.40


def test_error_frequency_triggers_hyper_mutation() -> None:
    """Assert repeated failures trigger adaptive hyper-mutation."""
    controller = EpigeneticController()
    context = {
        "task_complexity": 0.5,
        "resource_pressure": 0.0,
        "error_frequency": 1.0,
        "security_criticality": 0.5,
        "latency_sensitivity": 0.0,
    }
    state = controller.compute_expression(context)

    mutation_expr = state.expression_levels["gene_evo_hyper_mutation"]
    assert mutation_expr > 0.60
    assert "gene_evo_hyper_mutation" in state.active_genes


def test_manual_gene_silencing_lock() -> None:
    """Assert manual silencing overrides environmental stimulation."""
    controller = EpigeneticController()
    gene_to_silence = "gene_intel_deep_formal_prover"

    # Before silencing: activated under high complexity
    context = {"task_complexity": 1.0, "security_criticality": 1.0}
    state1 = controller.compute_expression(context)
    assert gene_to_silence in state1.active_genes

    # Silence the gene
    controller.silence_gene(gene_to_silence)
    state2 = controller.compute_expression(context)
    assert state2.expression_levels[gene_to_silence] == 0.0
    assert gene_to_silence in state2.silenced_genes
    assert gene_to_silence not in state2.active_genes

    # Unsilence the gene
    controller.unsilence_gene(gene_to_silence)
    state3 = controller.compute_expression(context)
    assert state3.expression_levels[gene_to_silence] > 0.70
    assert gene_to_silence in state3.active_genes


def test_modulate_dna_preserves_genome_identity() -> None:
    """Assert epigenetic modulation does not mutate the cryptographic DNA hash."""
    controller = EpigeneticController()
    dna = DigitalDNA(
        schema_version=1,
        genome_id="a" * 64,
        version=1,
        parent_id=None,
        created_at="2026-01-01T00:00:00Z",
        author="test",
        notes="immutable test genome",
        sections=default_sections(),
    )
    initial_genome_id = dna.genome_id
    initial_sections = dict(dna.sections)

    context = {"task_complexity": 0.9, "error_frequency": 0.8}
    phenotype, expr_state = controller.modulate_dna_phenotype(dna, context)

    # 1. Genome ID strictly unchanged
    assert dna.genome_id == initial_genome_id

    # 2. Phenotype has modulated parameters applied
    assert "intelligence" in phenotype
    assert phenotype["intelligence"]["formal_smt"] == expr_state.effective_parameters["intelligence.formal_smt"]

    # 3. Epigenetic audit metadata is included
    assert phenotype["_epigenetics"]["source_genome_id"] == initial_genome_id
    assert phenotype["_epigenetics"]["active_genes_count"] == len(expr_state.active_genes)


def test_prompt_header_clean_formatting() -> None:
    """Assert prompt header contains expected text without cp1252 breaking characters."""
    controller = EpigeneticController()
    state = controller.compute_expression({"task_complexity": 1.0})
    header = controller.format_epigenetic_prompt_header(state)

    assert "[EPIGENETIC RUNTIME MODULATION]" in header
    assert "Active Genes:" in header
    assert "Silenced Genes:" in header
    # Ensure it encodes cleanly to cp1252
    header.encode("cp1252")
