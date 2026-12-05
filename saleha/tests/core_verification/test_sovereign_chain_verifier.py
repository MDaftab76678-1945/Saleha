"""
Unit tests for Saleha Sovereign Chain & Consensus Verifier (saleha/core/verification/sovereign_chain_verifier.py).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from saleha.core.verification.sovereign_chain_verifier import (
    ContractAuditReport,
    SovereignChainVerificationReport,
    SovereignChainVerifier,
    TLAPropertyReport,
)


def test_solidity_contract_audit_escrow_marketplace() -> None:
    """Verify formal state machine, fund conservation, and reentrancy invariants on EscrowMarketplace.sol."""
    verifier = SovereignChainVerifier()
    report: ContractAuditReport = verifier.audit_solidity_contract()

    assert report.is_compliant is True
    assert report.has_fund_conservation is True
    assert report.has_reentrancy_protection is True
    assert report.has_access_control is True
    assert report.state_machine_acyclic is True
    assert len(report.invariants_found) == 4
    assert len(report.violations) == 0


def test_solidity_contract_audit_detects_flaws() -> None:
    """Verify that a defective contract missing invariants fails compliance check."""
    verifier = SovereignChainVerifier()
    flawed_code = "contract Broken { function withdraw() external { msg.sender.call{value: 10}(''); } }"

    with tempfile.NamedTemporaryFile("w", suffix=".sol", delete=False) as f:
        f.write(flawed_code)
        temp_path = f.name

    try:
        report = verifier.audit_solidity_contract(temp_path)
        assert report.is_compliant is False
        assert report.has_fund_conservation is False
        assert len(report.violations) > 0
    finally:
        Path(temp_path).unlink(missing_ok=True)


def test_tla_consensus_verification_hotstuff() -> None:
    """Verify HotStuff BFT safety properties and Z3 SMT quorum intersection proof."""
    verifier = SovereignChainVerifier()
    report: TLAPropertyReport = verifier.verify_tla_consensus()

    assert report.is_compliant is True
    assert report.two_chain_safety_valid is True
    assert report.locked_qc_safety_valid is True
    assert report.quorum_intersection_proved is True
    assert report.smt_model_verified is True
    assert len(report.properties_checked) >= 2


def test_verify_all_sovereign_chains() -> None:
    """Verify end-to-end audit report for active on-chain and formal consensus artifacts."""
    verifier = SovereignChainVerifier()
    full_report: SovereignChainVerificationReport = verifier.verify_all()

    assert full_report.is_fully_verified is True
    assert full_report.contract_report is not None
    assert full_report.contract_report.is_compliant is True
    assert full_report.tla_report is not None
    assert full_report.tla_report.is_compliant is True
    assert "Contract: compliant=True" in full_report.summary
    assert "TLA+: compliant=True" in full_report.summary


def test_comments_cannot_satisfy_solidity_checks(tmp_path: Path) -> None:
    """A comment listing every invariant is not evidence that any exists."""
    contract = tmp_path / "CommentOnly.sol"
    contract.write_text(
        "// totalLockedFunds address(this).balance onlyRequester nonReentrant\n"
        "// enum TaskState modifier inState require(task.state ==\n"
        "contract CommentOnly { }\n",
        encoding="utf-8",
    )

    report = SovereignChainVerifier().audit_solidity_contract(str(contract))

    assert report.is_compliant is False
    assert report.has_fund_conservation is False
    assert report.has_reentrancy_protection is False
    assert report.has_access_control is False
    assert report.state_machine_acyclic is False
    assert report.invariants_found == []
    assert len(report.violations) == 4


def test_comments_cannot_satisfy_tla_structural_checks(tmp_path: Path) -> None:
    """TLA+ comment markers must not count as checked properties."""
    spec = tmp_path / "CommentOnly.tla"
    spec.write_text(
        "\\* TwoChainCommitted MaxByzantine LockedQCSafety hs_locked_qc\n"
        "---- MODULE CommentOnly ----\n"
        "====\n",
        encoding="utf-8",
    )

    report = SovereignChainVerifier().verify_tla_consensus(str(spec))

    assert report.two_chain_safety_valid is False
    assert report.locked_qc_safety_valid is False
    assert report.is_compliant is False
    assert report.properties_checked == []
    assert report.analysis_kind == "static_structural+z3_arithmetic"

