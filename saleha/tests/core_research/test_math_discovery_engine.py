"""
Tests for AutonomousMathDiscoveryEngine (COSMIC-REA X Mathematical Self-Evolution).
"""

from __future__ import annotations

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.research.math_discovery_engine import (
    AutonomousMathDiscoveryEngine,
    ConjectureDomain,
    ConjectureSynthesizer,
    FormalConjecture,
    FormalSMTTheoremProver,
    NovelAlgebraicOperatorRegistry,
    ProofStatus,
)


def test_conjecture_synthesizer_domains() -> None:
    for domain in ConjectureDomain:
        conj = ConjectureSynthesizer.generate_conjecture(domain)
        assert conj.domain == domain
        assert len(conj.statement) > 10
        assert "forall" in conj.formal_equation.lower()
        assert len(conj.parameters_bounded) > 0


def test_formal_smt_prover_z3_proofs() -> None:
    prover = FormalSMTTheoremProver()

    # 1. Algebraic Commutativity
    conj_comm = ConjectureSynthesizer.generate_conjecture(ConjectureDomain.ALGEBRAIC_COMMUTATIVITY)
    thm_comm = prover.prove_conjecture(conj_comm)
    assert thm_comm.status == ProofStatus.PROVED
    assert thm_comm.formal_proof_verified is True
    assert "PROVEN INVARIANT" in thm_comm.theorem_law

    # 2. Lyapunov Stability
    conj_lyap = ConjectureSynthesizer.generate_conjecture(ConjectureDomain.LYAPUNOV_STABILITY)
    thm_lyap = prover.prove_conjecture(conj_lyap)
    assert thm_lyap.status == ProofStatus.PROVED
    assert thm_lyap.formal_proof_verified is True

    # 3. Bijective Reversibility
    conj_rev = ConjectureSynthesizer.generate_conjecture(ConjectureDomain.BIJECTIVE_REVERSIBILITY)
    thm_rev = prover.prove_conjecture(conj_rev)
    assert thm_rev.status == ProofStatus.PROVED
    assert thm_rev.formal_proof_verified is True

    # 4. Banach Contraction
    conj_banach = ConjectureSynthesizer.generate_conjecture(ConjectureDomain.BANACH_CONTRACTION)
    thm_banach = prover.prove_conjecture(conj_banach)
    assert thm_banach.status == ProofStatus.PROVED
    assert thm_banach.formal_proof_verified is True


def test_formal_smt_prover_refutes_flawed_conjecture() -> None:
    prover = FormalSMTTheoremProver()
    # A deliberately flawed mathematical conjecture: subtraction is commutative
    flawed_conj = FormalConjecture(
        conjecture_id="conj_flawed_test",
        domain=ConjectureDomain.ALGEBRAIC_COMMUTATIVITY,
        statement="Flawed conjecture claiming x - y == y - x",
        formal_equation="forall x, y: x - y == y - x",
        parameters_bounded={"x": (-10.0, 10.0), "y": (-10.0, 10.0)},
    )
    thm = prover.prove_conjecture(flawed_conj)
    assert thm.status == ProofStatus.COUNTEREXAMPLE_FOUND
    assert thm.formal_proof_verified is False
    assert thm.counterexample is not None


def test_novel_algebraic_operators() -> None:
    # Tropical addition: max(x, y)
    op_trop = NovelAlgebraicOperatorRegistry.get_tropical_max_plus_operator()
    assert op_trop.func(3.0, 7.0) == 7.0
    assert op_trop.func(-5.0, -10.0) == -5.0
    assert "Commutative" in op_trop.properties[0]

    # Lyapunov decay: alpha * x
    op_lyap = NovelAlgebraicOperatorRegistry.get_lyapunov_decay_operator()
    assert op_lyap.func(10.0, 0.5) == 5.0
    assert "Lyapunov-Stable" in op_lyap.properties[0]


def test_autonomous_math_discovery_campaign() -> None:
    engine = AutonomousMathDiscoveryEngine()
    report = engine.run_discovery_campaign()

    assert report.total_conjectures_generated == 4
    assert report.theorems_proved_count == 4
    assert report.theorems_refuted_count == 0
    assert len(report.synthesized_operators) == 2
    assert report.avg_proof_latency_ms >= 0.0


def test_cli_frontier_math_discover() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "math-discover", "-d", "algebraic_commutativity"])
    assert result.exit_code == 0
    assert "Autonomous Mathematical Research" in result.output
    assert "PROVED (SMT)" in result.output


def test_cli_frontier_math_discover_json() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "math-discover", "-d", "all", "--json"])
    assert result.exit_code == 0
    assert '"theorems_proved": 4' in result.output
    assert '"synthesized_operators"' in result.output

