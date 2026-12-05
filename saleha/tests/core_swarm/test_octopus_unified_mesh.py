"""Tests for Saleha Core: 9-Brain Octopus Unified Mesh & GWT Attention System."""

from __future__ import annotations

from saleha.core.swarm.octopus_unified_mesh import (
    QUORUM_REQUIRED,
    ArmHypothesis,
    ArmRole,
    OctopusCentralMind,
    OctopusConsensusOutcome,
    RadialArmBrain,
)

# Ground truth for every arm. A missing key must make that arm abstain.
FULL_EVIDENCE = {
    "candidate_count": 1,
    "blast_radius": 0.15,
    "formal_verified": True,
    "memory_trace_ok": True,
    "kuramoto_r": 0.92,
    "realities_converged": 4,
    "vulnerabilities_detected": False,
    "rtl_synthesized": True,
}


def test_radial_arm_brain_hypotheses_generation() -> None:
    """Every arm forms a role-specific hypothesis when its evidence exists."""
    for role in ArmRole:
        arm = RadialArmBrain(role=role)
        hypothesis = arm.formulate_hypothesis(FULL_EVIDENCE)
        assert isinstance(hypothesis, ArmHypothesis)
        assert hypothesis.role == role
        assert 0.0 <= hypothesis.salience_score <= 1.0
        assert hypothesis.verdict in {"VOTE_ACCEPT", "VOTE_REJECT", "VOTE_ABSTAIN"}
        assert isinstance(hypothesis.symbolic_payload, dict)


def test_missing_evidence_makes_arm_abstain() -> None:
    """An arm with no measured key abstains instead of assuming success."""
    for role in ArmRole:
        hypothesis = RadialArmBrain(role=role).formulate_hypothesis({})
        assert hypothesis.verdict == "VOTE_ABSTAIN"
        assert hypothesis.salience_score == 0.0


def test_invalid_evidence_makes_arm_abstain() -> None:
    """Wrongly typed evidence is not coerced into a vote."""
    context = dict(FULL_EVIDENCE)
    context["formal_verified"] = "yes"
    context["kuramoto_r"] = float("nan")
    mind = OctopusCentralMind()
    formal = next(a for a in mind.arms if a.role == ArmRole.SMT_FORMAL_PROVER)
    kuramoto = next(a for a in mind.arms if a.role == ArmRole.AKORN_SYMBOL_BINDING)
    assert formal.formulate_hypothesis(context).verdict == "VOTE_ABSTAIN"
    assert kuramoto.formulate_hypothesis(context).verdict == "VOTE_ABSTAIN"


def test_empty_context_never_claims_consensus() -> None:
    """The old engine returned UNIFIED_CONSENSUS_REACHED for an empty context."""
    mind = OctopusCentralMind()
    outcome = mind.run_consensus_cycle({})
    assert isinstance(outcome, OctopusConsensusOutcome)
    assert outcome.central_decision == "INSUFFICIENT_EVIDENCE"
    assert outcome.quorum_met is False
    assert outcome.participating_arms == 0
    assert len(outcome.abstained_arms) == 8


def test_partial_evidence_below_quorum_is_insufficient() -> None:
    """Five measured arms out of eight cannot form the 6/8 quorum."""
    context = {
        "candidate_count": 1,
        "blast_radius": 0.1,
        "formal_verified": True,
        "realities_converged": 4,
        "vulnerabilities_detected": False,
    }
    outcome = OctopusCentralMind().run_consensus_cycle(context)
    assert outcome.central_decision == "INSUFFICIENT_EVIDENCE"
    assert outcome.participating_arms == 5
    assert outcome.quorum_met is False
    assert len(outcome.abstained_arms) == 3


def test_octopus_central_mind_consensus_cycle_pass() -> None:
    """All eight measured arms reach the BFT threshold."""
    mind = OctopusCentralMind()
    assert len(mind.arms) == 8

    context = dict(FULL_EVIDENCE)
    context["summary"] = "Valid multi-reality program synthesis"

    outcome = mind.run_consensus_cycle(context)
    assert isinstance(outcome, OctopusConsensusOutcome)
    assert outcome.central_decision == "UNIFIED_CONSENSUS_REACHED"
    assert outcome.bft_agreement_ratio >= (2.0 / 3.0)
    assert outcome.participating_arms == 8
    assert outcome.quorum_met is True
    assert outcome.quorum_required == QUORUM_REQUIRED
    assert outcome.winning_hypothesis is not None
    assert outcome.duration_ms >= 0.0
    assert "broadcast_hypotheses" in outcome.gwt_workspace_contents


def test_octopus_central_mind_consensus_cycle_rejection() -> None:
    """Adversarial evidence is rejected by the BFT quorum."""
    mind = OctopusCentralMind()

    adversarial_context = {
        "candidate_count": 1,
        "blast_radius": 0.9,
        "formal_verified": False,
        "memory_trace_ok": False,
        "kuramoto_r": 0.35,
        "realities_converged": 1,
        "vulnerabilities_detected": True,
        "rtl_synthesized": False,
        "summary": "Adversarial payload test",
    }

    outcome = mind.run_consensus_cycle(adversarial_context)
    assert isinstance(outcome, OctopusConsensusOutcome)
    assert outcome.central_decision in {"QUORUM_REJECTED", "SPLIT_BRAIN_BACKOFF"}
    assert outcome.bft_agreement_ratio < (2.0 / 3.0)


def test_cli_frontier_octopus_defaults_to_insufficient_evidence() -> None:
    """No flags means no measurements, so the CLI must abstain."""
    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "octopus"])
    assert result.exit_code == 0
    assert "9-Brain Octopus Radial Arm Hypotheses" in result.output
    assert "INSUFFICIENT_EVIDENCE" in result.output


def test_cli_frontier_octopus_json_with_measured_flags() -> None:
    """Passing all eight measurements can reach consensus; JSON reports it."""
    import json

    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "frontier", "octopus", "--json",
            "--candidate-count", "1",
            "--formal-verified",
            "--blast-radius", "0.1",
            "--kuramoto-r", "0.9",
            "--realities-converged", "4",
            "--no-vulnerabilities-detected",
            "--rtl-synthesized",
            "--memory-trace-ok",
        ],
    )
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["quorum_required"] == QUORUM_REQUIRED
    assert data["quorum_met"] is True
    assert data["participating_arms"] == 8
    assert data["central_decision"] == "UNIFIED_CONSENSUS_REACHED"
