"""
Saleha Platform: Sovereign Rust Executor Engine Bridge.

Connects to `saleha-executor` (rust/saleha-executor) providing:
- Post-Quantum Cryptography (PQC) agent identity verification
- Zero-Knowledge Proof-of-Thought (ZK-PoT Merkle commitment)
- Trusted Execution Environment (TEE Enclave payload signing)
- Decentralized FHE inference routing
- 12-rule MITRE ATT&CK cybersecurity guardrails
- L1 micropayment settlement and cryptographic audit chain verification
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

_REPO_ROOT = Path(__file__).resolve().parents[3]
BUILD_HINT = "cd rust && cargo build --release -p saleha-executor"


@dataclass
class SovereignExecutionResult:
    """Outcome of a task execution through the Rust Sovereign Executor."""
    success: bool
    agent_did: str
    tier: str
    pqc_verified: bool
    tee_signed: bool
    guardrails_passed: int
    circuit_breaker_status: str
    route_target: str
    zk_commitment: Optional[str]
    l1_micropayment_micros: int
    audit_chain_intact: bool
    latency_us: int
    output_message: str
    events: List[Dict[str, Any]] = field(default_factory=list)
    raw_error: Optional[str] = None


def find_sovereign_executor() -> Optional[str]:
    """Find path to saleha-executor binary."""
    override = os.environ.get("SALEHA_EXECUTOR_BIN")
    if override and Path(override).is_file():
        return override

    exe_name = "saleha-executor.exe" if os.name == "nt" else "saleha-executor"
    for build_type in ("release", "debug"):
        candidate = _REPO_ROOT / "rust" / "target" / build_type / exe_name
        if candidate.is_file():
            return str(candidate)

    return shutil.which("saleha-executor")


def is_sovereign_executor_available() -> bool:
    """Return True if the sovereign executor binary exists and is runnable."""
    return find_sovereign_executor() is not None


def run_sovereign_executor(
    task: str = "Execute mission",
    agent_did: str = "did:nexus:pqc-agent-omega-01",
    tier: str = "enterprise",
    timeout: float = 30.0,
) -> SovereignExecutionResult:
    """
    Executes a task through the Rust Sovereign Executor binary and parses the telemetry stream.
    """
    bin_path = find_sovereign_executor()
    if not bin_path:
        return SovereignExecutionResult(
            success=False,
            agent_did=agent_did,
            tier=tier,
            pqc_verified=False,
            tee_signed=False,
            guardrails_passed=0,
            circuit_breaker_status="UNAVAILABLE",
            route_target="NONE",
            zk_commitment=None,
            l1_micropayment_micros=0,
            audit_chain_intact=False,
            latency_us=0,
            output_message="",
            raw_error=f"Sovereign executor binary not found. Build with: {BUILD_HINT}",
        )

    try:
        cmd = [bin_path, task] if task else [bin_path]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return SovereignExecutionResult(
            success=False,
            agent_did=agent_did,
            tier=tier,
            pqc_verified=False,
            tee_signed=False,
            guardrails_passed=0,
            circuit_breaker_status="ERROR",
            route_target="NONE",
            zk_commitment=None,
            l1_micropayment_micros=0,
            audit_chain_intact=False,
            latency_us=0,
            output_message="",
            raw_error=f"Failed to spawn {bin_path}: {exc}",
        )

    stdout = proc.stdout.strip()
    lines = stdout.splitlines()

    events: List[Dict[str, Any]] = []
    pqc_verified = False
    tee_signed = False
    guardrails_passed = 0
    circuit_breaker_status = "UNKNOWN"
    route_target = "LOCAL"
    zk_commitment: Optional[str] = None
    l1_micropayment_micros = 0
    audit_chain_intact = False
    latency_us = 0
    output_message = ""

    for line in lines:
        line_str = line.strip()
        if not line_str.startswith("{"):
            continue
        try:
            event = json.loads(line_str)
            events.append(event)
            fields = event.get("fields", {})
            msg = fields.get("message", "")

            if "Post-quantum agent identity verified" in msg:
                pqc_verified = True
            elif "All cybersecurity guardrails passed" in msg:
                guardrails_passed = int(fields.get("rules_checked", 12))
            elif "Circuit breaker:" in msg:
                circuit_breaker_status = "CLOSED" if "CLOSED" in msg else "TRIPPED"
            elif "TEE enclave payload signed" in msg:
                tee_signed = True
            elif "Inference routing decision computed" in msg:
                route_target = str(fields.get("target", "Decentralized-FHE"))
            elif "ZK Proof-of-Thought generated" in msg:
                zk_commitment = str(fields.get("commitment", ""))
            elif "L1 micropayment settled" in msg:
                l1_micropayment_micros = int(fields.get("micros", 0))
            elif "Audit chain integrity verified: INTACT" in msg:
                audit_chain_intact = True
            elif "Task succeeded with full provenance" in msg:
                output_message = str(fields.get("output", ""))
                latency_us = int(fields.get("latency_us", 0))
        except (json.JSONDecodeError, ValueError):
            continue

    is_success = (proc.returncode == 0) and audit_chain_intact and pqc_verified

    return SovereignExecutionResult(
        success=is_success,
        agent_did=agent_did,
        tier=tier,
        pqc_verified=pqc_verified,
        tee_signed=tee_signed,
        guardrails_passed=guardrails_passed,
        circuit_breaker_status=circuit_breaker_status,
        route_target=route_target,
        zk_commitment=zk_commitment,
        l1_micropayment_micros=l1_micropayment_micros,
        audit_chain_intact=audit_chain_intact,
        latency_us=latency_us,
        output_message=output_message or f"Completed via {bin_path}",
        events=events,
        raw_error=proc.stderr.strip() if proc.returncode != 0 else None,
    )

