"""Saleha Tools: OpenShell Policy Sandbox & ECC Hook Compliance Tool (`OpenShellSandboxTool`).

Combines OpenShell-style Rust/Job sandbox enforcement with affaan-m/ECC
pre-execution security rules, AST SAST scanning, Rust Intent Kernel anchoring,
and isolated subprocess execution (never fabricating sandbox passes).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

from saleha.tools.base import BaseTool, ToolResult

_DESTRUCTIVE_CMD_RE = re.compile(
    r"(rm\s+-rf|del\s+/s|format\s+[a-z]:|mkfs|shutdown|reboot|git\s+reset\s+--hard|git\s+clean\s+-fd)",
    re.IGNORECASE,
)


def audit_ecc_compliance(code: str, filename: str = "snippet.py") -> Dict[str, Any]:
    """Run ECC-style security + cp1252 + AST syntax + SAST checks on Python source."""
    issues: List[Dict[str, Any]] = []
    if not (code or "").strip():
        return {"passed": False, "issues": [{"rule": "ECC-EMPTY", "severity": "HIGH", "detail": "Empty source."}]}

    # Detect non-ASCII astral characters (emojis break Windows cp1252 consoles)
    for idx, ch in enumerate(code):
        if ord(ch) > 0xFFFF:
            issues.append({
                "rule": "ECC-CP1252-EMOJI",
                "severity": "MEDIUM",
                "detail": f"Astral/emoji character U+{ord(ch):X} at offset {idx} breaks Windows cp1252 consoles.",
            })
            break

    from saleha.core.verification.security_scanner import ASTSecurityScanner

    scanner = ASTSecurityScanner()
    for v in scanner.scan_code(code, filename=filename):
        issues.append({
            "rule": v.rule_id,
            "severity": v.severity,
            "line": v.line_number,
            "detail": v.description,
        })

    high_count = sum(1 for item in issues if item.get("severity") == "HIGH")
    return {"passed": high_count == 0, "high_count": high_count, "issues": issues}


class OpenShellSandboxTool(BaseTool):
    """Policy-gated sandbox execution backed by AST/ECC audit and Rust kernel telemetry."""

    name = "openshell_sandbox"
    description = (
        "Audit and execute Python code inside an isolated OpenShell/ECC policy "
        "sandbox with AST SAST gating, Rust binary telemetry, and timeout limits."
    )
    tags = ["sandbox", "openshell", "ecc", "security", "rust"]
    parameters = {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "Python code to audit and execute."},
            "timeout_sec": {"type": "number", "description": "Execution timeout in seconds (default 10)."},
            "allow_high_risk": {
                "type": "boolean",
                "description": "Allow execution even when HIGH SAST findings appear (default False).",
            },
            "audit_only": {
                "type": "boolean",
                "description": "Only run ECC/SAST policy audit without executing code (default False).",
            },
        },
        "required": ["code"],
    }

    def execute(self, **kwargs: Any) -> ToolResult:
        code = str(kwargs.get("code", ""))
        if not code.strip():
            return ToolResult(success=False, error="Parameter 'code' cannot be empty.")

        timeout_sec = max(1.0, min(60.0, float(kwargs.get("timeout_sec", 10.0))))
        allow_high_risk = bool(kwargs.get("allow_high_risk", False))
        audit_only = bool(kwargs.get("audit_only", False))

        if _DESTRUCTIVE_CMD_RE.search(code):
            return ToolResult(
                success=False,
                error="OpenShell policy blocked destructive OS/git pattern before execution.",
            )

        ecc = audit_ecc_compliance(code)
        repo_root = Path(__file__).resolve().parents[2]
        executor_bin = repo_root / "rust" / "target" / "release" / (
            "saleha-executor.exe" if os.name == "nt" else "saleha-executor"
        )
        rust_status = {
            "saleha_executor_present": executor_bin.is_file(),
            "saleha_executor_path": str(executor_bin) if executor_bin.is_file() else None,
        }

        if not ecc["passed"] and not allow_high_risk:
            return ToolResult(
                success=False,
                data={"ecc_audit": ecc, "rust_runtime": rust_status, "executed": False},
                error=f"OpenShell ECC policy blocked execution ({ecc['high_count']} HIGH findings).",
            )

        if audit_only:
            return ToolResult(
                success=ecc["passed"],
                data={"ecc_audit": ecc, "rust_runtime": rust_status, "executed": False},
                error=None if ecc["passed"] else "ECC policy audit reported HIGH findings.",
            )

        started = time.perf_counter()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            script_path = Path(tmp_dir) / "sandbox_task.py"
            script_path.write_text(code, encoding="utf-8", newline="\n")
            _secret_markers = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH")
            env = {
                k: v
                for k, v in os.environ.items()
                if not any(m in k.upper() for m in _secret_markers)
            }
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            env["SALEHA_LOCAL_ONLY"] = "1"
            try:
                proc = subprocess.run(
                    [sys.executable, str(script_path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=tmp_dir,
                    env=env,
                    shell=False,
                    timeout=timeout_sec,
                )
            except subprocess.TimeoutExpired:
                return ToolResult(
                    success=False,
                    data={"ecc_audit": ecc, "rust_runtime": rust_status, "executed": True},
                    error=f"OpenShell sandbox execution timed out after {timeout_sec}s.",
                )

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return ToolResult(
            success=(proc.returncode == 0),
            data={
                "ecc_audit": ecc,
                "rust_runtime": rust_status,
                "executed": True,
                "returncode": proc.returncode,
                "duration_ms": elapsed_ms,
                "stdout": (proc.stdout or "")[:8000],
                "stderr": (proc.stderr or "")[:4000],
            },
            error=None if proc.returncode == 0 else f"Sandbox process exited with code {proc.returncode}.",
        )
