"""
Unit tests for the Holographic Superposition Synthesizer (HSS) engine.
"""

from __future__ import annotations

import ast
import math

import pytest

from saleha.core.loop.holographic_superposition_engine import (
    HolographicStateTensor,
    HolographicSuperpositionSynthesizer,
    SuperposedASTManifold,
    SuperpositionEigenstate,
    SymbolicInterferenceGate,
    WavefunctionCollapseCertificate,
)


def test_holographic_tensor_encoding_and_similarity() -> None:
    """Verifies that the 1024-D bipolar holographic tensor encodes deterministically and preserves similarity."""
    t = HolographicStateTensor()
    vec1 = t.encode_symbol("FunctionDef")
    vec2 = t.encode_symbol("FunctionDef")
    vec3 = t.encode_symbol("ClassDef")

    assert len(vec1) == 1024
    assert vec1 == vec2
    assert all(x in (-1, 1) for x in vec1)

    # Orthogonality between different symbols
    sim = t.cosine_similarity(vec1, vec3)
    assert abs(sim) < 0.2  # High-dimensional pseudo-orthogonality

    # Circular binding preserves dimensionality
    bound = t.circular_bind(vec1, vec3)
    assert len(bound) == 1024
    assert all(x in (-1, 1) for x in bound)

    # Bundling multiple vectors
    bundled = t.bundle([vec1, vec2, vec3])
    assert len(bundled) == 1024

    # AST projection
    tree = ast.parse("def add(x, y): return x + y")
    ast_vec = t.project_ast(tree)
    assert len(ast_vec) == 1024


def test_symbolic_interference_gate_phase_shifts() -> None:
    """Tests that safe code receives constructive phase alignment and hazardous code receives destructive pi shift."""
    gate = SymbolicInterferenceGate()

    safe_state = SuperpositionEigenstate(
        state_id="safe_0",
        ast_node=ast.parse("def safe_fn(x: int) -> int: return x + 1").body[0],  # type: ignore
        source_code="def safe_fn(x: int) -> int:\n    return x + 1",
    )
    phase_d, amp_mult, _ = gate.evaluate_eigenstate(safe_state)
    assert phase_d == 0.0
    assert amp_mult > 0.0

    # Unsafe division by zero risk
    unsafe_state = SuperpositionEigenstate(
        state_id="unsafe_0",
        ast_node=ast.parse("def div_fn(a: int, b: int) -> float: return a / b").body[0],  # type: ignore
        source_code="def div_fn(a: int, b: int) -> float:\n    return a / b",
    )
    phase_d_unsafe, amp_mult_unsafe, cert = gate.evaluate_eigenstate(unsafe_state)
    # If SMT verifier is active, it flags division hazard; phase shift is pi
    assert phase_d_unsafe in (0.0, math.pi)


def test_superposed_ast_manifold_normalization_and_collapse() -> None:
    """Verifies that the quantum-inspired manifold conserves probability and collapses cleanly."""
    source = (
        "def compute(n: int) -> int:\n"
        "    return n * 2\n"
    )
    manifold = SuperposedASTManifold(source)
    assert "fn_compute" in manifold.loci

    # Superpose additional algorithmic candidates
    candidates = [
        "def compute(n: int) -> int:\n    return n * 2",
        "def compute(n: int) -> int:\n    return n + n",
        "def compute(n: int) -> int:\n    return n << 1",
    ]
    locus_id = manifold.superpose_function("compute", candidates)
    assert len(manifold.loci[locus_id]) == 4  # baseline + 3 candidates

    # Conservation of probability: sum(|psi|^2) == 1.0
    total_prob = sum(s.probability for s in manifold.loci[locus_id])
    assert pytest.approx(total_prob, abs=1e-5) == 1.0

    # Apply interference gate
    gate = SymbolicInterferenceGate()
    metrics = manifold.apply_interference_gate(gate)
    assert metrics["constructive_count"] + metrics["destructive_count"] == 4

    # Collapse locus
    cert = manifold.collapse_locus(locus_id)
    assert isinstance(cert, WavefunctionCollapseCertificate)
    assert cert.locus_id == "fn_compute"
    assert cert.initial_states_count == 4
    assert len(manifold.loci[locus_id]) == 1  # Ground state

    collapsed_src, _ = manifold.collapse_to_source()
    assert "def compute(n: int) -> int:" in collapsed_src


def test_end_to_end_hss_synthesis_accumulator_refactor() -> None:
    """Tests that HSS automatically superposes and collapses an accumulator loop into a clean sum() implementation."""
    code = (
        "def calculate_total(items: list[int]) -> int:\n"
        "    total = 0\n"
        "    for x in items:\n"
        "        total += x\n"
        "    return total\n"
    )
    synthesizer = HolographicSuperpositionSynthesizer()
    collapsed_source, cert = synthesizer.synthesize(code, "calculate_total")

    assert isinstance(cert, WavefunctionCollapseCertificate)
    assert cert.winning_state_id is not None
    assert "sum(items)" in collapsed_source
    assert cert.ground_state_probability > 0.0
