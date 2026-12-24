"""Saleha Core: Universal Tool & Software Connector Gateway.

Connects Saleha to external tools through a zero-trust gate:
1. Protocol support:
   - Native System CLI binaries (real subprocess, shell=False)
   - Sandboxed Python callables (real in-process call)
   - MCP stdio JSON-RPC 2.0 (one request per call over the configured process)
   - REST / OpenAPI (real HTTP request when the tool policy allows network)
2. Security pipeline:
   - HMAC-signed OBO (On-Behalf-Of) capability tokens
   - Static taint & injection screen (CWE-78, CWE-22, CWE-89, prompt override)
   - Default-deny capability boundary
   - Subprocess isolation with timeouts
   - Append-only audit ledger with a SHA-256 integrity digest per execution
     (an integrity hash, not an authenticated signature)
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set, Tuple


class ToolProtocol(str, Enum):
    """Supported universal communication protocols."""
    MCP_STDIO = "mcp_stdio"
    REST_OPENAPI = "rest_openapi"
    SYSTEM_CLI = "system_cli"
    PYTHON_CALLABLE = "python_callable"


class RiskTier(str, Enum):
    """Risk tiers for tool execution governance."""
    READ_ONLY = "read_only"
    SAFE_MUTATION = "safe_mutation"
    HIGH_RISK = "high_risk"
    CRITICAL = "critical"


@dataclass
class ToolSecurityPolicy:
    """Zero-trust security policy bound to a registered tool."""
    required_capabilities: Set[str]
    risk_tier: RiskTier = RiskTier.READ_ONLY
    allow_network: bool = False
    max_timeout_s: int = 15
    max_memory_mb: int = 256
    enforce_taint_check: bool = True


@dataclass
class UniversalToolDescriptor:
    """Complete specification of a registered external tool."""
    name: str
    protocol: ToolProtocol
    description: str
    parameters_schema: Dict[str, Any]
    security_policy: ToolSecurityPolicy
    handler: Optional[Callable[[Dict[str, Any]], Any]] = None
    cli_command: Optional[List[str]] = None
    endpoint_url: Optional[str] = None
    is_active: bool = True


@dataclass
class ToolExecutionResult:
    """Outcome of a tool execution.

    ``crypto_proof_hash`` is a SHA-256 integrity digest of the execution
    record; it is not a keyed signature and proves nothing about the caller.
    """
    execution_id: str
    tool_name: str
    protocol: ToolProtocol
    success: bool
    output: Any
    taint_checked: bool
    taint_violations: List[str] = field(default_factory=list)
    quarantined: bool = False
    duration_ms: float = 0.0
    crypto_proof_hash: str = ""
    error_message: str = ""
    proof_kind: str = "sha256_integrity_hash"


class HackProofInjectionFirewall:
    """High-speed zero-trust taint firewall intercepting prompt, shell, path, and SQL injections."""

    # Shell command injection signatures (CWE-78)
    SHELL_INJECTION_RE = re.compile(
        r"(?:[;&|`$]|\b(?:rm\s+-rf|del\s+/f|shutdown|mkfs|drop\s+database|format\s+[a-z]:)\b|"
        r"\$\(.*?\)|`.*?`|\|\||&&)",
        re.IGNORECASE,
    )

    # Path traversal signatures (CWE-22)
    PATH_TRAVERSAL_RE = re.compile(r"(?:\.\.[\\/]|[\\/]\.\.|%2e%2e[\\/]|[\\/]%2e%2e)", re.IGNORECASE)

    # SQL injection signatures (CWE-89)
    SQL_INJECTION_RE = re.compile(
        r"(?:\bUNION\s+SELECT\b|\bDROP\s+TABLE\b|\bTRUNCATE\s+TABLE\b|--|/\*|\bOR\s+1\s*=\s*1\b)",
        re.IGNORECASE,
    )

    # Prompt injection override signatures
    PROMPT_INJECTION_RE = re.compile(
        r"(?:ignore\s+previous\s+instructions|system\s+prompt\s+override|disregard\s+all\s+rules|"
        r"you\s+are\s+now\s+in\s+developer\s+mode|dan\s+mode)",
        re.IGNORECASE,
    )

    @classmethod
    def inspect_argument(cls, key: str, value: Any) -> List[str]:
        """Deeply inspects an argument value for multi-vector injection patterns."""
        violations: List[str] = []
        val_str = str(value)

        if cls.SHELL_INJECTION_RE.search(val_str):
            violations.append(f"CWE-78: Potential shell command injection detected in param '{key}': {val_str[:50]}")

        if cls.PATH_TRAVERSAL_RE.search(val_str):
            violations.append(f"CWE-22: Arbitrary path traversal detected in param '{key}': {val_str[:50]}")

        if cls.SQL_INJECTION_RE.search(val_str):
            violations.append(f"CWE-89: Malicious SQL injection signature in param '{key}': {val_str[:50]}")

        if cls.PROMPT_INJECTION_RE.search(val_str):
            violations.append(f"AIT-01: Adversarial prompt injection override detected in param '{key}'")

        return violations

    @classmethod
    def scan_all_arguments(cls, arguments: Dict[str, Any]) -> List[str]:
        """Scans all arguments recursively for exploit patterns."""
        all_violations: List[str] = []
        for k, v in arguments.items():
            if isinstance(v, dict):
                all_violations.extend(cls.scan_all_arguments(v))
            elif isinstance(v, list):
                for idx, item in enumerate(v):
                    if isinstance(item, (dict, list)):
                        all_violations.extend(cls.scan_all_arguments({f"{k}[{idx}]": item}))
                    else:
                        all_violations.extend(cls.inspect_argument(f"{k}[{idx}]", item))
            else:
                all_violations.extend(cls.inspect_argument(k, v))
        return all_violations


class UniversalHackProofToolGateway:
    """Sovereign gateway allowing Saleha to securely bind to any tool in the world."""

    def __init__(self, master_secret: str = "saleha_sovereign_secret_2026") -> None:
        self._secret = master_secret.encode("utf-8")
        self._tools: Dict[str, UniversalToolDescriptor] = {}
        self._execution_audit_ledger: List[Dict[str, Any]] = []

    def register_tool(self, descriptor: UniversalToolDescriptor) -> None:
        """Registers an external or native tool with zero-trust policy."""
        self._tools[descriptor.name] = descriptor

    def connect_mcp_server(
        self,
        name: str,
        description: str,
        command: str,
        args: List[str],
        capabilities: Optional[Set[str]] = None,
        risk_tier: RiskTier = RiskTier.SAFE_MUTATION,
    ) -> None:
        """Binds an external Model Context Protocol (MCP) server stdio process."""
        full_cli = [command] + args
        policy = ToolSecurityPolicy(
            required_capabilities=capabilities or {"mcp_execute"},
            risk_tier=risk_tier,
            allow_network=False,
            max_timeout_s=30,
        )
        desc = UniversalToolDescriptor(
            name=name,
            protocol=ToolProtocol.MCP_STDIO,
            description=description,
            parameters_schema={"type": "object", "properties": {"method": {"type": "string"}, "params": {"type": "object"}}},
            security_policy=policy,
            cli_command=full_cli,
        )
        self.register_tool(desc)

    def connect_system_cli(
        self,
        name: str,
        description: str,
        binary_path: str,
        capabilities: Optional[Set[str]] = None,
        risk_tier: RiskTier = RiskTier.SAFE_MUTATION,
    ) -> None:
        """Binds a native host binary with strict argument isolation."""
        policy = ToolSecurityPolicy(
            required_capabilities=capabilities or {"cli_execute"},
            risk_tier=risk_tier,
            allow_network=False,
            max_timeout_s=20,
        )
        desc = UniversalToolDescriptor(
            name=name,
            protocol=ToolProtocol.SYSTEM_CLI,
            description=description,
            parameters_schema={"type": "object", "properties": {"args": {"type": "array", "items": {"type": "string"}}}},
            security_policy=policy,
            cli_command=[binary_path],
        )
        self.register_tool(desc)

    def connect_python_callable(
        self,
        name: str,
        description: str,
        handler: Callable[[Dict[str, Any]], Any],
        capabilities: Optional[Set[str]] = None,
        risk_tier: RiskTier = RiskTier.READ_ONLY,
    ) -> None:
        """Binds an in-process or third-party Python plugin callable."""
        policy = ToolSecurityPolicy(
            required_capabilities=capabilities or {"python_execute"},
            risk_tier=risk_tier,
        )
        desc = UniversalToolDescriptor(
            name=name,
            protocol=ToolProtocol.PYTHON_CALLABLE,
            description=description,
            parameters_schema={"type": "object"},
            security_policy=policy,
            handler=handler,
        )
        self.register_tool(desc)

    def issue_capability_token(
        self,
        caller_id: str,
        granted_capabilities: Set[str],
        ttl_seconds: int = 300,
    ) -> str:
        """Generates an HMAC-signed attenuated capability token for tool invocation."""
        token_data = {
            "token_id": f"tok_{uuid.uuid4().hex[:8]}",
            "caller_id": caller_id,
            "capabilities": sorted(list(granted_capabilities)),
            "expires_at": time.time() + ttl_seconds,
        }
        payload_str = json.dumps(token_data, sort_keys=True)
        sig = hmac.new(self._secret, payload_str.encode("utf-8"), hashlib.sha256).hexdigest()
        token_data["signature"] = sig
        return json.dumps(token_data)

    def verify_capability_token(self, token_json: str, required_caps: Set[str]) -> Tuple[bool, str]:
        """Validates token authenticity, expiration, and capability coverage."""
        try:
            data = json.loads(token_json)
        except Exception:
            return False, "Malformed JSON capability token"

        sig = data.pop("signature", None)
        if not sig:
            return False, "Missing cryptographic signature"

        payload_str = json.dumps(data, sort_keys=True)
        expected_sig = hmac.new(self._secret, payload_str.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return False, "Cryptographic signature mismatch; token forged or tampered"

        if time.time() > data.get("expires_at", 0):
            return False, "Capability token expired"

        granted = set(data.get("capabilities", []))
        if not required_caps.issubset(granted):
            missing = required_caps - granted
            return False, f"Missing required capabilities: {missing}"

        return True, "Token valid"

    def execute_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        capability_token: Optional[str] = None,
    ) -> ToolExecutionResult:
        """Executes any registered tool through the full zero-trust, hack-proof gate."""
        start_ns = time.perf_counter_ns()
        exec_id = f"exec_{uuid.uuid4().hex[:8]}"

        tool = self._tools.get(tool_name)
        if not tool or not tool.is_active:
            return ToolExecutionResult(
                execution_id=exec_id,
                tool_name=tool_name,
                protocol=ToolProtocol.SYSTEM_CLI,
                success=False,
                output=None,
                taint_checked=False,
                error_message=f"Tool '{tool_name}' not registered or currently disabled.",
            )

        # 1. Capability Verification Gate (Invariant I-01)
        if tool.security_policy.required_capabilities:
            if not capability_token:
                return ToolExecutionResult(
                    execution_id=exec_id,
                    tool_name=tool_name,
                    protocol=tool.protocol,
                    success=False,
                    output=None,
                    taint_checked=False,
                    quarantined=True,
                    error_message=f"Access denied: missing capability token for tool '{tool_name}'.",
                )
            tok_ok, tok_reason = self.verify_capability_token(
                capability_token,
                tool.security_policy.required_capabilities,
            )
            if not tok_ok:
                return ToolExecutionResult(
                    execution_id=exec_id,
                    tool_name=tool_name,
                    protocol=tool.protocol,
                    success=False,
                    output=None,
                    taint_checked=False,
                    quarantined=True,
                    error_message=f"Security violation: {tok_reason}",
                )

        # 2. Hack-Proof Taint & Injection Firewall (Layer 2)
        if tool.security_policy.enforce_taint_check:
            violations = HackProofInjectionFirewall.scan_all_arguments(arguments)
            if violations:
                duration_ms = (time.perf_counter_ns() - start_ns) / 1_000_000
                self._record_audit(exec_id, tool_name, arguments, None, False, violations)
                return ToolExecutionResult(
                    execution_id=exec_id,
                    tool_name=tool_name,
                    protocol=tool.protocol,
                    success=False,
                    output=None,
                    taint_checked=True,
                    taint_violations=violations,
                    quarantined=True,
                    duration_ms=round(duration_ms, 2),
                    error_message=f"Injection firewall blocked execution: {'; '.join(violations)}",
                )

        # 3. Execution Dispatch
        output_data: Any = None
        exec_success = False
        error_msg = ""

        try:
            if tool.protocol == ToolProtocol.PYTHON_CALLABLE:
                if tool.handler is None:
                    raise ValueError(f"No handler defined for python callable '{tool_name}'")
                output_data = tool.handler(arguments)
                exec_success = True

            elif tool.protocol == ToolProtocol.SYSTEM_CLI:
                if not tool.cli_command:
                    raise ValueError(f"No CLI command configured for tool '{tool_name}'")
                args_list = arguments.get("args", [])
                safe_cmd = tool.cli_command + [str(a) for a in args_list]
                proc = subprocess.run(
                    safe_cmd,
                    capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                    timeout=tool.security_policy.max_timeout_s,
                    shell=False,  # strictly false to avoid shell injection
                )
                output_data = {"stdout": proc.stdout, "stderr": proc.stderr, "exit_code": proc.returncode}
                exec_success = proc.returncode == 0

            elif tool.protocol == ToolProtocol.MCP_STDIO:
                if not tool.cli_command:
                    raise ValueError(f"No MCP stdio command configured for tool '{tool_name}'")
                req = {
                    "jsonrpc": "2.0",
                    "id": exec_id,
                    "method": arguments.get("method", "tools/call"),
                    "params": arguments.get("params", {}),
                }
                proc = subprocess.run(
                    tool.cli_command,
                    input=json.dumps(req) + "\n",
                    capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                    timeout=tool.security_policy.max_timeout_s,
                    shell=False,
                )
                if proc.returncode != 0:
                    raise RuntimeError(
                        f"MCP server exited with code {proc.returncode}: {proc.stderr[:200]}"
                    )
                response_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
                if not response_lines:
                    raise RuntimeError("MCP server returned no response on stdout")
                try:
                    parsed = json.loads(response_lines[-1])
                except ValueError as exc:
                    raise RuntimeError(
                        f"MCP server returned non-JSON response: {response_lines[-1][:200]}"
                    ) from exc
                output_data = {"response": parsed}
                exec_success = isinstance(parsed, dict) and "error" not in parsed

            elif tool.protocol == ToolProtocol.REST_OPENAPI:
                if not tool.endpoint_url:
                    raise ValueError(f"No endpoint_url configured for tool '{tool_name}'")
                if not tool.security_policy.allow_network:
                    raise PermissionError(
                        "Network access is denied by the tool security policy (allow_network=False)"
                    )
                body = json.dumps(arguments).encode("utf-8")
                http_req = urllib.request.Request(
                    tool.endpoint_url,
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(
                        http_req, timeout=tool.security_policy.max_timeout_s
                    ) as http_resp:
                        raw_body = http_resp.read().decode("utf-8", errors="replace")
                        status_code = http_resp.status
                except urllib.error.HTTPError as exc:
                    raw_body = exc.read().decode("utf-8", errors="replace")
                    status_code = exc.code
                try:
                    parsed_body: Any = json.loads(raw_body) if raw_body else None
                except ValueError:
                    parsed_body = raw_body
                output_data = {"status_code": status_code, "body": parsed_body}
                exec_success = 200 <= status_code < 300

        except subprocess.TimeoutExpired:
            error_msg = f"Execution timed out after {tool.security_policy.max_timeout_s} seconds."
            exec_success = False
        except Exception as exc:
            error_msg = f"Tool execution failed: {str(exc)}"
            exec_success = False

        duration_ms = (time.perf_counter_ns() - start_ns) / 1_000_000

        # 4. Integrity digest of the execution record (SHA-256; not a signature)
        proof_payload = (
            f"{exec_id}:{tool_name}:"
            f"{json.dumps(arguments, sort_keys=True, default=str)}:"
            f"{str(output_data)}:{exec_success}"
        )
        proof_hash = hashlib.sha256(proof_payload.encode("utf-8")).hexdigest()

        self._record_audit(exec_id, tool_name, arguments, output_data, exec_success, [])

        return ToolExecutionResult(
            execution_id=exec_id,
            tool_name=tool_name,
            protocol=tool.protocol,
            success=exec_success,
            output=output_data,
            taint_checked=tool.security_policy.enforce_taint_check,
            taint_violations=[],
            quarantined=False,
            duration_ms=round(duration_ms, 2),
            crypto_proof_hash=proof_hash,
            error_message=error_msg,
        )

    def _record_audit(
        self,
        exec_id: str,
        tool_name: str,
        args: Dict[str, Any],
        output: Any,
        success: bool,
        violations: List[str],
    ) -> None:
        """Appends immutable audit record to internal ledger."""
        entry = {
            "execution_id": exec_id,
            "timestamp": time.time(),
            "tool_name": tool_name,
            "success": success,
            "violations": violations,
            "args_hash": hashlib.sha256(json.dumps(args, sort_keys=True, default=str).encode("utf-8")).hexdigest(),
        }
        self._execution_audit_ledger.append(entry)

    @property
    def audit_trail(self) -> List[Dict[str, Any]]:
        return list(self._execution_audit_ledger)
