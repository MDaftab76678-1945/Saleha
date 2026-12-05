"""Unit tests for Zero-Trust Governance Gateway, OBO token attenuation, and interrupts."""

import pytest

from saleha.core.security import (
    HumanApprovalRequiredError,
    RiskLevel,
    ScopedOBOToken,
    ZeroTrustGateway,
)


@pytest.mark.asyncio
async def test_obo_token_issuance_and_verification() -> None:
    gateway = ZeroTrustGateway(secret_key="test-secret-salt-123")

    token = gateway.issue_obo_token(
        subject_agent_id="agent_worker_42",
        task_id="task_build_1",
        allowed_mcp_tools=["read_file", "run_linter"],
        ttl_seconds=60,
    )
    assert token.subject_agent_id == "agent_worker_42"
    assert token.task_id == "task_build_1"
    assert not token.is_expired()

    # Valid token verification
    gateway.verify_token(token)

    # Tampered token
    tampered_token = ScopedOBOToken(
        token_id=token.token_id,
        issuer=token.issuer,
        subject_agent_id="agent_malicious",
        task_id=token.task_id,
        allowed_mcp_tools=token.allowed_mcp_tools,
        expires_at=token.expires_at,
        signature=token.signature,
    )
    with pytest.raises(PermissionError, match="Invalid OBO Token signature"):
        gateway.verify_token(tampered_token)

    # Expired token
    expired_token = ScopedOBOToken(
        token_id=token.token_id,
        issuer=token.issuer,
        subject_agent_id=token.subject_agent_id,
        task_id=token.task_id,
        allowed_mcp_tools=token.allowed_mcp_tools,
        expires_at=100.0,
        signature=token.signature,
    )
    with pytest.raises(PermissionError, match="expired"):
        gateway.verify_token(expired_token)


@pytest.mark.asyncio
async def test_zero_trust_tool_execution_allowlist_and_interrupt() -> None:
    gateway = ZeroTrustGateway(secret_key="test-secret-salt-123")
    gateway.register_tool_risk("wipe_workspace", RiskLevel.CRITICAL)
    gateway.register_tool_risk("read_file", RiskLevel.LOW)

    token = gateway.issue_obo_token(
        subject_agent_id="agent_worker_42",
        task_id="task_build_1",
        allowed_mcp_tools=["read_file", "wipe_workspace"],
    )

    # 1. Allowed low-risk execution
    result = await gateway.execute_governed_tool(
        token=token,
        tool_name="read_file",
        arguments={"path": "main.py"},
        tool_executor=lambda args: "file content: " + args["path"],
    )
    assert result == "file content: main.py"

    # 2. Denied unauthorized tool (not in allowlist)
    with pytest.raises(PermissionError, match="not authorized to call tool 'delete_user'"):
        await gateway.execute_governed_tool(
            token=token,
            tool_name="delete_user",
            arguments={},
            tool_executor=lambda args: None,
        )

    # 3. Intercepted critical risk tool (requires human approval)
    with pytest.raises(HumanApprovalRequiredError) as exc_info:
        await gateway.execute_governed_tool(
            token=token,
            tool_name="wipe_workspace",
            arguments={"dir": "/tmp"},
            tool_executor=lambda args: "wiped",
        )
    assert exc_info.value.tool_name == "wipe_workspace"
    assert exc_info.value.risk_level == RiskLevel.CRITICAL

    # 4. Now issue upgraded token with human sign-off
    approved_token = gateway.issue_obo_token(
        subject_agent_id="agent_worker_42",
        task_id="task_build_1",
        allowed_mcp_tools=["wipe_workspace"],
        human_approved_tools=["wipe_workspace"],
    )
    approved_result = await gateway.execute_governed_tool(
        token=approved_token,
        tool_name="wipe_workspace",
        arguments={"dir": "/tmp"},
        tool_executor=lambda args: "wiped " + args["dir"],
    )
    assert approved_result == "wiped /tmp"

    # Audit log check
    assert len(gateway.audit_log) >= 5
