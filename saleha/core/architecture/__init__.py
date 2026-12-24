"""Saleha master architecture register (architecture reconciliation layer).

This package holds the machine-readable register that reconciles Saleha's
decision history, legacy components, unified architecture layers, AIEP-X
research ideas, harness engineering disciplines, and verification invariants.
"""

from saleha.core.architecture.register import (
    AIEPXIdea,
    ArchitectureComponent,
    ArchitectureEvidence,
    ArchitectureGap,
    ArchitectureLayer,
    ArchitecturalDecision,
    DecisionStatus,
    GapStatus,
    InvariantCheck,
    MasterArchitectureRegister,
    RegisterVerification,
    SubHarness,
    build_default_architecture_register,
    render_markdown,
)

__all__ = [
    "AIEPXIdea",
    "ArchitectureComponent",
    "ArchitectureEvidence",
    "ArchitectureGap",
    "ArchitectureLayer",
    "ArchitecturalDecision",
    "DecisionStatus",
    "GapStatus",
    "InvariantCheck",
    "MasterArchitectureRegister",
    "RegisterVerification",
    "SubHarness",
    "build_default_architecture_register",
    "render_markdown",
]
