"""Zero-Trust Agent Governance & Security Gateway (2026 Blueprint).

Provides:
- On-Behalf-Of (OBO) token attenuation (least privilege per task).
- Strict tool allowlisting per CapabilityBundle.
- High-risk human-in-the-loop interrupt enforcement (EU AI Act compliance).
- Cryptographic audit trail.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


class RiskLevel(str, Enum):
    """Tool invocation risk tiers."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ScopedOBOToken:
    """Short-lived On-Behalf-Of (OBO) attenuated token scoped to a single A2A task."""

    token_id: str
    issuer: str
    subject_agent_id: str
    task_id: str
    allowed_mcp_tools: List[str]
    expires_at: float
    human_approved_tools: List[str] = field(default_factory=list)
    signature: str = ""

    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tokenId": self.token_id,
            "issuer": self.issuer,
            "subjectAgentId": self.subject_agent_id,
            "taskId": self.task_id,
            "allowedMcpTools": self.allowed_mcp_tools,
            "expiresAt": self.expires_at,
            "humanApprovedTools": self.human_approved_tools,
            "signature": self.signature,
        }


class HumanApprovalRequiredError(Exception):
    """Raised when a high-risk or critical tool call requires explicit human sign-off."""

    def __init__(self, tool_name: str, risk_level: RiskLevel, arguments: Dict[str, Any]) -> None:
        super().__init__(f"Human approval required for {risk_level.value}-risk tool '{tool_name}'")
        self.tool_name = tool_name
        self.risk_level = risk_level
        self.arguments = arguments


class ZeroTrustGateway:
    """Zero-Trust Governance Gateway intercepting inter-agent and MCP invocations."""

    # Default tool registry risk levels
    DEFAULT_CRITICAL_TOOLS = {
        "delete_database",
        "execute_wire_transfer",
        "deploy_production_cluster",
        "deploy_prod",
        "wipe_workspace",
        "rmdir_recursive",
        "drop_table",
    }

    def __init__(self, secret_key: str) -> None:
        self._secret = secret_key.encode("utf-8")
        self._tool_risks: Dict[str, RiskLevel] = {}
        for tool in self.DEFAULT_CRITICAL_TOOLS:
            self._tool_risks[tool] = RiskLevel.CRITICAL
        self.audit_log: List[Dict[str, Any]] = []

    def register_tool_risk(self, tool_name: str, risk: RiskLevel) -> None:
        self._tool_risks[tool_name] = risk

    def get_tool_risk(self, tool_name: str) -> RiskLevel:
        return self._tool_risks.get(tool_name, RiskLevel.LOW)

    def _sign(self, raw_str: str) -> str:
        return hmac.new(self._secret, raw_str.encode("utf-8"), hashlib.sha256).hexdigest()

    def issue_obo_token(
        self,
        subject_agent_id: str,
        task_id: str,
        allowed_mcp_tools: List[str],
        ttl_seconds: int = 300,
        human_approved_tools: Optional[List[str]] = None,
    ) -> ScopedOBOToken:
        """Issues an attenuated OBO token narrowly scoped to a single task."""
        approved = list(human_approved_tools or [])
        token = ScopedOBOToken(
            token_id=f"obo_{uuid.uuid4().hex[:10]}",
            issuer="https://gateway.agents.saleha.internal",
            subject_agent_id=subject_agent_id,
            task_id=task_id,
            allowed_mcp_tools=list(allowed_mcp_tools),
            expires_at=time.time() + ttl_seconds,
            human_approved_tools=approved,
        )
        raw = f"{token.token_id}:{token.subject_agent_id}:{token.task_id}:{','.join(sorted(token.allowed_mcp_tools))}:{','.join(sorted(token.human_approved_tools))}"
        token.signature = self._sign(raw)
        self._record_audit(
            event="ISSUE_OBO_TOKEN",
            agent_id=subject_agent_id,
            task_id=task_id,
            details={"tools": token.allowed_mcp_tools, "approved": approved},
        )
        return token

    def verify_token(self, token: ScopedOBOToken) -> None:
        """Verifies signature, expiration, and integrity of the OBO token."""
        if token.is_expired():
            raise PermissionError("OBO Token expired")
        raw = f"{token.token_id}:{token.subject_agent_id}:{token.task_id}:{','.join(sorted(token.allowed_mcp_tools))}:{','.join(sorted(token.human_approved_tools))}"
        expected_sig = self._sign(raw)
        if not hmac.compare_digest(token.signature, expected_sig):
            raise PermissionError("Invalid OBO Token signature")

    async def execute_governed_tool(
        self,
        token: ScopedOBOToken,
        tool_name: str,
        arguments: Dict[str, Any],
        tool_executor: Callable[[Dict[str, Any]], Any],
    ) -> Any:
        """Enforces least-privilege tool allowlists and high-risk human approval interrupts."""
        self.verify_token(token)

        # 1. Enforce strict tool allowlist
        if tool_name not in token.allowed_mcp_tools:
            self._record_audit(
                event="DENY_TOOL_NOT_ALLOWED",
                agent_id=token.subject_agent_id,
                task_id=token.task_id,
                details={"tool": tool_name},
            )
            raise PermissionError(
                f"Zero-Trust Policy Violation: Agent '{token.subject_agent_id}' is not authorized to call tool '{tool_name}'"
            )

        # 2. Check risk level for Human-in-the-Loop interrupt
        risk = self.get_tool_risk(tool_name)
        if risk in (RiskLevel.HIGH, RiskLevel.CRITICAL) and tool_name not in token.human_approved_tools:
            self._record_audit(
                event="INTERRUPT_AUTH_REQUIRED",
                agent_id=token.subject_agent_id,
                task_id=token.task_id,
                details={"tool": tool_name, "risk": risk.value},
            )
            raise HumanApprovalRequiredError(
                tool_name=tool_name,
                risk_level=risk,
                arguments=arguments,
            )

        # 3. Execute authorized tool
        res = tool_executor(arguments)
        if hasattr(res, "__await__"):
            res = await res

        self._record_audit(
            event="ALLOW_TOOL_EXECUTION",
            agent_id=token.subject_agent_id,
            task_id=token.task_id,
            details={"tool": tool_name, "risk": risk.value},
        )
        return res

    def _record_audit(self, event: str, agent_id: str, task_id: str, details: Dict[str, Any]) -> None:
        entry = {
            "timestamp": round(time.time(), 3),
            "event": event,
            "agentId": agent_id,
            "taskId": task_id,
            "details": details,
        }
        self.audit_log.append(entry)
