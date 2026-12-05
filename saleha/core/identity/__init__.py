"""Saleha identity: a versioned Digital DNA and an isolated Digital Twin.

The DNA is pure, content-addressed data describing who Saleha is (rules,
persona, model policy, tool policy, memory policy, governance). The twin is a
sandboxed replica that runs a check under a candidate DNA before anything is
promoted. Neither layer claims a result it did not measure.
"""

from saleha.core.identity.context import (
    CURRENT_DNA_ERROR,
    CURRENT_GENOME_ID,
    reset_identity_context,
)
from saleha.core.identity.digital_dna import (
    DNAChainReport,
    DNAError,
    DNAIndexEntry,
    DNAIntegrityError,
    DNAStore,
    DNAStoreError,
    DEFAULT_STORE_ROOT,
    DigitalDNA,
    REQUIRED_SECTIONS,
    SCHEMA_VERSION,
    default_saleha_dna,
    default_sections,
)
from saleha.core.identity.digital_epigenetics import (
    DEFAULT_GENE_CATALOG,
    EpigeneticController,
    EpigeneticExpressionState,
    GeneDefinition,
)
from saleha.core.identity.digital_immune_system import (
    Antibody,
    DigitalImmuneSystem,
    ScanReport,
    ThreatSeverity,
    ThreatSignature,
)
from saleha.core.identity.digital_twin import (
    DigitalTwinRunner,
    TwinCheck,
    TwinComparison,
    TwinObservation,
)
from saleha.core.identity.evolution import EvolutionResult, SelfEvolutionEngine
from saleha.core.identity.runtime import (
    DEFAULT_DNA_CHARS,
    dna_prompt_section,
    load_active_dna,
    render_dna_block,
)

__all__ = [
    "DNAChainReport",
    "DNAError",
    "DNAIntegrityError",
    "DNAIndexEntry",
    "DNAStore",
    "DNAStoreError",
    "DEFAULT_STORE_ROOT",
    "DigitalDNA",
    "REQUIRED_SECTIONS",
    "SCHEMA_VERSION",
    "default_saleha_dna",
    "default_sections",
    "DEFAULT_GENE_CATALOG",
    "EpigeneticController",
    "EpigeneticExpressionState",
    "GeneDefinition",
    "DigitalImmuneSystem",
    "ThreatSeverity",
    "ThreatSignature",
    "ScanReport",
    "Antibody",
    "DigitalTwinRunner",
    "TwinCheck",
    "TwinComparison",
    "TwinObservation",
    "DEFAULT_DNA_CHARS",
    "dna_prompt_section",
    "load_active_dna",
    "render_dna_block",
    "EvolutionResult",
    "SelfEvolutionEngine",
    "CURRENT_DNA_ERROR",
    "CURRENT_GENOME_ID",
    "reset_identity_context",
]
