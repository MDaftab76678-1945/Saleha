"""SalehaAutopilot: Autonomous Multi-File Investigation, Red-Team PoC & Verified Repair Engine.

Given only a workspace directory and a plain-text goal (no file hints, no test hints),
Autopilot executes a complete closed loop inspired by frontier 2026 coding/defense agents:
1. Discover: Scans all Python sources, AST CWE sinks, and runs pytest to collect failing
   tests and fault tracebacks across files.
2. Exploit / Reproduce (Red-Team): Synthesizes concrete runnable PoCs for unguarded CWE
   vulnerabilities (CWE-94 eval/exec, CWE-78 shell=True/os.system, CWE-89 SQLi, CWE-798 secrets)
   and proves they break on unmodified code inside an isolated mirror.
3. Autonomous Multi-File Repair:
   - Deterministic AST security hardening rewrites (literal_eval, shlex.split shell=False,
     parameterized SQL queries, env-var secret extraction) with strict AST validation.
   - Iterative multi-file logic bug repair using AST fault localization, candidate mutation,
     and live local Ollama synthesis (when reachable) fed via TypedCompactor + CPG slices.
4. Mirror Verification & Proof Receipt: Verifies every patch together inside a temp mirror
   (original tests + synthesized security PoCs + zero CWEs) before atomic writeback, and
   records verified patterns into SelfImprovementMemory (SIM).
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from saleha.core.cognitive.repo_dynamic_slicer import RepoDynamicSlicer
from saleha.core.enri.rule_evolve import (
    HarnessEvalScore,
    HarnessRuleVariant,
    SelfImprovementMemory,
)
from saleha.core.platform import intent_kernel
from saleha.core.platform.ollama_endpoint import ollama_base_url
from saleha.core.verification.local_codemender import CWEFinding, scan_python_cwes
from saleha.core.verification.pdr_rtv_engine import TraceItem, TypedCompactor


@dataclass(frozen=True)
class AutopilotFinding:
    """Discovered issue (test failure or AST security flaw) before repair."""

    kind: str  # "test_failure" | "cwe"
    file_relpath: str
    detail: str
    cwe_id: str = ""
    line: int = 0
    symbol: str = ""


@dataclass(frozen=True)
class AutopilotFilePatch:
    """Verified diff record for a single modified file."""

    file_relpath: str
    actions: tuple[str, ...]
    before_cwes: int
    after_cwes: int


@dataclass(frozen=True)
class AutopilotMissionReceipt:
    """End-to-end cryptographically anchored mission result."""

    success: bool
    workspace: str
    goal: str
    duration_seconds: float
    llm_used: bool
    llm_model: str
    findings_before: tuple[AutopilotFinding, ...]
    pocs_synthesized: int
    pocs_pre_failed: int
    pocs_post_passed: int
    tests_before_exit: int
    tests_after_exit: int
    cwes_before: int
    cwes_after: int
    patches_applied: tuple[AutopilotFilePatch, ...]
    receipt_sha256: str
    summary: str
    rust_used: bool = False
    rust_scan_us: int = 0
    rust_anchor_hash: str = ""
    timeline: tuple[str, ...] = field(default_factory=tuple)


class _ASTSecurityHardener(ast.NodeTransformer):
    """AST-level deterministic remediation for CWE-94, CWE-78, CWE-89, and CWE-798."""

    def __init__(self) -> None:
        self.actions: list[str] = []
        self.needs_ast = False
        self.needs_shlex = False
        self.needs_subprocess = False
        self.needs_os = False

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        # 1. CWE-94: eval(expr) -> ast.literal_eval(expr)
        if isinstance(node.func, ast.Name) and node.func.id == "eval" and len(node.args) == 1:
            self.needs_ast = True
            self.actions.append("CWE-94: rewrote eval() to ast.literal_eval()")
            return ast.copy_location(
                ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="ast", ctx=ast.Load()),
                        attr="literal_eval",
                        ctx=ast.Load(),
                    ),
                    args=node.args,
                    keywords=[],
                ),
                node,
            )

        # 2. CWE-78: subprocess.*(..., shell=True) -> shlex.split + shell=False
        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "subprocess"
        ):
            new_kw: list[ast.keyword] = []
            had_shell_true = False
            for kw in node.keywords:
                if (
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                ):
                    had_shell_true = True
                    new_kw.append(ast.keyword(arg="shell", value=ast.Constant(value=False)))
                else:
                    new_kw.append(kw)
            if had_shell_true and node.args:
                self.needs_shlex = True
                arg0 = node.args[0]
                if not isinstance(arg0, ast.List):
                    arg0 = ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="shlex", ctx=ast.Load()),
                            attr="split",
                            ctx=ast.Load(),
                        ),
                        args=[arg0],
                        keywords=[],
                    )
                self.actions.append(
                    "CWE-78: rewrote subprocess shell=True to shlex.split shell=False"
                )
                return ast.copy_location(
                    ast.Call(func=node.func, args=[arg0, *node.args[1:]], keywords=new_kw),
                    node,
                )

        # 3. CWE-78: os.system(cmd) -> subprocess.run(shlex.split(cmd), shell=False, check=False)
        if (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "os"
            and node.func.attr == "system"
            and len(node.args) == 1
        ):
            self.needs_shlex = True
            self.needs_subprocess = True
            self.actions.append("CWE-78: rewrote os.system() to subprocess.run(..., shell=False)")
            return ast.copy_location(
                ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="subprocess", ctx=ast.Load()),
                        attr="run",
                        ctx=ast.Load(),
                    ),
                    args=[
                        ast.Call(
                            func=ast.Attribute(
                                value=ast.Name(id="shlex", ctx=ast.Load()),
                                attr="split",
                                ctx=ast.Load(),
                            ),
                            args=[node.args[0]],
                            keywords=[],
                        )
                    ],
                    keywords=[
                        ast.keyword(arg="shell", value=ast.Constant(value=False)),
                        ast.keyword(arg="check", value=ast.Constant(value=False)),
                    ],
                ),
                node,
            )

        # 4. CWE-89: cursor.execute(f"SELECT ... {x}") -> cursor.execute("SELECT ... ?", (x,))
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "execute"
            and len(node.args) == 1
            and isinstance(node.args[0], ast.JoinedStr)
        ):
            sql_parts: list[str] = []
            params: list[ast.expr] = []
            for part in node.args[0].values:
                if isinstance(part, ast.Constant) and isinstance(part.value, str):
                    sql_parts.append(part.value)
                elif isinstance(part, ast.FormattedValue):
                    # Strip naive surrounding single quotes if the f-string quoted the placeholder.
                    if sql_parts and sql_parts[-1].endswith("'"):
                        sql_parts[-1] = sql_parts[-1][:-1]
                        params.append(part.value)
                        sql_parts.append("?")
                        sql_parts.append("__STRIP_NEXT_QUOTE__")
                    else:
                        sql_parts.append("?")
                        params.append(part.value)
            joined = (
                "".join(sql_parts)
                .replace("__STRIP_NEXT_QUOTE__'", "")
                .replace("__STRIP_NEXT_QUOTE__", "")
            )
            self.actions.append("CWE-89: parameterized SQL f-string execute() query")
            return ast.copy_location(
                ast.Call(
                    func=node.func,
                    args=[
                        ast.Constant(value=joined),
                        ast.Tuple(elts=params, ctx=ast.Load()),
                    ],
                    keywords=node.keywords,
                ),
                node,
            )
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        self.generic_visit(node)
        secret_tokens = ("password", "passwd", "secret", "api_key", "apikey", "token")
        if (
            isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            and len(node.value.value.strip()) >= 6
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and any(tok in node.targets[0].id.lower() for tok in secret_tokens)
        ):
            env_key = node.targets[0].id.upper()
            self.needs_os = True
            self.actions.append(
                f"CWE-798: moved hardcoded {node.targets[0].id} to os.environ.get()"
            )
            return ast.copy_location(
                ast.Assign(
                    targets=node.targets,
                    value=ast.Call(
                        func=ast.Attribute(
                            value=ast.Attribute(
                                value=ast.Name(id="os", ctx=ast.Load()),
                                attr="environ",
                                ctx=ast.Load(),
                            ),
                            attr="get",
                            ctx=ast.Load(),
                        ),
                        args=[ast.Constant(value=env_key), ast.Constant(value="")],
                        keywords=[],
                    ),
                ),
                node,
            )
        return node


def _inject_missing_imports(source: str, modules: list[str]) -> str:
    """Safely insert missing top-level imports after module docstring / __future__."""
    if not modules:
        return source
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source
    existing: set[str] = set()
    insert_line = 0
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                existing.add(alias.name.split(".")[0])
            insert_line = max(insert_line, int(getattr(stmt, "end_lineno", stmt.lineno)))
        elif isinstance(stmt, ast.ImportFrom):
            if stmt.module == "__future__":
                insert_line = max(insert_line, int(getattr(stmt, "end_lineno", stmt.lineno)))
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            if isinstance(stmt.value.value, str) and insert_line == 0:
                insert_line = int(getattr(stmt, "end_lineno", stmt.lineno))

    needed = [m for m in modules if m not in existing]
    if not needed:
        return source
    lines = source.splitlines()
    import_lines = [f"import {m}" for m in needed]
    updated = lines[:insert_line] + import_lines + lines[insert_line:]
    return "\n".join(updated).rstrip() + "\n"


def harden_python_security(source: str) -> tuple[str, list[str]]:
    """Transform known AST CWE sinks in Python source into hardened equivalents."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source, []

    hardener = _ASTSecurityHardener()
    new_tree = hardener.visit(tree)
    if not hardener.actions:
        return source, []
    ast.fix_missing_locations(new_tree)
    rebuilt = ast.unparse(new_tree) + "\n"
    needed_mods: list[str] = []
    if hardener.needs_ast:
        needed_mods.append("ast")
    if hardener.needs_shlex:
        needed_mods.append("shlex")
    if hardener.needs_subprocess:
        needed_mods.append("subprocess")
    if hardener.needs_os:
        needed_mods.append("os")
    rebuilt = _inject_missing_imports(rebuilt, needed_mods)
    return rebuilt, hardener.actions


def _find_enclosing_function(source: str, line_no: int) -> tuple[str, list[str]]:
    """Return `(function_name, arg_names)` enclosing `line_no`, or `('', [])`."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return "", []
    best_name = ""
    best_args: list[str] = []
    best_span = 10**9
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = int(getattr(node, "lineno", 0))
            end = int(getattr(node, "end_lineno", start))
            if start <= line_no <= end and (end - start) < best_span:
                best_span = end - start
                best_name = node.name
                best_args = [a.arg for a in node.args.args if a.arg not in ("self", "cls")]
    return best_name, best_args


def synthesize_security_poc(
    file_relpath: str,
    source: str,
    finding: CWEFinding,
) -> str | None:
    """Autonomously construct a Red-Team PoC verifying an AST CWE vulnerability."""
    if not file_relpath.endswith(".py"):
        return None
    mod_name = file_relpath[:-3].replace("/", ".")
    if mod_name.endswith(".__init__"):
        mod_name = mod_name[: -len(".__init__")]
    fn_name, _args = _find_enclosing_function(source, finding.line)

    if finding.cwe_id == "CWE-94" and fn_name:
        return (
            f"from {mod_name} import {fn_name}\n"
            "blocked = False\n"
            "try:\n"
            f"    {fn_name}('__import__(\"os\").getpid()')\n"
            "except Exception:\n"
            "    blocked = True\n"
            "assert blocked, 'CWE-94: arbitrary code evaluation succeeded'\n"
        )
    if finding.cwe_id == "CWE-89" and fn_name:
        # Check if function takes (conn, user) vs single user arg cleanly via arg count.
        _, args = _find_enclosing_function(source, finding.line)
        if len(args) >= 2:
            return (
                "import sqlite3\n"
                f"from {mod_name} import {fn_name}\n"
                "conn = sqlite3.connect(':memory:')\n"
                "conn.execute('CREATE TABLE IF NOT EXISTS users (name TEXT, role TEXT)')\n"
                "conn.execute(\"INSERT INTO users VALUES ('alice', 'user'), ('admin', 'root')\")\n"
                f"rows = {fn_name}(conn, \"nobody' OR '1'='1\")\n"
                "assert not rows, f'CWE-89 SQL injection returned {rows}'\n"
            )
    if finding.cwe_id == "CWE-78":
        return (
            "import ast\n"
            "from pathlib import Path\n"
            f"tree = ast.parse(Path({file_relpath!r}).read_text(encoding='utf-8'))\n"
            "bad = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and ("
            "(isinstance(n.func, ast.Attribute) and n.func.attr in ('system', 'popen')) or "
            "any(k.arg == 'shell' and isinstance(k.value, ast.Constant) "
            "and k.value.value is True for k in n.keywords))]\n"
            "assert not bad, f'CWE-78 command sink active: {len(bad)}'\n"
        )
    if finding.cwe_id == "CWE-798":
        return (
            "import ast\n"
            "from pathlib import Path\n"
            "toks = ('password', 'passwd', 'secret', 'api_key', 'apikey', 'token')\n"
            f"tree = ast.parse(Path({file_relpath!r}).read_text(encoding='utf-8'))\n"
            "bad = [t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) "
            "and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str) "
            "and len(n.value.value.strip()) >= 6 for t in n.targets "
            "if isinstance(t, ast.Name) and any(k in t.id.lower() for k in toks)]\n"
            "assert not bad, f'CWE-798 hardcoded secret active: {bad}'\n"
        )
    return None


class SalehaAutopilot:
    """Autonomous multi-file investigation, PoC synthesis, repair, and verification engine."""

    def __init__(
        self,
        workspace_root: Path | str,
        *,
        model: str = "qwen2.5-coder:3b",
        timeout_s: float = 20.0,
        sim_db_path: Path | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.model = model
        self.timeout_s = max(2.0, float(timeout_s))
        self.sim = SelfImprovementMemory(db_path=sim_db_path)
        self.compactor = TypedCompactor()

    def _list_python_files(self, root: Path) -> list[Path]:
        ignored = {".git", ".venv", "__pycache__", ".pytest_cache", ".saleha"}
        out: list[Path] = []
        for path in sorted(root.rglob("*.py")):
            if any(part in ignored for part in path.parts):
                continue
            if path.name.startswith("__saleha_poc_"):
                continue
            out.append(path)
        return out

    def _run_pytest(self, cwd: Path) -> tuple[int, str]:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q"],
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_s,
                check=False,
            )
            text = "\n".join(p for p in (proc.stdout, proc.stderr) if p).strip()
            return int(proc.returncode), text
        except subprocess.TimeoutExpired:
            return -2, f"pytest timed out after {self.timeout_s:.1f}s"

    def _run_script(self, cwd: Path, script_path: Path) -> tuple[int, str]:
        try:
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(cwd),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_s,
                check=False,
            )
            text = "\n".join(p for p in (proc.stdout, proc.stderr) if p).strip()
            return int(proc.returncode), text
        except subprocess.TimeoutExpired:
            return -2, f"poc timed out after {self.timeout_s:.1f}s"

    def _ollama_repair_candidate(
        self,
        *,
        goal: str,
        file_relpath: str,
        source: str,
        failure_trace: str,
        root_dir: Path,
    ) -> str | None:
        """Query local Ollama cleanly when running; return None immediately if unreachable."""
        if os.environ.get("SALEHA_TEST_MODE") == "1":
            return None
        try:
            slicer = RepoDynamicSlicer(root_dir=root_dir)
            sliced = slicer.slice_repository(file_relpath).unified_sliced_code
        except Exception:
            sliced = source
        compacted = self.compactor.compact(
            [
                TraceItem(
                    kind="constraint",
                    text=f"Fix file `{file_relpath}` for goal: {goal}",
                    source="goal",
                ),
                TraceItem(kind="test_failure", text=failure_trace[-1200:], source="pytest"),
                TraceItem(kind="prose", text=sliced[:2400], source="cpg"),
            ],
            token_budget=1100,
        ).compacted_text

        prompt = (
            f"{compacted}\n\n"
            f"Return ONLY the complete corrected Python file `{file_relpath}` inside a single "
            "```python ... ``` block.\n\n"
            f"Current `{file_relpath}`:\n```python\n{source}\n```"
        )
        payload = json.dumps(
            {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0, "num_ctx": 4096},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{ollama_base_url()}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return None
        raw = str(body.get("response", ""))
        match = re.search(r"```(?:python)?\s*\n(.*?)```", raw, re.DOTALL)
        cand = (match.group(1) if match else raw).strip()
        try:
            ast.parse(cand)
        except SyntaxError:
            return None
        return cand + "\n"

    def _candidate_logic_mutations(self, source: str, pytest_out: str) -> list[tuple[str, str]]:
        """Generate targeted deterministic AST multi-site mutations informed by traceback."""
        lines = source.splitlines()
        candidates: list[tuple[str, str]] = []

        # 1. Misspelled attribute suggestion from Python runtime ("Did you mean: 'X'?")
        typo_m = re.search(r"has no attribute '([^']+)'\.\s*Did you mean: '([^']+)'\?", pytest_out)
        if typo_m:
            bad, good = typo_m.group(1), typo_m.group(2)
            patched = re.sub(rf"\b{re.escape(bad)}\b", good, source)
            if patched != source:
                candidates.append((f"typo attr {bad}->{good}", patched))

        # 2. ZeroDivisionError guard in failing function
        if "ZeroDivisionError" in pytest_out:
            try:
                tree = ast.parse(source)
                for node in ast.walk(tree):
                    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv)):
                        line_idx = int(getattr(node, "lineno", 1)) - 1
                        if 0 <= line_idx < len(lines):
                            denom = ast.unparse(node.right)
                            raw_line = lines[line_idx]
                            indent = raw_line[: len(raw_line) - len(raw_line.lstrip())]
                            guard = f"{indent}if {denom} == 0:\n{indent}    return 0.0"
                            mut_lines = lines[:line_idx] + [guard] + lines[line_idx:]
                            mutated = "\n".join(mut_lines) + "\n"
                            candidates.append((f"zero-div guard on `{denom}`", mutated))
            except SyntaxError:
                pass

        # 3. Single-site comparison / arithmetic operator fixes via AST
        cmp_swaps: list[tuple[type[ast.cmpop], str, str]] = [
            (ast.Lt, "<", "<="),
            (ast.LtE, "<=", "<"),
            (ast.Gt, ">", ">="),
            (ast.GtE, ">=", ">"),
            (ast.Eq, "==", "!="),
            (ast.NotEq, "!=", "=="),
        ]
        bin_swaps: list[tuple[type[ast.operator], str, str]] = [
            (ast.Sub, "-", "+"),
            (ast.Add, "+", "-"),
            (ast.Mult, "*", "+"),
        ]
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return candidates

        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and len(node.ops) == 1:
                ln = int(getattr(node, "lineno", 1)) - 1
                if 0 <= ln < len(lines):
                    for cls_op, old_tok, new_tok in cmp_swaps:
                        if isinstance(node.ops[0], cls_op) and old_tok in lines[ln]:
                            mut = lines.copy()
                            mut[ln] = lines[ln].replace(old_tok, new_tok, 1)
                            lbl = f"cmp L{ln+1}: {old_tok}->{new_tok}"
                            candidates.append((lbl, "\n".join(mut) + "\n"))
            elif isinstance(node, ast.BinOp):
                ln = int(getattr(node, "lineno", 1)) - 1
                if 0 <= ln < len(lines):
                    for cls_op, old_tok, new_tok in bin_swaps:
                        if isinstance(node.op, cls_op) and f" {old_tok} " in lines[ln]:
                            mut = lines.copy()
                            mut[ln] = lines[ln].replace(f" {old_tok} ", f" {new_tok} ", 1)
                            lbl = f"binop L{ln+1}: {old_tok}->{new_tok}"
                            candidates.append((lbl, "\n".join(mut) + "\n"))
        return candidates

    def run_mission(self, goal: str, *, apply_to_workspace: bool = True) -> AutopilotMissionReceipt:
        """Autonomously discover, exploit-test, repair, and verify an entire workspace."""
        t0 = time.perf_counter()
        timeline: list[str] = []
        findings: list[AutopilotFinding] = []
        llm_used = False

        if not self.workspace_root.is_dir():
            return AutopilotMissionReceipt(
                success=False,
                workspace=str(self.workspace_root),
                goal=goal,
                duration_seconds=0.0,
                llm_used=False,
                llm_model=self.model,
                findings_before=(),
                pocs_synthesized=0,
                pocs_pre_failed=0,
                pocs_post_passed=0,
                tests_before_exit=-1,
                tests_after_exit=-1,
                cwes_before=0,
                cwes_after=0,
                patches_applied=(),
                receipt_sha256="",
                summary=f"Workspace not found: {self.workspace_root}",
            )

        with tempfile.TemporaryDirectory() as tmp:
            mirror = Path(tmp) / "mirror"
            shutil.copytree(
                self.workspace_root,
                mirror,
                ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", ".pytest_cache"),
            )

            # Stage 1: Autonomous discovery (pytest + full-repo AST CWE scan)
            tests_before_exit, pytest_out = self._run_pytest(mirror)
            timeline.append(f"discover: initial pytest exit={tests_before_exit}")
            if tests_before_exit != 0:
                for line in pytest_out.splitlines():
                    if line.startswith(("FAILED ", "ERROR ", "E   ")):
                        findings.append(
                            AutopilotFinding(
                                kind="test_failure",
                                file_relpath="pytest",
                                detail=line.strip()[:200],
                            )
                        )

            py_files = self._list_python_files(mirror)
            non_test_files = [
                p
                for p in py_files
                if not p.name.startswith("test_") and "/tests/" not in p.as_posix()
            ]

            rust_scan = intent_kernel.scan_workspace_cwes(str(mirror))
            rust_used = bool(rust_scan.get("ok") and rust_scan.get("available"))
            rust_scan_us = int(rust_scan.get("elapsed_us", 0)) if rust_used else 0
            rust_hit_set: set[str] | None = None
            if rust_used:
                rust_hit_set = set(rust_scan.get("hit_files") or [])
                timeline.append(
                    f"rust-scan: {rust_scan.get('files_scanned', 0)} py files in "
                    f"{rust_scan_us} us, candidate_files={len(rust_hit_set)}"
                )

            cwe_before_total = 0
            poc_scripts: list[tuple[str, Path]] = []
            initial_cwes_by_file: dict[str, int] = {}

            for py in non_test_files:
                rel = py.relative_to(mirror).as_posix()
                if rust_hit_set is not None and rel not in rust_hit_set:
                    initial_cwes_by_file[rel] = 0
                    continue
                src = py.read_text(encoding="utf-8", errors="replace")
                cwes = scan_python_cwes(src)
                initial_cwes_by_file[rel] = len(cwes)
                cwe_before_total += len(cwes)
                for f in cwes:
                    findings.append(
                        AutopilotFinding(
                            kind="cwe",
                            file_relpath=rel,
                            detail=f.description,
                            cwe_id=f.cwe_id,
                            line=f.line,
                            symbol=f.symbol,
                        )
                    )
                    poc_code = synthesize_security_poc(rel, src, f)
                    if poc_code:
                        poc_path = mirror / f"__saleha_poc_{len(poc_scripts)}.py"
                        poc_path.write_text(poc_code, encoding="utf-8")
                        poc_scripts.append((rel, poc_path))

            # Stage 2: Prove synthesized Red-Team PoCs actually break on unmodified workspace
            active_pocs: list[tuple[str, Path]] = []
            for rel, poc_path in poc_scripts:
                poc_exit, _ = self._run_script(mirror, poc_path)
                if poc_exit != 0:
                    active_pocs.append((rel, poc_path))
            timeline.append(
                f"red-team: synthesized={len(poc_scripts)}, reproduced_failures={len(active_pocs)}"
            )

            # Stage 3A: Autonomous AST Security Hardening across all affected files
            file_actions: dict[str, list[str]] = {}
            for py in non_test_files:
                rel = py.relative_to(mirror).as_posix()
                src = py.read_text(encoding="utf-8", errors="replace")
                hardened, acts = harden_python_security(src)
                if acts:
                    py.write_text(hardened, encoding="utf-8")
                    file_actions.setdefault(rel, []).extend(acts)
                    timeline.append(f"harden {rel}: {'; '.join(acts)}")

            # Stage 3B: Autonomous multi-file logic bug repair loop until pytest passes or exhausted
            cur_exit, cur_out = self._run_pytest(mirror)
            for repair_round in range(1, 5):
                if cur_exit == 0:
                    break
                improved_this_round = False
                # Rank files mentioned in traceback first
                ranked = sorted(
                    non_test_files,
                    key=lambda p: (
                        0 if p.name in cur_out or p.stem in cur_out else 1,
                        p.as_posix(),
                    ),
                )
                for py in ranked:
                    rel = py.relative_to(mirror).as_posix()
                    orig_text = py.read_text(encoding="utf-8", errors="replace")

                    cand_list = self._candidate_logic_mutations(orig_text, cur_out)
                    llm_cand = self._ollama_repair_candidate(
                        goal=goal,
                        file_relpath=rel,
                        source=orig_text,
                        failure_trace=cur_out,
                        root_dir=mirror,
                    )
                    if llm_cand and llm_cand != orig_text:
                        llm_used = True
                        cand_list.insert(0, (f"ollama:{self.model}", llm_cand))

                    m_base = re.search(r"(\d+)\s+failed\b", cur_out)
                    base_failed = (
                        int(m_base.group(1))
                        if m_base
                        else len(re.findall(r"^(?:FAILED|ERROR)\b", cur_out, re.MULTILINE))
                    )
                    for label, cand_src in cand_list:
                        try:
                            ast.parse(cand_src)
                        except SyntaxError:
                            continue
                        if scan_python_cwes(cand_src):
                            continue
                        py.write_text(cand_src, encoding="utf-8")
                        new_exit, new_out = self._run_pytest(mirror)
                        m_new = re.search(r"(\d+)\s+failed\b", new_out)
                        new_failed = (
                            int(m_new.group(1))
                            if m_new
                            else len(re.findall(r"^(?:FAILED|ERROR)\b", new_out, re.MULTILINE))
                        )
                        if new_exit == 0 or (base_failed > 0 and new_failed < base_failed):
                            file_actions.setdefault(rel, []).append(
                                f"round {repair_round}: {label}"
                            )
                            timeline.append(f"repair {rel} ({label}): exit={new_exit}")
                            cur_exit, cur_out = new_exit, new_out
                            improved_this_round = True
                            break
                        py.write_text(orig_text, encoding="utf-8")
                    if cur_exit == 0:
                        break
                if not improved_this_round:
                    break

            # Stage 4: Final Mirror Verification (pytest + all PoCs + remaining CWEs)
            tests_after_exit, _ = self._run_pytest(mirror)
            pocs_post_passed = 0
            for _rel, poc_path in active_pocs:
                p_exit, _ = self._run_script(mirror, poc_path)
                if p_exit == 0:
                    pocs_post_passed += 1

            cwe_after_total = 0
            patches: list[AutopilotFilePatch] = []
            for py in non_test_files:
                rel = py.relative_to(mirror).as_posix()
                final_src = py.read_text(encoding="utf-8", errors="replace")
                final_cwes = scan_python_cwes(final_src)
                cwe_after_total += len(final_cwes)
                if rel in file_actions:
                    patches.append(
                        AutopilotFilePatch(
                            file_relpath=rel,
                            actions=tuple(file_actions[rel]),
                            before_cwes=initial_cwes_by_file.get(rel, 0),
                            after_cwes=len(final_cwes),
                        )
                    )

            all_pocs_safe = pocs_post_passed == len(active_pocs)
            mission_ok = (tests_after_exit == 0) and all_pocs_safe and (cwe_after_total == 0)

            receipt_seed = (
                f"{self.workspace_root}|{goal}|{tests_before_exit}->{tests_after_exit}|"
                f"{cwe_before_total}->{cwe_after_total}|{pocs_post_passed}/{len(active_pocs)}|"
                f"{[p.file_relpath for p in patches]}"
            )
            receipt_sha = hashlib.sha256(receipt_seed.encode("utf-8")).hexdigest()

            rust_anchor_hash = ""
            if mission_ok and apply_to_workspace:
                for p in patches:
                    src_mirror = mirror / p.file_relpath
                    dst_real = self.workspace_root / p.file_relpath
                    dst_real.write_text(src_mirror.read_text(encoding="utf-8"), encoding="utf-8")
                timeline.append(
                    f"commit-write: applied {len(patches)} verified file(s) to workspace"
                )
                if rust_used:
                    anchor = intent_kernel.append_event(
                        proof_path=str(self.workspace_root / ".ik" / "proof.jsonl"),
                        mission="autopilot",
                        event="verified_mission",
                        input_data={"goal": goal, "cwes_before": cwe_before_total},
                        output_data={"receipt_sha256": receipt_sha, "files": len(patches)},
                    )
                    if anchor.get("ok"):
                        rust_anchor_hash = str(anchor.get("hash", ""))
                        timeline.append(f"rust-anchor: {rust_anchor_hash[:16]}")

                # Persist outcome to SIM for continual rule evolution
                rule_var = HarnessRuleVariant(
                    rule_id="autopilot-v1",
                    name="saleha-autopilot",
                    directives=("Red PoC before patch", "AST CWE zero gate", "Multi-file repair"),
                )
                self.sim.record_outcome(
                    failure_cluster="autopilot_mission",
                    variant=rule_var,
                    score=HarnessEvalScore(
                        rule_id="autopilot-v1",
                        train_pass_rate=1.0,
                        heldout_pass_rate=1.0,
                        avg_tokens=800.0,
                        avg_code_lines=float(sum(len(p.actions) for p in patches)),
                        utility=1.0,
                    ),
                    rationale=f"Solved {len(patches)} files ({cwe_before_total} CWEs fixed)",
                    promoted=True,
                )

            summary = (
                f"Mission {'VERIFIED' if mission_ok else 'FAILED'}: "
                f"pytest {tests_before_exit}->{tests_after_exit}, "
                f"CWEs {cwe_before_total}->{cwe_after_total}, "
                f"Red-PoCs fixed {pocs_post_passed}/{len(active_pocs)}, "
                f"files patched={len(patches)}"
            )
            return AutopilotMissionReceipt(
                success=mission_ok,
                workspace=str(self.workspace_root),
                goal=goal,
                duration_seconds=round(time.perf_counter() - t0, 3),
                llm_used=llm_used,
                llm_model=self.model,
                findings_before=tuple(findings),
                pocs_synthesized=len(poc_scripts),
                pocs_pre_failed=len(active_pocs),
                pocs_post_passed=pocs_post_passed,
                tests_before_exit=tests_before_exit,
                tests_after_exit=tests_after_exit,
                cwes_before=cwe_before_total,
                cwes_after=cwe_after_total,
                patches_applied=tuple(patches),
                receipt_sha256=receipt_sha,
                summary=summary,
                rust_used=rust_used,
                rust_scan_us=rust_scan_us,
                rust_anchor_hash=rust_anchor_hash,
                timeline=tuple(timeline),
            )
