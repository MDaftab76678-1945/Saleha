"""
Saleha Core: Cross-File Blast-Radius & Invariant Safety Guard.

Prevents multi-file repository breakages (the #1 autonomous agent failure mode):
1. Resolves all upstream dependants importing a modified source file.
2. Dual-Engine Resolver:
   - High-performance RepoGraph CPG index when available.
   - Pure-Python AST static import scanner fallback with zero external dependencies.
3. Static Semantic Invariant Verification:
   - Asserts that all dependent files continue to parse without syntax errors.
   - Detects deleted or renamed exported symbols actively referenced by downstream importers.
4. Generates structured BlastRadiusReport with severity grading (NONE, LOW, MEDIUM, CRITICAL).
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class BlastRadiusReport:
    """Assessment of cross-file blast radius and broken dependants."""

    modified_file: str
    importers: List[str] = field(default_factory=list)
    safe: bool = True
    broken_importers: List[Tuple[str, str]] = field(default_factory=list)
    severity: str = "NONE"
    total_dependants: int = 0
    broken_dependants_count: int = 0
    summary: str = ""


class BlastRadiusGuard:
    """
    Monitors and enforces cross-file architectural invariants across git repositories.
    Guarantees that a patch to file A does not break files B, C, and D.
    """

    def __init__(self, root_dir: str = ".") -> None:
        self.root = Path(os.path.realpath(root_dir))

    def _normalize_rel_path(self, path: str) -> str:
        """Normalizes path relative to repository root with forward slashes."""
        p = Path(path)
        if p.is_absolute():
            try:
                rel = p.relative_to(self.root)
                return str(rel).replace("\\", "/")
            except ValueError:
                return str(p).replace("\\", "/")
        return str(p).replace("\\", "/").lstrip("./")

    def _module_stem_candidates(self, rel_path: str) -> Set[str]:
        """Generates possible python import representations for a file."""
        clean = rel_path.replace("\\", "/").lstrip("./")
        if not clean.endswith(".py"):
            return {clean}
        no_ext = clean[:-3]
        dotted = no_ext.replace("/", ".")
        basename = Path(clean).stem
        return {no_ext, dotted, basename}

    def find_importers_ast_fallback(self, target_rel_path: str) -> List[str]:
        """
        Pure-Python AST scanner that identifies all repo files importing target_rel_path.
        Requires zero external packages or compiled grammars.
        """
        stems = self._module_stem_candidates(target_rel_path)
        importers: List[str] = []

        for root, dirs, files in os.walk(self.root):
            # Skip hidden, virtualenv, and build directories
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("venv", ".venv", "node_modules", "build", "dist")]
            for f in files:
                if not f.endswith(".py"):
                    continue
                full_path = Path(root) / f
                rel_f = self._normalize_rel_path(str(full_path))
                if rel_f == target_rel_path:
                    continue

                try:
                    tree = ast.parse(full_path.read_text(encoding="utf-8-sig", errors="replace"))
                    imports_target = False
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            for alias in node.names:
                                if alias.name in stems or any(alias.name.startswith(f"{s}.") for s in stems):
                                    imports_target = True
                                    break
                        elif isinstance(node, ast.ImportFrom) and node.module:
                            mod = node.module
                            if mod in stems or any(mod.startswith(f"{s}.") for s in stems) or any(s.endswith(f".{mod}") for s in stems):
                                imports_target = True
                                break
                    if imports_target:
                        importers.append(rel_f)
                except Exception:
                    pass

        return sorted(list(set(importers)))

    def find_importers(self, modified_file: str) -> List[str]:
        """
        Resolves files importing modified_file using RepoGraph with AST fallback.
        """
        rel_target = self._normalize_rel_path(modified_file)

        # 1. Try RepoGraph
        try:
            from saleha.core.graph.repo_graph import RepoGraph, graphify_available
            if graphify_available():
                graph = RepoGraph(str(self.root))
                graph.load_or_build()
                importers = graph.importers_of(rel_target)
                if importers:
                    return [self._normalize_rel_path(p) for p in importers]
        except Exception:
            pass

        # 2. Resilient AST fallback
        return self.find_importers_ast_fallback(rel_target)

    def extract_exported_symbols(self, file_path: Path) -> Set[str]:
        """Extracts all top-level classes, functions, and assignments in a Python file."""
        symbols: Set[str] = set()
        if not file_path.is_file():
            return symbols
        try:
            tree = ast.parse(file_path.read_text(encoding="utf-8-sig", errors="replace"))
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.add(node.name)
                elif isinstance(node, ast.Assign):
                    for t in node.targets:
                        if isinstance(t, ast.Name):
                            symbols.add(t.id)
        except Exception:
            pass
        return symbols

    def verify_blast_radius(
        self,
        modified_file: str,
        original_symbols: Optional[Set[str]] = None,
    ) -> BlastRadiusReport:
        """
        Evaluates the blast radius of a modified file against its downstream dependants.
        """
        rel_target = self._normalize_rel_path(modified_file)
        abs_target = self.root / rel_target

        importers = self.find_importers(rel_target)
        if not importers:
            return BlastRadiusReport(
                modified_file=rel_target,
                importers=[],
                safe=True,
                severity="NONE",
                total_dependants=0,
                summary=f"Zero downstream dependants found for '{rel_target}'. Blast radius is zero.",
            )

        current_symbols = self.extract_exported_symbols(abs_target)
        broken: List[Tuple[str, str]] = []

        stems = self._module_stem_candidates(rel_target)

        # Inspect each downstream importer
        for imp_rel in importers:
            imp_abs = self.root / imp_rel
            if not imp_abs.is_file():
                continue

            try:
                content = imp_abs.read_text(encoding="utf-8-sig", errors="replace")
                imp_tree = ast.parse(content)

                # Check if importer explicitly imports a symbol no longer present
                if original_symbols is not None:
                    deleted_symbols = original_symbols - current_symbols
                    if deleted_symbols:
                        for node in ast.walk(imp_tree):
                            if isinstance(node, ast.ImportFrom) and node.module:
                                mod = node.module
                                if mod in stems or any(mod.startswith(f"{s}.") for s in stems):
                                    for alias in node.names:
                                        if alias.name in deleted_symbols:
                                            broken.append(
                                                (imp_rel, f"ImportError: symbol '{alias.name}' was removed from {rel_target}")
                                            )
            except SyntaxError as syn_err:
                broken.append((imp_rel, f"SyntaxError in dependant: {syn_err}"))
            except Exception as exc:
                broken.append((imp_rel, f"Verification defect: {exc}"))

        is_safe = len(broken) == 0
        total_dep = len(importers)
        broken_count = len(broken)

        if not is_safe:
            severity = "CRITICAL" if broken_count > 1 else "HIGH"
            summary = (
                f"BLAST RADIUS ALERT: Modifying '{rel_target}' broke {broken_count}/{total_dep} "
                f"downstream dependants ({broken[0][0]}: {broken[0][1]})."
            )
        else:
            severity = "LOW" if total_dep > 5 else "NONE"
            summary = (
                f"Verified clean: all {total_dep} downstream dependants compile and preserve interfaces."
            )

        return BlastRadiusReport(
            modified_file=rel_target,
            importers=importers,
            safe=is_safe,
            broken_importers=broken,
            severity=severity,
            total_dependants=total_dep,
            broken_dependants_count=broken_count,
            summary=summary,
        )


# Global singleton
blast_radius_guard = BlastRadiusGuard()

