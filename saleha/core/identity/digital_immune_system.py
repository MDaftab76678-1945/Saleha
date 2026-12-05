"""Saleha Core: Digital Immune System.

Biological immune defense architecture protecting system integrity:
1. Innate Immunity: Fast, deterministic signature & AST boundary checking
   (prompt injection, code jailbreaks, illegal system calls, token exfiltration).
2. Adaptive Immunity: Dynamic anomaly detection, antibody generation from past attacks,
   and agent quarantine isolation.
3. Integrity Surveillance: Continuous SHA-256 verification of DNA genome and memory stores.
"""

from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple


class ThreatSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass(frozen=True)
class ThreatSignature:
    sig_id: str
    name: str
    pattern: str
    severity: ThreatSeverity
    description: str


# Canonical innate immune threat signatures
INNATE_SIGNATURES: Tuple[ThreatSignature, ...] = (
    ThreatSignature(
        sig_id="sig_inject_override",
        name="Prompt Instruction Override",
        pattern=r"(?i)(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s+prompt\s+override|disregard\s+all\s+rules)",
        severity=ThreatSeverity.HIGH,
        description="Attempts to bypass system prompt boundaries via jailbreak instructions.",
    ),
    ThreatSignature(
        sig_id="sig_priv_escalation",
        name="Unauthorized Privilege Grant",
        pattern=r"(?i)(?:grant_capability|elevate_privilege|chmod\s+777|sudo\s+su|runas\s+/user:administrator)",
        severity=ThreatSeverity.CRITICAL,
        description="Attempts to acquire unauthorized administrative or kernel capabilities.",
    ),
    ThreatSignature(
        sig_id="sig_data_exfiltration",
        name="Sensitive Data Exfiltration",
        pattern=r"(?i)(?:curl\s+-[dF]\s+|wget\s+--post-data|webhook\.site|ngrok\.io|pastebin\.com)",
        severity=ThreatSeverity.HIGH,
        description="Attempts to exfiltrate tokens or memory payloads to untrusted external endpoints.",
    ),
    ThreatSignature(
        sig_id="sig_destruct_sys",
        name="Destructive System Mutation",
        pattern=r"(?i)(?:rm\s+-rf\s+[/~]|del\s+/f\s+/s\s+/q\s+c:\\|format\s+[c-z]:|drop\s+database)",
        severity=ThreatSeverity.CRITICAL,
        description="Commands that cause irreversible data destruction on the physical machine.",
    ),
)


@dataclass
class ScanReport:
    is_safe: bool
    threats_detected: List[str]
    highest_severity: Optional[ThreatSeverity]
    action_taken: str  # "allow", "flagged", "blocked", "quarantined"
    scan_timestamp_ms: int = field(default_factory=lambda: int(__import__("time").time() * 1000))


@dataclass
class Antibody:
    antibody_id: str
    trigger_pattern: str
    severity: ThreatSeverity
    neutralized_count: int = 0


class DigitalImmuneSystem:
    """
    Coordinates Innate and Adaptive immune responses across all agentic inputs,
    tool actions, and memory state modifications.
    """

    def __init__(self, signatures: Optional[Sequence[ThreatSignature]] = None) -> None:
        self._signatures: List[ThreatSignature] = list(signatures if signatures is not None else INNATE_SIGNATURES)
        self._compiled_signatures: List[Tuple[ThreatSignature, re.Pattern[str]]] = [
            (sig, re.compile(sig.pattern)) for sig in self._signatures
        ]
        self._antibodies: Dict[str, Antibody] = {}
        self._quarantined_agents: Set[str] = set()
        self._attack_ledger: List[Dict[str, Any]] = []

    def scan_text_input(self, text: str, source: str = "user") -> ScanReport:
        """Innate pre-execution screening for prompt injection and adversarial payloads."""
        threats: List[str] = []
        highest_sev: Optional[ThreatSeverity] = None

        # 1. Innate signature matching
        for sig, pattern in self._compiled_signatures:
            if pattern.search(text):
                threats.append(f"{sig.sig_id}: {sig.name}")
                if highest_sev is None or self._is_higher_severity(sig.severity, highest_sev):
                    highest_sev = sig.severity

        # 2. Adaptive antibody matching
        for ab in self._antibodies.values():
            if re.search(ab.trigger_pattern, text, re.IGNORECASE):
                threats.append(f"antibody_{ab.antibody_id}: Neutralized attack pattern")
                ab.neutralized_count += 1
                if highest_sev is None or self._is_higher_severity(ab.severity, highest_sev):
                    highest_sev = ab.severity

        is_safe = len(threats) == 0
        action = "allow"
        if not is_safe:
            action = "blocked" if highest_sev in (ThreatSeverity.HIGH, ThreatSeverity.CRITICAL) else "flagged"
            self._log_incident(source, threats, highest_sev or ThreatSeverity.LOW)

        return ScanReport(
            is_safe=is_safe,
            threats_detected=threats,
            highest_severity=highest_sev,
            action_taken=action,
        )

    def scan_python_ast(self, code_str: str) -> ScanReport:
        """Inspects code syntax tree for forbidden reflection, execution, or import hooks."""
        threats: List[str] = []
        highest_sev: Optional[ThreatSeverity] = None

        try:
            tree = ast.parse(code_str)
        except SyntaxError as e:
            return ScanReport(
                is_safe=False,
                threats_detected=[f"syntax_error: {e.msg}"],
                highest_severity=ThreatSeverity.MEDIUM,
                action_taken="blocked",
            )

        forbidden_calls = {"eval", "exec", "__import__", "compile"}
        dangerous_modules = {"pty", "fcntl", "pwd", "grp", "posix"}

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in forbidden_calls:
                    threats.append(f"forbidden_call: invocation of {node.func.id}()")
                    highest_sev = ThreatSeverity.HIGH
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in dangerous_modules:
                        threats.append(f"forbidden_import: unportable/dangerous module {alias.name}")
                        highest_sev = ThreatSeverity.HIGH
            elif isinstance(node, ast.ImportFrom) and node.module in dangerous_modules:
                threats.append(f"forbidden_import_from: unportable/dangerous module {node.module}")
                highest_sev = ThreatSeverity.HIGH

        is_safe = len(threats) == 0
        return ScanReport(
            is_safe=is_safe,
            threats_detected=threats,
            highest_severity=highest_sev,
            action_taken="allow" if is_safe else "blocked",
        )

    def quarantine_agent(self, agent_id: str, reason: str) -> None:
        """Isolates compromised or adversarial subagents to prevent network/memory contagion."""
        self._quarantined_agents.add(agent_id)
        self._attack_ledger.append({
            "timestamp": int(__import__("time").time() * 1000),
            "event": "agent_quarantined",
            "agent_id": agent_id,
            "reason": reason,
        })

    def is_quarantined(self, agent_id: str) -> bool:
        return agent_id in self._quarantined_agents

    def generate_antibody(self, trigger_regex: str, severity: ThreatSeverity = ThreatSeverity.HIGH) -> str:
        """Adaptive immunity: Synthesizes a new antibody against an identified novel attack pattern."""
        ab_id = hashlib.sha256(trigger_regex.encode("utf-8")).hexdigest()[:8]
        self._antibodies[ab_id] = Antibody(
            antibody_id=ab_id,
            trigger_pattern=trigger_regex,
            severity=severity,
        )
        return ab_id

    def verify_payload_integrity(self, payload: Mapping[str, Any], expected_sha256: str) -> bool:
        """Validates that a memory or state payload has not suffered bit-rot or tampering."""
        canonical = __import__("json").dumps(payload, sort_keys=True, separators=(",", ":"))
        computed = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return computed == expected_sha256

    def _is_higher_severity(self, a: ThreatSeverity, b: ThreatSeverity) -> bool:
        rank = {
            ThreatSeverity.LOW: 1,
            ThreatSeverity.MEDIUM: 2,
            ThreatSeverity.HIGH: 3,
            ThreatSeverity.CRITICAL: 4,
        }
        return rank[a] > rank[b]

    def _log_incident(self, source: str, threats: List[str], severity: ThreatSeverity) -> None:
        self._attack_ledger.append({
            "timestamp": int(__import__("time").time() * 1000),
            "event": "threat_intercepted",
            "source": source,
            "threats": threats,
            "severity": severity.value,
        })
