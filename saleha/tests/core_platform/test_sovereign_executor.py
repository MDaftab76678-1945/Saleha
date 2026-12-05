"""
Unit tests for Saleha Sovereign Rust Executor bridge (saleha/core/platform/sovereign_executor.py).
"""

from __future__ import annotations

import os
from unittest.mock import patch

from saleha.core.platform.sovereign_executor import (
    SovereignExecutionResult,
    find_sovereign_executor,
    is_sovereign_executor_available,
    run_sovereign_executor,
)


def test_sovereign_executor_binary_discovery() -> None:
    """Verify that find_sovereign_executor locates the compiled Rust binary."""
    bin_path = find_sovereign_executor()
    assert bin_path is not None, "saleha-executor binary must be discovered in target/release or debug"
    assert os.path.isfile(bin_path), f"Binary path {bin_path} must exist on disk"
    assert is_sovereign_executor_available() is True


def test_sovereign_executor_live_execution() -> None:
    """Verify real subprocess execution of saleha-executor with live telemetry parsing."""
    result: SovereignExecutionResult = run_sovereign_executor(
        task="Test sovereign verification",
        agent_did="did:nexus:pqc-agent-omega-01",
        tier="enterprise",
        timeout=30.0,
    )

    assert result.success is True
    assert result.agent_did == "did:nexus:pqc-agent-omega-01"
    assert result.tier == "enterprise"
    assert result.pqc_verified is True
    assert result.tee_signed is True
    assert result.guardrails_passed == 12
    assert result.circuit_breaker_status == "CLOSED"
    assert result.audit_chain_intact is True
    assert result.zk_commitment is not None
    assert len(result.zk_commitment) > 0
    assert result.l1_micropayment_micros > 0
    assert len(result.events) >= 6
    assert result.raw_error is None


def test_sovereign_executor_missing_binary_fallback() -> None:
    """Verify graceful failure reporting when binary is unavailable."""
    with (
        patch.dict(os.environ, {"SALEHA_EXECUTOR_BIN": "/nonexistent/path/executor.exe"}),
        patch("saleha.core.platform.sovereign_executor.find_sovereign_executor", return_value=None),
    ):
            result = run_sovereign_executor()
            assert result.success is False
            assert result.pqc_verified is False
            assert result.audit_chain_intact is False
            assert result.raw_error is not None
            assert "not found" in result.raw_error

