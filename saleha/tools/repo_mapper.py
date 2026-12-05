"""Saleha Tools: Hybrid Rust + AST Graph-Ranked RepoMap (`RepoMapTool`).

Combines Saleha's compiled Rust indexer (`intent_kernel.index_workspace_symbols`)
with a pure-Python AST module & import dependency graph to rank critical files
by centrality + query relevance, fitting within small local LLM budgets.
"""

from __future__ import annotations

import ast
import os
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from saleha.tools.base import BaseTool, ToolResult

_SKIP_DIRS = frozenset({
    ".git", ".venv", ".venv_train", "__pycache__", "node_modules",
    "target", ".pytest_cache", ".ruff_cache", "dist", "build",
})


def _iter_python_files(root: Path, max_files: int = 400) -> List[Path]:
    found: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for fname in sorted(filenames):
            if fname.endswith(".py"):
                found.append(Path(dirpath) / fname)
                if len(found) >= max_files:
                    return found
    return found


def build_repo_dependency_graph(root_dir: str, max_files: int = 400) -> Dict[str, Any]:
    """Build symbol definitions, import edges, and reverse-importer blast radius."""
    root = Path(root_dir).resolve()
    py_files = _iter_python_files(root, max_files=max_files)
    mod_to_rel: Dict[str, str] = {}
    for p in py_files:
        rel = p.relative_to(root).as_posix()
        mod = rel[:-3].replace("/", ".")
        if mod.endswith(".__init__"):
            mod = mod[:-9]
        mod_to_rel[rel[:-3].replace("/", ".")] = rel
        mod_to_rel[mod] = rel

    symbols: Dict[str, List[str]] = {}
    imports: Dict[str, List[str]] = defaultdict(list)
    reverse_importers: Dict[str, Set[str]] = defaultdict(set)

    for p in py_files:
        rel = p.relative_to(root).as_posix()
        src = p.read_text(encoding="utf-8-sig", errors="replace")
        try:
            tree = ast.parse(src)
        except SyntaxError:
            symbols[rel] = []
            continue

        file_syms: List[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [
                    m.name for m in node.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("__")
                ][:5]
                sig = f"class {node.name}({', '.join(methods)})" if methods else f"class {node.name}"
                file_syms.append(sig)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args[:4]]
                file_syms.append(f"def {node.name}({', '.join(args)})")
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    target = mod_to_rel.get(alias.name)
                    if target and target != rel and target not in imports[rel]:
                        imports[rel].append(target)
                        reverse_importers[target].add(rel)
            elif isinstance(node, ast.ImportFrom) and node.module:
                target = mod_to_rel.get(node.module)
                if target and target != rel and target not in imports[rel]:
                    imports[rel].append(target)
                    reverse_importers[target].add(rel)
        symbols[rel] = file_syms

    return {
        "root": str(root),
        "files_count": len(py_files),
        "symbols": symbols,
        "imports": {k: sorted(v) for k, v in imports.items()},
        "reverse_importers": {k: sorted(v) for k, v in reverse_importers.items()},
    }


def build_repo_map(
    root_dir: str,
    goal: str = "",
    max_chars: int = 2400,
    use_rust: bool = True,
) -> Dict[str, Any]:
    """Generate a graph-ranked compressed RepoMap using Rust indexer + AST centrality."""
    rust_info: Dict[str, Any] = {"available": False, "elapsed_us": 0}
    if use_rust:
        try:
            from saleha.core.platform.intent_kernel import index_workspace_symbols
            r = index_workspace_symbols(root_dir, timeout=5.0)
            rust_info = {
                "available": bool(r.get("ok")),
                "elapsed_us": r.get("elapsed_us", 0),
                "total_defs": r.get("total_defs", 0),
            }
        except Exception:
            pass

    graph = build_repo_dependency_graph(root_dir)
    symbols = graph["symbols"]
    rev = graph["reverse_importers"]
    goal_terms = {w.lower() for w in goal.replace(".", " ").replace("_", " ").split() if len(w) > 2}

    scored: List[Tuple[float, str]] = []
    for rel, syms in symbols.items():
        in_deg = len(rev.get(rel, ()))
        is_test = rel.startswith("tests/") or "/test_" in rel or rel.startswith("test_")
        score = (in_deg * 3.0) + (len(syms) * 0.5) - (1.5 if is_test else 0.0)
        rel_l = rel.lower()
        sym_blob = " ".join(syms).lower()
        score += sum(2.5 for term in goal_terms if term in rel_l or term in sym_blob)
        scored.append((score, rel))

    scored.sort(key=lambda item: (-item[0], item[1]))
    lines: List[str] = []
    used = 0
    for score, rel in scored:
        syms = symbols[rel]
        deps = graph["imports"].get(rel, [])
        rev_cnt = len(rev.get(rel, ()))
        line = f"- {rel} [in={rev_cnt}]"
        if syms:
            line += ": " + ", ".join(syms[:6])
        if deps:
            line += f" | imports: {', '.join(deps[:4])}"
        if used + len(line) + 1 > max_chars and lines:
            break
        lines.append(line)
        used += len(line) + 1

    return {
        "rust_indexer": rust_info,
        "files_count": graph["files_count"],
        "rendered_map": "\n".join(lines),
        "reverse_importers": rev,
        "ranked_files": [rel for _, rel in scored[:20]],
    }


class RepoMapTool(BaseTool):
    """Build a graph-ranked compressed Repository Map across Python modules."""

    name = "repo_map"
    description = (
        "Index repository symbols via Rust Intent Kernel + Python AST import graph "
        "and emit a token-bounded dependency map."
    )
    tags = ["repo", "ast", "rust", "context"]
    parameters = {
        "type": "object",
        "properties": {
            "root_dir": {"type": "string", "description": "Workspace root directory (default '.')."},
            "goal": {"type": "string", "description": "Optional task/query for relevance boosting."},
            "max_chars": {"type": "integer", "description": "Character cap for compressed map (default 2400)."},
        },
        "required": [],
    }

    def execute(self, **kwargs: Any) -> ToolResult:
        ws_root = Path(os.getcwd()).resolve()
        raw_root = str(kwargs.get("root_dir") or ".")
        target = Path(raw_root).resolve() if Path(raw_root).is_absolute() else (ws_root / raw_root).resolve()
        try:
            target.relative_to(ws_root)
        except ValueError:
            return ToolResult(success=False, error=f"Target root '{target}' escapes workspace.")
        if not target.is_dir():
            return ToolResult(success=False, error=f"Directory does not exist: {target}")

        goal = str(kwargs.get("goal") or "")
        max_chars = max(300, int(kwargs.get("max_chars") or 2400))
        res = build_repo_map(str(target), goal=goal, max_chars=max_chars)
        return ToolResult(success=True, data=res)
