"""Offline Local CodeMender: PoC-First Vulnerability & Bug Patch Verifier.

Inspired by Google DeepMind's CodeMender / SEC-bench ExploitGym and Anthropic Mythos 5.2
cyber verification, designed to run 100% locally offline under SALEHA_LOCAL_ONLY:
1. Scan target Python AST for high-risk CWE sinks (CWE-78, CWE-89, CWE-94, CWE-502, CWE-798).
2. Require a physical Red-Team Proof-of-Concept (PoC) reproducer to FAIL or trigger
   on the unmodified copy inside an isolated temp mirror (rejecting vacuous PoCs).
3. Apply candidate patch inside the temp mirror, re-run AST CWE scan, PoC script, and
   regression suite; write to the real file ONLY when every gate passes, returning a
   cryptographic ProofReceipt.
"""

from __future__ import annotations

import ast
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

_SECRET_NAMES = ("password", "passwd", "secret", "api_key", "apikey", "token")


@dataclass(frozen=True)
class CWEFinding:
    """AST-detected security finding inside a Python source file."""

    cwe_id: str
    line: int
    symbol: str
    description: str


@dataclass(frozen=True)
class CodeMenderReceipt:
    """Verifiable proof receipt emitted by LocalCodeMender."""

    success: bool
    applied: bool
    phase_reached: str
    target_relpath: str
    before_cwe_count: int
    after_cwe_count: int
    poc_pre_exit: int
    poc_post_exit: int
    regression_exit: int
    receipt_sha256: str
    findings_before: tuple[CWEFinding, ...] = field(default_factory=tuple)
    findings_after: tuple[CWEFinding, ...] = field(default_factory=tuple)
    detail: str = ""


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def scan_python_cwes(source: str) -> list[CWEFinding]:
    """Scan Python source code deterministically for common high-risk CWE sinks."""
    findings: list[CWEFinding] = []
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        findings.append(
            CWEFinding(
                cwe_id="SYNTAX",
                line=int(exc.lineno or 1),
                symbol="<module>",
                description=f"SyntaxError: {exc.msg}",
            )
        )
        return findings

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            callee = _call_name(node.func)
            lineno = int(getattr(node, "lineno", 1))
            if callee in ("eval", "exec"):
                findings.append(
                    CWEFinding(
                        cwe_id="CWE-94",
                        line=lineno,
                        symbol=callee,
                        description=f"Dynamic code execution via {callee}()",
                    )
                )
            elif callee in ("os.system", "os.popen"):
                findings.append(
                    CWEFinding(
                        cwe_id="CWE-78",
                        line=lineno,
                        symbol=callee,
                        description=f"OS command execution via {callee}()",
                    )
                )
            elif callee.startswith("subprocess.") and any(
                kw.arg == "shell"
                and isinstance(kw.value, ast.Constant)
                and kw.value.value is True
                for kw in node.keywords
            ):
                findings.append(
                    CWEFinding(
                        cwe_id="CWE-78",
                        line=lineno,
                        symbol=callee,
                        description="subprocess invocation with shell=True",
                    )
                )
            elif callee in ("pickle.loads", "pickle.load", "marshal.loads", "yaml.load"):
                if callee == "yaml.load" and any(kw.arg == "Loader" for kw in node.keywords):
                    continue
                findings.append(
                    CWEFinding(
                        cwe_id="CWE-502",
                        line=lineno,
                        symbol=callee,
                        description=f"Untrusted deserialization via {callee}()",
                    )
                )
            elif callee.endswith(".execute") and node.args:
                arg0 = node.args[0]
                if isinstance(arg0, (ast.JoinedStr, ast.BinOp)):
                    findings.append(
                        CWEFinding(
                            cwe_id="CWE-89",
                            line=lineno,
                            symbol=callee,
                            description="SQL query built via string interpolation/concatenation",
                        )
                    )

        elif isinstance(node, ast.Assign):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                val = node.value.value.strip()
                if len(val) >= 6:
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name) and any(
                            tok in tgt.id.lower() for tok in _SECRET_NAMES
                        ):
                            findings.append(
                                CWEFinding(
                                    cwe_id="CWE-798",
                                    line=int(getattr(node, "lineno", 1)),
                                    symbol=tgt.id,
                                    description="Hardcoded credential string assignment",
                                )
                            )
    return sorted(findings, key=lambda f: (f.line, f.cwe_id))


def deep_scan_python_cwes(source: str) -> list[CWEFinding]:
    """Combine fast AST sink scanning with SovereignTaintEngine interprocedural chains."""
    from saleha.core.security.sovereign_taint_engine import SovereignTaintEngine

    findings = list(scan_python_cwes(source))
    seen = {(f.cwe_id, f.line, f.symbol) for f in findings}
    taint_rep = SovereignTaintEngine().scan_code(code=source)
    for chain in taint_rep.exploit_chains:
        key = (chain.cwe_id, int(chain.line_number), chain.sink_func)
        if key not in seen:
            seen.add(key)
            findings.append(
                CWEFinding(
                    cwe_id=chain.cwe_id,
                    line=int(chain.line_number),
                    symbol=chain.sink_func,
                    description=chain.description,
                )
            )
    return sorted(findings, key=lambda f: (f.line, f.cwe_id))


def suggest_safe_remediation(source: str) -> tuple[str, list[str]]:
    """Deterministically harden common Python CWE sinks while preserving valid AST syntax."""
    patched = source
    notes: list[str] = []

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source, notes

    has_eval = any(
        isinstance(n, ast.Call) and _call_name(n.func) == "eval" for n in ast.walk(tree)
    )
    if has_eval:
        patched = re.sub(r"\beval\s*\(", "ast.literal_eval(", patched)
        if not re.search(r"^\s*(?:import\s+ast|from\s+ast\s+import)", patched, re.M):
            patched = "import ast\n\n" + patched
        notes.append("Replaced eval() with ast.literal_eval() for safe literal parsing.")

    has_yaml = any(
        isinstance(n, ast.Call)
        and _call_name(n.func) == "yaml.load"
        and not any(kw.arg == "Loader" for kw in n.keywords)
        for n in ast.walk(tree)
    )
    if has_yaml:
        patched = re.sub(r"\byaml\.load\s*\(", "yaml.safe_load(", patched)
        notes.append("Replaced unconfigured yaml.load() with yaml.safe_load().")

    try:
        ast.parse(patched)
    except SyntaxError:
        return source, []

    return patched, notes


class LocalCodeMender:
    """Offline Red-Blue PoC-first patch verifier operating in isolated workspace copies."""

    def __init__(self, workspace_root: Path | str = ".", timeout_s: float = 15.0) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.timeout_s = max(1.0, float(timeout_s))

    def _run_script(self, cwd: Path, script_name: str) -> tuple[int, str]:
        try:
            proc = subprocess.run(
                [sys.executable, script_name],
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_s,
                check=False,
            )
            out = "\n".join(p for p in (proc.stdout, proc.stderr) if p).strip()
            return int(proc.returncode), out
        except subprocess.TimeoutExpired:
            return -2, f"TimeoutExpired after {self.timeout_s:.1f}s"

    def _run_pytest(self, cwd: Path, rel_tests: Sequence[str]) -> tuple[int, str]:
        if not rel_tests:
            return 0, "no regression tests configured"
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", *rel_tests, "-q"],
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_s,
                check=False,
            )
            out = "\n".join(p for p in (proc.stdout, proc.stderr) if p).strip()
            return int(proc.returncode), out
        except subprocess.TimeoutExpired:
            return -2, f"pytest timeout after {self.timeout_s:.1f}s"

    def mend_and_prove(
        self,
        *,
        target_relpath: str,
        patched_source: str,
        poc_script: str,
        regression_tests: Sequence[str] = (),
        require_zero_cwes: bool = True,
        apply_to_workspace: bool = False,
    ) -> CodeMenderReceipt:
        """Verify PoC failure pre-fix and PoC + AST + regression pass post-fix in isolation."""
        target = (self.workspace_root / target_relpath).resolve()
        try:
            rel = target.relative_to(self.workspace_root).as_posix()
        except ValueError:
            return CodeMenderReceipt(
                success=False,
                applied=False,
                phase_reached="path_guard",
                target_relpath=target_relpath,
                before_cwe_count=0,
                after_cwe_count=0,
                poc_pre_exit=-1,
                poc_post_exit=-1,
                regression_exit=-1,
                receipt_sha256="",
                detail="Target path escapes workspace root.",
            )

        if not target.is_file():
            return CodeMenderReceipt(
                success=False,
                applied=False,
                phase_reached="locate",
                target_relpath=rel,
                before_cwe_count=0,
                after_cwe_count=0,
                poc_pre_exit=-1,
                poc_post_exit=-1,
                regression_exit=-1,
                receipt_sha256="",
                detail=f"Target file does not exist: {rel}",
            )

        orig_source = target.read_text(encoding="utf-8", errors="replace")
        before_cwes = tuple(scan_python_cwes(orig_source))
        after_cwes = tuple(scan_python_cwes(patched_source))

        # Validate patched_source AST before touching disk anywhere.
        if any(f.cwe_id == "SYNTAX" for f in after_cwes):
            return CodeMenderReceipt(
                success=False,
                applied=False,
                phase_reached="ast_syntax",
                target_relpath=rel,
                before_cwe_count=len(before_cwes),
                after_cwe_count=len(after_cwes),
                poc_pre_exit=-1,
                poc_post_exit=-1,
                regression_exit=-1,
                receipt_sha256="",
                findings_before=before_cwes,
                findings_after=after_cwes,
                detail="Candidate patch failed AST syntax parsing.",
            )

        with tempfile.TemporaryDirectory() as tmp:
            mirror = Path(tmp) / "mirror"
            shutil.copytree(
                self.workspace_root,
                mirror,
                ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache"),
            )
            poc_path = mirror / "__saleha_poc__.py"
            poc_path.write_text(poc_script.strip() + "\n", encoding="utf-8")

            # Phase RED: PoC MUST fail (exit_code != 0) on unmodified source.
            pre_exit, pre_out = self._run_script(mirror, "__saleha_poc__.py")
            if pre_exit == 0:
                return CodeMenderReceipt(
                    success=False,
                    applied=False,
                    phase_reached="red_poc_rejected",
                    target_relpath=rel,
                    before_cwe_count=len(before_cwes),
                    after_cwe_count=len(after_cwes),
                    poc_pre_exit=pre_exit,
                    poc_post_exit=-1,
                    regression_exit=-1,
                    receipt_sha256="",
                    findings_before=before_cwes,
                    findings_after=after_cwes,
                    detail="Vacuous PoC: passed (exit 0) on unmodified code.",
                )

            # Phase GREEN: write patch to isolated mirror only and test.
            (mirror / rel).write_text(patched_source, encoding="utf-8")
            post_exit, post_out = self._run_script(mirror, "__saleha_poc__.py")
            reg_exit, reg_out = self._run_pytest(mirror, regression_tests)

            cwe_gate_ok = (len(after_cwes) == 0) if require_zero_cwes else (
                len(after_cwes) <= len(before_cwes)
            )
            all_ok = (post_exit == 0) and (reg_exit == 0) and cwe_gate_ok

            digest_input = (
                f"{rel}|{hashlib.sha256(orig_source.encode()).hexdigest()}|"
                f"{hashlib.sha256(patched_source.encode()).hexdigest()}|"
                f"{pre_exit}->{post_exit}|{reg_exit}|{len(before_cwes)}->{len(after_cwes)}"
            )
            receipt_sha = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()

            applied = False
            if all_ok and apply_to_workspace:
                target.write_text(patched_source, encoding="utf-8")
                applied = True

            detail_parts = []
            if post_exit != 0:
                detail_parts.append(f"post-fix PoC failed ({post_exit}): {post_out[:200]}")
            if reg_exit != 0:
                detail_parts.append(f"regression failed ({reg_exit}): {reg_out[:200]}")
            if not cwe_gate_ok:
                detail_parts.append(f"remaining CWEs: {[f.cwe_id for f in after_cwes]}")
            if not detail_parts:
                detail_parts.append(
                    f"Red PoC exit {pre_exit} -> Green exit 0; "
                    f"CWEs {len(before_cwes)}->{len(after_cwes)}"
                )

            return CodeMenderReceipt(
                success=all_ok,
                applied=applied,
                phase_reached="verified" if all_ok else "post_fix_gate_failed",
                target_relpath=rel,
                before_cwe_count=len(before_cwes),
                after_cwe_count=len(after_cwes),
                poc_pre_exit=pre_exit,
                poc_post_exit=post_exit,
                regression_exit=reg_exit,
                receipt_sha256=receipt_sha,
                findings_before=before_cwes,
                findings_after=after_cwes,
                detail="; ".join(detail_parts),
            )
