"""Unit tests for Autonomous M2M Economy and x402 Micropayment Protocol."""

import pytest
from saleha.core.a2a import (
    M2MBudgetGovernor,
    X402PaymentChallenge,
    X402PaymentReceipt,
    X402SettlementEngine,
)


def test_x402_challenge_issuance_and_header_formatting() -> None:
    engine = X402SettlementEngine(server_secret="server-settlement-secret-402")

    challenge = engine.issue_challenge(
        resource_url="https://agent.partner.internal/v1/analyze",
        amount_usd=0.004,
    )
    assert challenge.amount_atomic == "4000"
    assert challenge.amount_usd == 0.004
    assert challenge.network == "eip155:8453"

    hdr = challenge.to_header()
    assert 'X402 scheme="exact"' in hdr
    assert 'amount="4000"' in hdr
    assert f'nonce="{challenge.nonce}"' in hdr


def test_x402_settlement_and_signature_verification() -> None:
    engine = X402SettlementEngine(server_secret="server-settlement-secret-402")
    challenge = engine.issue_challenge("https://agent.partner.internal/v1/analyze", amount_usd=0.004)

    payer_key = "buyer-agent-private-ecdsa-sim"
    receipt = engine.settle_challenge(
        payer_id="agent_client_007",
        payer_private_key=payer_key,
        challenge=challenge,
        task_id="task_audit_42",
    )

    assert receipt.payer == "agent_client_007"
    assert receipt.amount_atomic == "4000"
    assert receipt.nonce == challenge.nonce
    assert receipt.signature != ""

    # Legitimate verification passes
    is_valid = engine.verify_receipt(receipt, challenge, payer_public_or_shared_key=payer_key)
    assert is_valid is True

    # Replay attack prevention (nonce reuse fails)
    replay_valid = engine.verify_receipt(receipt, challenge, payer_public_or_shared_key=payer_key)
    assert replay_valid is False

    # Tampered signature fails
    challenge2 = engine.issue_challenge("https://agent.partner.internal/v1/analyze", amount_usd=0.004)
    tampered_receipt = X402PaymentReceipt(
        voucher_id=receipt.voucher_id,
        payer=receipt.payer,
        pay_to=receipt.pay_to,
        amount_atomic=receipt.amount_atomic,
        amount_usd=receipt.amount_usd,
        nonce=challenge2.nonce,
        timestamp=receipt.timestamp,
        signature="invalid_tampered_sig",
    )
    assert engine.verify_receipt(tampered_receipt, challenge2, payer_public_or_shared_key=payer_key) is False


def test_m2m_budget_governor_enforcement() -> None:
    engine = X402SettlementEngine(server_secret="server-settlement-secret-402")
    engine.budget_governor.max_per_task_usd = 0.010  # 1 cent max per task

    challenge1 = engine.issue_challenge("url", amount_usd=0.004)
    challenge2 = engine.issue_challenge("url", amount_usd=0.004)
    challenge3 = engine.issue_challenge("url", amount_usd=0.004)  # Will exceed 0.010 total (0.012)

    payer_key = "buyer-key"
    engine.settle_challenge("client", payer_key, challenge1, task_id="task_budget_test")
    engine.settle_challenge("client", payer_key, challenge2, task_id="task_budget_test")

    with pytest.raises(PermissionError, match="M2M Budget Exceeded"):
        engine.settle_challenge("client", payer_key, challenge3, task_id="task_budget_test")
