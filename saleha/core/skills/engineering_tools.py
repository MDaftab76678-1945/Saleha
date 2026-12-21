"""Production Engineering-Level Tool Suite for Saleha Agents (6 Real Tools).

Every tool operates directly on real repositories, real Git history, real pytest,
real ruff, and real AST dependency graphs (no toy fixtures or stubs):
1. `repo_impact_analysis`: real AST reverse-import blast radius + mapped pytest targets.
2. `atomic_patch_and_test`: transactional edit + pytest/ruff gate + auto-rollback on fail.
3. `codebase_diagnostics`: structured JSON diagnostics from real `ruff check` + syntax.
4. `git_blame_range`: exact line-range commit hash, author, date, and message.
5. `dependency_audit`: detects Windows-hostile POSIX imports and import cycles in a package.
6. `dead_symbol_finder`: cross-file AST scan for unreferenced top-level functions/classes.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from saleha.core.skills.tool_calling import (
    ToolDefinition,
    ToolParameter,
    ToolRegistry,
    global_tool_registry,
)

_POSIX_ONLY_MODULES = frozenset({"resource", "fcntl", "termios", "pwd", "grp", "pty", "posix"})


def _module_name_for(root: Path, py_file: Path) -> str:
    rel = py_file.resolve().relative_to(root.resolve())
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _imports_in_file(py_file: Path) -> Set[str]:
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return set()
    mods: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def _classify_dependent_file(
    py: Path,
    root: Path,
    target_mod: str,
    target_stem: str,
) -> Optional[str]:
    mods = _imports_in_file(py)
    is_test = "tests" in py.parts and py.name.startswith("test_")
    if any(m == target_mod or m.startswith(target_mod + ".") for m in mods):
        return "test" if is_test else "importer"
    if "tests" in py.parts and py.name == f"test_{target_stem}.py":
        return "test"
    return None


def _tool_repo_impact_analysis(target_file: str, repo_root: str = ".") -> str:
    root = Path(repo_root).resolve()
    target = (root / target_file).resolve() if not Path(target_file).is_absolute() else Path(target_file).resolve()
    if not target.exists():
        return json.dumps({"ok": False, "error": f"File not found: {target_file}"})

    target_mod = _module_name_for(root, target)
    target_stem = target.stem
    importers: List[str] = []
    tests: List[str] = []
    scan_dirs = [d for d in (root / "saleha",) if d.exists()] or [root]

    for base in scan_dirs:
        for py in sorted(base.rglob("*.py")):
            if "__pycache__" in py.parts or py.resolve() == target:
                continue
            kind = _classify_dependent_file(py, root, target_mod, target_stem)
            if kind is None:
                continue
            rel = str(py.relative_to(root)).replace("\\", "/")
            (tests if kind == "test" else importers).append(rel)

    return json.dumps(
        {
            "ok": True,
            "module": target_mod,
            "importers_count": len(set(importers)),
            "importers": sorted(set(importers))[:40],
            "mapped_tests": sorted(set(tests))[:30],
        }
    )


def _tool_atomic_patch_and_test(
    file_path: str,
    target: str,
    replacement: str,
    pytest_target: str,
    run_ruff: bool = True,
) -> str:
    p = Path(file_path)
    if not p.exists() or not p.is_file():
        return json.dumps({"ok": False, "rolled_back": False, "error": f"File not found: {file_path}"})
    original = p.read_text(encoding="utf-8")
    matches = original.count(target)
    if matches != 1:
        return json.dumps(
            {
                "ok": False,
                "rolled_back": False,
                "error": f"Expected exactly 1 match for target, found {matches}",
            }
        )

    patched = original.replace(target, replacement, 1)
    p.write_text(patched, encoding="utf-8")

    def _rollback(reason: str, detail: str = "") -> str:
        p.write_text(original, encoding="utf-8")
        restored = p.read_text(encoding="utf-8") == original
        return json.dumps(
            {
                "ok": False,
                "rolled_back": restored,
                "reason": reason,
                "detail": detail[-800:],
            }
        )

    if run_ruff:
        lint = subprocess.run(
            [sys.executable, "-m", "ruff", "check", str(p)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            timeout=30,
        )
        if lint.returncode != 0:
            return _rollback("ruff_failed", lint.stdout + lint.stderr)

    test = subprocess.run(
        [sys.executable, "-m", "pytest", pytest_target, "-q"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=90,
    )
    if test.returncode != 0:
        return _rollback("pytest_failed", test.stdout + test.stderr)

    return json.dumps(
        {
            "ok": True,
            "rolled_back": False,
            "pytest_exit": test.returncode,
            "output_tail": (test.stdout + test.stderr).strip()[-600:],
        }
    )


def _tool_codebase_diagnostics(path: str, limit: int = 30) -> str:
    p = Path(path)
    if not p.exists():
        return json.dumps({"ok": False, "error": f"Path not found: {path}"})
    proc = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--output-format", "json", str(p)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=60,
    )
    items: List[Dict[str, Any]] = []
    try:
        raw = json.loads(proc.stdout) if proc.stdout.strip() else []
        for entry in raw[: max(1, int(limit))]:
            items.append(
                {
                    "file": entry.get("filename"),
                    "line": entry.get("location", {}).get("row"),
                    "code": entry.get("code"),
                    "message": entry.get("message"),
                }
            )
    except json.JSONDecodeError:
        return json.dumps({"ok": False, "error": proc.stderr.strip()[:400]})
    return json.dumps({"ok": len(items) == 0, "issue_count": len(items), "issues": items})


def _parse_blame_porcelain(stdout: str) -> List[Dict[str, str]]:
    commits: List[Dict[str, str]] = []
    seen: Set[str] = set()
    cur: Dict[str, str] = {}
    for line in stdout.splitlines():
        if line.startswith("\t"):
            continue
        parts = line.split()
        if parts and len(parts[0]) == 40 and all(c in "0123456789abcdef" for c in parts[0]):
            cur = {"sha": parts[0][:10]}
            continue
        if line.startswith("author ") and cur:
            cur["author"] = line[len("author ") :]
            continue
        if line.startswith("summary ") and cur:
            cur["summary"] = line[len("summary ") :]
            if cur["sha"] not in seen:
                seen.add(cur["sha"])
                commits.append(dict(cur))
            cur = {}
    return commits


def _tool_git_blame_range(file_path: str, start_line: int, end_line: int) -> str:
    proc = subprocess.run(
        ["git", "blame", "-L", f"{int(start_line)},{int(end_line)}", "--porcelain", "--", file_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=20,
    )
    if proc.returncode != 0:
        return json.dumps({"ok": False, "error": proc.stderr.strip()[:400]})
    return json.dumps({"ok": True, "commits": _parse_blame_porcelain(proc.stdout)})


def _tool_dependency_audit(package_dir: str, repo_root: str = ".") -> str:
    root = Path(repo_root).resolve()
    pkg = (root / package_dir).resolve() if not Path(package_dir).is_absolute() else Path(package_dir).resolve()
    if not pkg.exists():
        return json.dumps({"ok": False, "error": f"Package dir not found: {package_dir}"})

    posix_hits: List[str] = []
    graph: Dict[str, Set[str]] = {}
    py_files = [p for p in sorted(pkg.rglob("*.py")) if "__pycache__" not in p.parts]
    pkg_mods = {_module_name_for(root, p): p for p in py_files}

    for p in py_files:
        mod = _module_name_for(root, p)
        imports = _imports_in_file(p)
        graph[mod] = {m for m in imports if m in pkg_mods and m != mod}
        rel = str(p.relative_to(root)).replace("\\", "/")
        for m in sorted(imports):
            top = m.split(".", 1)[0]
            if top in _POSIX_ONLY_MODULES:
                posix_hits.append(f"{rel}: imports POSIX-only '{top}'")

    cycles: List[List[str]] = []
    visited: Set[str] = set()
    stack: List[str] = []

    def _dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        for nxt in sorted(graph.get(node, set())):
            if nxt in stack:
                cyc = stack[stack.index(nxt) :] + [nxt]
                if cyc not in cycles:
                    cycles.append(cyc)
            elif nxt not in visited:
                _dfs(nxt)
        stack.pop()

    for m in sorted(graph):
        if m not in visited:
            _dfs(m)

    return json.dumps(
        {
            "ok": (not posix_hits and not cycles),
            "files_audited": len(py_files),
            "posix_only_imports": posix_hits,
            "import_cycles": cycles,
        }
    )


def _collect_file_symbols(
    py_file: Path,
    pkg: Path,
    defs: Dict[str, str],
    ref_counts: Dict[str, int],
) -> None:
    try:
        tree = ast.parse(py_file.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return
    rel = str(py_file.relative_to(pkg)).replace("\\", "/")
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
            defs[node.name] = rel
            ref_counts.setdefault(node.name, 0)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            ref_counts[node.id] = ref_counts.get(node.id, 0) + 1
        elif isinstance(node, ast.Attribute):
            ref_counts[node.attr] = ref_counts.get(node.attr, 0) + 1
        elif isinstance(node, ast.alias):
            ref_counts[node.name] = ref_counts.get(node.name, 0) + 1


def _tool_dead_symbol_finder(package_dir: str) -> str:
    pkg = Path(package_dir).resolve()
    if not pkg.exists():
        return json.dumps({"ok": False, "error": f"Package dir not found: {package_dir}"})
    py_files = [p for p in sorted(pkg.rglob("*.py")) if "__pycache__" not in p.parts and p.name != "__init__.py"]
    defs: Dict[str, str] = {}
    ref_counts: Dict[str, int] = {}
    for p in py_files:
        _collect_file_symbols(p, pkg, defs, ref_counts)

    unreferenced = sorted(
        f"{fname}:{sym}" for sym, fname in defs.items() if ref_counts.get(sym, 0) == 0
    )
    return json.dumps(
        {
            "ok": True,
            "scope": "scanned_package_dir_only",
            "symbols_checked": len(defs),
            "unreferenced_symbols": unreferenced[:40],
        }
    )


def build_engineering_tool_definitions() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="repo_impact_analysis",
            description="Find all real AST importers and mapped pytest files for a changed module.",
            parameters=[
                ToolParameter("target_file", "string", "Relative or absolute path to Python file."),
                ToolParameter("repo_root", "string", "Repository root.", required=False, default="."),
            ],
            handler=_tool_repo_impact_analysis,
        ),
        ToolDefinition(
            name="atomic_patch_and_test",
            description="Edit one unique snippet, run ruff + pytest, and auto-rollback exact bytes on failure.",
            parameters=[
                ToolParameter("file_path", "string", "File path to edit."),
                ToolParameter("target", "string", "Unique text snippet to replace."),
                ToolParameter("replacement", "string", "Replacement text."),
                ToolParameter("pytest_target", "string", "Pytest file or dir to verify."),
                ToolParameter("run_ruff", "boolean", "Run ruff check before pytest.", required=False, default=True),
            ],
            handler=_tool_atomic_patch_and_test,
        ),
        ToolDefinition(
            name="codebase_diagnostics",
            description="Run real ruff JSON diagnostics on a file or directory.",
            parameters=[
                ToolParameter("path", "string", "File or directory path."),
                ToolParameter("limit", "integer", "Max issues returned.", required=False, default=30),
            ],
            handler=_tool_codebase_diagnostics,
        ),
        ToolDefinition(
            name="git_blame_range",
            description="Return real git commit SHA, author, and summary for a line range.",
            parameters=[
                ToolParameter("file_path", "string", "File path."),
                ToolParameter("start_line", "integer", "First line number."),
                ToolParameter("end_line", "integer", "Last line number."),
            ],
            handler=_tool_git_blame_range,
        ),
        ToolDefinition(
            name="dependency_audit",
            description="Audit package for Windows-hostile POSIX imports and internal import cycles.",
            parameters=[
                ToolParameter("package_dir", "string", "Package directory path."),
                ToolParameter("repo_root", "string", "Repository root.", required=False, default="."),
            ],
            handler=_tool_dependency_audit,
        ),
        ToolDefinition(
            name="dead_symbol_finder",
            description="Find top-level public symbols unreferenced within a package directory.",
            parameters=[ToolParameter("package_dir", "string", "Package directory path.")],
            handler=_tool_dead_symbol_finder,
        ),
    ]


def register_engineering_tools(registry: Optional[ToolRegistry] = None) -> list[str]:
    target = registry if registry is not None else global_tool_registry
    names: list[str] = []
    for tool_def in build_engineering_tool_definitions():
        target.register(tool_def)
        names.append(tool_def.name)
    return names
