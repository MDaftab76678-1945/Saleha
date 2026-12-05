"""
Saleha Core: Verification & Quality Subsystem (2026 Frontier Standard)

Provides AST syntactic & type safety, Test-Time Compute (TTC) search,
SAST security audits, formal SMT invariant proofs, and safety guard enforcement:
- QualityGuard / quality_guard (AST syntax, type annotation coverage, cyclomatic depth)
- TTCSolver / ttc_solver (Test-Time Compute multi-trajectory sampling & reranking)
- SecurityScanner / security_scanner (AST security & CWE SAST vulnerability scan)
- SafetyGuard / safety_guard (Prompt injection & destructive command interceptor)
- FormalSMTVerifier / formal_smt_verifier (Real AST Hoare logic & termination prover)
- Apex97Validator / apex_97_validator (Universal 8-domain 97%+ quality certification)
"""

from __future__ import annotations

from saleha.core.verification.apex_97_validator import (
    Apex97CertificationReport,
    Apex97Validator,
    apex_97_validator,
)
from saleha.core.verification.cegis_engine import (
    CEGISSynthesisResult,
    CEGISVerificationResult,
    cegis_synthesize_affine,
    verify_numeric_postcondition,
)
from saleha.core.verification.formal_smt_verifier import (
    FormalProofContract,
    FormalSMTVerifier,
    formal_smt_verifier,
)
from saleha.core.verification.quality_guard import (
    QualityGuard,
    QualityIssue,
    QualityReport,
    quality_guard,
)
from saleha.core.verification.safety_guard import (
    SafetyGuard,
    SafetyResult,
    safety_guard,
)
from saleha.core.verification.security_scanner import (
    SecurityScanner,
    security_scanner,
)
from saleha.core.verification.ttc_solver import (
    Trajectory,
    TTCResult,
    TTCSolver,
    ttc_solver,
)
from saleha.core.verification.non_autoregressive_synthesizer import (
    NonAutoregressiveSynthesizer,
    SynthesisResult,
    SynthesisSlot,
    synthesizer,
)
from saleha.core.verification.z3_policy_prover import (
    MathematicalProofCertificate,
    PolicyVerdict,
    Z3PolicyProver,
)
from saleha.core.verification.sovereign_chain_verifier import (
    ContractAuditReport,
    SovereignChainVerificationReport,
    SovereignChainVerifier,
    TLAPropertyReport,
)
from saleha.core.verification.mcts_cegis_engine import (
    CEGISCandidate,
    MCTSCEGISEngine,
    MCTSExecutionReport,
    MCTSNode,
)

__all__ = [
    "QualityGuard",
    "quality_guard",
    "QualityReport",
    "QualityIssue",
    "TTCSolver",
    "ttc_solver",
    "TTCResult",
    "Trajectory",
    "SecurityScanner",
    "security_scanner",
    "SafetyGuard",
    "safety_guard",
    "SafetyResult",
    "FormalSMTVerifier",
    "formal_smt_verifier",
    "FormalProofContract",
    "Apex97Validator",
    "apex_97_validator",
    "Apex97CertificationReport",
    "Z3PolicyProver",
    "PolicyVerdict",
    "MathematicalProofCertificate",
    "NonAutoregressiveSynthesizer",
    "synthesizer",
    "SynthesisResult",
    "SynthesisSlot",
    "SovereignChainVerifier",
    "ContractAuditReport",
    "TLAPropertyReport",
    "SovereignChainVerificationReport",
    "MCTSCEGISEngine",
    "MCTSExecutionReport",
    "MCTSNode",
    "CEGISCandidate",
    "CEGISVerificationResult",
    "CEGISSynthesisResult",
    "verify_numeric_postcondition",
    "cegis_synthesize_affine",
]
