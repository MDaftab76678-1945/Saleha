"""Sovereign Toolpack -- 10 everyday + futureproof local tools for Saleha agents.

Registers into `global_tool_registry` (with full JSON & MCP schemas) without
modifying core `tool_calling.py`:
1. `edit_file`: surgical target->replacement edit with read-after-write verification.
2. `run_pytest`: real subprocess pytest runner (Windows UTF-8 safe).
3. `git_status`: safe read-only workspace status.
4. `git_diff`: safe read-only diff capped for small local-model context budgets.
5. `ast_static_audit`: zero-token syntax, symbol, and security scan.
6. `crystal_lift`: zero-LLM AST derived-parameter template synthesizer.
7. `mutation_rigor_check`: AST mutant-kill verifier eliminating fake greens.
8. `overfit_branch_check`: flags hardcoded cheat branches matching parameters.
9. `firmware_scan`: embedded-C/config static vulnerability scanner (CWE rules).
10. `rust_workspace_check`: MSVC-aware Rust crate parity and test runner.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from saleha.core.aft.integrity_guards import ReadAfterWriteVerifier
from saleha.core.aiep.adapters import ASTStaticEngine
from saleha.core.aiep.contracts import CognitiveRequest
from saleha.core.aiep.rust_runtime_bridge import AIEPRustWorkspaceBridge
from saleha.core.rsi.crystal_advanced import (
    compute_mutation_score,
    detect_overfit_branches,
    lift_constants_with_derived,
)
from saleha.core.security.firmware_corpus import FirmwareStaticScanner
from saleha.core.skills.tool_calling import (
    ToolDefinition,
    ToolParameter,
    ToolRegistry,
    global_tool_registry,
)


def _tool_edit_file(path: str, target: str, replacement: str) -> str:
    p = Path(path)
    if not p.exists() or not p.is_file():
        return json.dumps({"ok": False, "error": f"File not found: {path}"})
    original = p.read_text(encoding="utf-8")
    count = original.count(target)
    if count == 0:
        return json.dumps({"ok": False, "error": "Target text not found in file"})
    if count > 1:
        return json.dumps({"ok": False, "error": f"Target text is ambiguous ({count} matches)"})
    updated = original.replace(target, replacement, 1)

    def _write() -> bool:
        p.write_text(updated, encoding="utf-8")
        return True

    raw = ReadAfterWriteVerifier.execute_and_verify(
        write_fn=_write,
        read_back_fn=lambda: p.read_text(encoding="utf-8"),
        postcondition_fn=lambda text: text == updated and replacement in text,
    )
    return json.dumps(
        {
            "ok": raw.overall_success,
            "path": str(p),
            "read_back_verified": raw.read_back_verified,
            "false_success_detected": raw.false_success_detected,
        }
    )


def _tool_run_pytest(target: str, timeout_s: int = 60) -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", target, "-q"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=None,
        shell=False,
        timeout=max(5, int(timeout_s)),
    )
    tail = (proc.stdout + "\n" + proc.stderr).strip()[-1200:]
    return json.dumps({"ok": proc.returncode == 0, "exit_code": proc.returncode, "output_tail": tail})


def _tool_git_status() -> str:
    proc = subprocess.run(
        ["git", "status", "-s", "-b"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=15,
    )
    return json.dumps(
        {"ok": proc.returncode == 0, "status": proc.stdout.strip()[:2000], "error": proc.stderr.strip()[:400]}
    )


def _tool_git_diff(path: str = "", max_chars: int = 2000) -> str:
    cmd = ["git", "diff"]
    if path.strip():
        cmd.extend(["--", path.strip()])
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=15,
    )
    diff_text = proc.stdout[: max(200, int(max_chars))]
    return json.dumps(
        {
            "ok": proc.returncode == 0,
            "truncated": len(proc.stdout) > len(diff_text),
            "diff": diff_text,
        }
    )


def _tool_ast_static_audit(code: str) -> str:
    res = ASTStaticEngine().solve(
        CognitiveRequest("tool_ast", "audit", {"code", "security"}, {"code": code})
    )
    return json.dumps(
        {"ok": res.success, "output": res.output, "error": res.error}
    )


def _tool_crystal_lift(code: str, params_json: str) -> str:
    params = json.loads(params_json)
    tmpl = lift_constants_with_derived(code, {str(k): int(v) for k, v in params.items()})
    return json.dumps({"ok": tmpl is not None, "template": tmpl})


def _tool_mutation_rigor_check(code: str, test_code: str, max_mutants: int = 6) -> str:
    def _oracle(mutant_src: str) -> bool:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", mutant_src + "\n\n" + test_code + "\n"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            timeout=5,
        )
        return proc.returncode == 0

    rep = compute_mutation_score(code, _oracle, max_mutants=max(1, int(max_mutants)))
    return json.dumps(
        {
            "ok": True,
            "mutants_generated": rep.mutants_generated,
            "mutants_killed": rep.mutants_killed,
            "mutants_survived": rep.mutants_survived,
            "mutation_score": rep.mutation_score,
        }
    )


def _tool_overfit_branch_check(code: str, params_json: str) -> str:
    params = json.loads(params_json)
    warnings = detect_overfit_branches(code, {str(k): int(v) for k, v in params.items()})
    return json.dumps({"ok": len(warnings) == 0, "warnings": warnings})


def _tool_firmware_scan(path: str) -> str:
    p = Path(path)
    if not p.exists() or not p.is_file():
        return json.dumps({"ok": False, "error": f"File not found: {path}"})
    findings = FirmwareStaticScanner().scan_text(p.read_text(encoding="utf-8", errors="replace"))
    return json.dumps(
        {
            "ok": len(findings) == 0,
            "count": len(findings),
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "cwe": f.cwe,
                    "severity": f.severity,
                    "line": f.line_number,
                    "description": f.description,
                }
                for f in findings
            ],
        }
    )


def _tool_rust_workspace_check(repo_root: str = ".", crate: str = "aor-ck", run_tests: bool = False) -> str:
    bridge = AIEPRustWorkspaceBridge(Path(repo_root))
    probe = bridge.probe_toolchain()
    parity = bridge.verify_aor_ck_parity()
    test_res = bridge.run_crate_tests(crate) if run_tests else None
    payload: Dict[str, Any] = {
        "can_link": probe.can_link,
        "detail": probe.detail,
        "aor_ck_parity": parity,
    }
    if test_res is not None:
        payload["tests"] = {
            "executed": test_res.executed,
            "passed": test_res.passed,
            "exit_code": test_res.exit_code,
            "reason": test_res.reason,
        }
    return json.dumps(payload)


def build_sovereign_tool_definitions() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="edit_file",
            description="Surgical single-match file edit with read-after-write verification.",
            parameters=[
                ToolParameter("path", "string", "Path to file to edit."),
                ToolParameter("target", "string", "Exact unique text to replace."),
                ToolParameter("replacement", "string", "Replacement text."),
            ],
            handler=_tool_edit_file,
        ),
        ToolDefinition(
            name="run_pytest",
            description="Run pytest on a file or directory and return real exit code and output tail.",
            parameters=[
                ToolParameter("target", "string", "Pytest path target."),
                ToolParameter("timeout_s", "integer", "Timeout in seconds.", required=False, default=60),
            ],
            handler=_tool_run_pytest,
        ),
        ToolDefinition(
            name="git_status",
            description="Return short read-only git status and current branch.",
            parameters=[],
            handler=_tool_git_status,
        ),
        ToolDefinition(
            name="git_diff",
            description="Return bounded read-only git diff for local-model context budgets.",
            parameters=[
                ToolParameter("path", "string", "Optional file path.", required=False, default=""),
                ToolParameter("max_chars", "integer", "Maximum diff characters.", required=False, default=2000),
            ],
            handler=_tool_git_diff,
        ),
        ToolDefinition(
            name="ast_static_audit",
            description="Zero-token Python AST syntax, symbol, and security scan.",
            parameters=[ToolParameter("code", "string", "Python source code.")],
            handler=_tool_ast_static_audit,
        ),
        ToolDefinition(
            name="crystal_lift",
            description="Zero-LLM AST lifting of exact/derived constants to @@KEY@@ templates.",
            parameters=[
                ToolParameter("code", "string", "Verified Python function code."),
                ToolParameter("params_json", "string", "JSON map of parameter names to integer values."),
            ],
            handler=_tool_crystal_lift,
        ),
        ToolDefinition(
            name="mutation_rigor_check",
            description="Inject AST mutants and measure real test-suite kill rate.",
            parameters=[
                ToolParameter("code", "string", "Target Python code."),
                ToolParameter("test_code", "string", "Assertion test code."),
                ToolParameter("max_mutants", "integer", "Maximum mutants.", required=False, default=6),
            ],
            handler=_tool_mutation_rigor_check,
        ),
        ToolDefinition(
            name="overfit_branch_check",
            description="Detect hardcoded cheat branches matching parameter literals.",
            parameters=[
                ToolParameter("code", "string", "Candidate Python code."),
                ToolParameter("params_json", "string", "JSON parameter map."),
            ],
            handler=_tool_overfit_branch_check,
        ),
        ToolDefinition(
            name="firmware_scan",
            description="Scan embedded-C/config source for CWE security findings.",
            parameters=[ToolParameter("path", "string", "File path to scan.")],
            handler=_tool_firmware_scan,
        ),
        ToolDefinition(
            name="rust_workspace_check",
            description="Probe MSVC/Cargo toolchain, verify aor-ck parity, and optionally run tests.",
            parameters=[
                ToolParameter("repo_root", "string", "Repository root path.", required=False, default="."),
                ToolParameter("crate", "string", "Crate name.", required=False, default="aor-ck"),
                ToolParameter("run_tests", "boolean", "Execute cargo test.", required=False, default=False),
            ],
            handler=_tool_rust_workspace_check,
        ),
    ]


def register_sovereign_toolpack(registry: Optional[ToolRegistry] = None) -> list[str]:
    """Registers all 10 sovereign tools into the given or global ToolRegistry."""
    target = registry if registry is not None else global_tool_registry
    names: list[str] = []
    for tool_def in build_sovereign_tool_definitions():
        target.register(tool_def)
        names.append(tool_def.name)
    return names
