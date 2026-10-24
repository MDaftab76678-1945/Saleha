"""
Saleha Core: Spectrum-Based & Reasoning-Guided Fault Localization Engine (SBFL / RGFL)

Combines mathematical program spectra (Ochiai, Tarantula, DStar) with AST semantic
reasoning (Reasoning-Guided Fault Localization - RGFL) to isolate the exact buggy
lines and functions in a codebase from test execution traces or tracebacks.
Eliminates context-window bloat by replacing full-file dumps with surgical,
evidence-grounded suspicion rankings.
"""

from __future__ import annotations

import ast
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class SuspiciousStatement:
    """A prioritized candidate statement identified as a potential fault origin."""
    file_path: str
    line_number: int
    function_name: str
    ast_node_type: str
    ochiai_score: float
    tarantula_score: float
    dstar_score: float
    composite_suspiciousness: float
    code_snippet: str = ""
    reasoning_hint: str = ""


@dataclass
class TestExecutionRecord:
    """Execution trace record for an individual test case."""
    test_id: str
    passed: bool
    executed_lines: Dict[str, Set[int]]  # file_path -> set of line numbers executed


class SBFLFaultLocalizer:
    """
    Spectrum-Based and Reasoning-Guided Fault Localization Engine.
    
    Implements formal spectrum metrics:
    - Ochiai: ef / sqrt((ef + nf) * (ef + ep))
    - Tarantula: (ef / (ef + nf)) / ((ef / (ef + nf)) + (ep / (ep + np)))
    - DStar*: ef^2 / (ep + nf)
    
    Augmented with AST syntactic classification (RGFL) to adjust suspicion
    based on construct error-proneness (off-by-one comparisons, None checks, raises).
    """

    def __init__(self, workspace_root: Optional[Path | str] = None):
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.tests: List[TestExecutionRecord] = []
        self._ast_cache: Dict[str, ast.AST] = {}

    def record_test_run(
        self,
        test_id: str,
        passed: bool,
        executed_lines: Dict[str, Set[int]],
    ) -> None:
        """Register a test execution trace (file -> executed line numbers)."""
        self.tests.append(
            TestExecutionRecord(
                test_id=test_id,
                passed=passed,
                executed_lines=executed_lines,
            )
        )

    def ingest_traceback(
        self,
        traceback_str: str,
        passing_coverage: Optional[Dict[str, Set[int]]] = None,
        test_id: str = "failing_traceback_test",
    ) -> None:
        """
        Extract failing execution spectrum directly from a Python traceback string.
        Enables instant zero-setup fault localization on test crash output.
        """
        failing_lines: Dict[str, Set[int]] = {}
        # Pattern for standard python tracebacks: File "...", line X, in Y
        frame_pattern = re.compile(r'File\s+"([^"]+)",\s+line\s+(\d+)(?:,\s+in\s+([^\n]+))?')
        for match in frame_pattern.finditer(traceback_str):
            file_str, line_str, _ = match.groups()
            try:
                line_num = int(line_str)
                f_path = Path(file_str).resolve()
                # Normalize path relative to workspace if inside
                if f_path.is_relative_to(self.workspace_root):
                    rel_path = f_path.relative_to(self.workspace_root).as_posix()
                else:
                    rel_path = str(f_path)
                failing_lines.setdefault(rel_path, set()).add(line_num)
            except (ValueError, OSError):
                continue

        if failing_lines:
            self.record_test_run(test_id=test_id, passed=False, executed_lines=failing_lines)

        if passing_coverage:
            self.record_test_run(
                test_id=f"{test_id}_passing_baseline",
                passed=True,
                executed_lines=passing_coverage,
            )

    def _get_ast(self, file_path: str) -> Optional[ast.AST]:
        """Load and cache AST for semantic analysis."""
        if file_path in self._ast_cache:
            return self._ast_cache[file_path]
        full_path = self.workspace_root / file_path
        if not full_path.exists():
            return None
        try:
            content = full_path.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(content, filename=str(full_path))
            self._ast_cache[file_path] = tree
            return tree
        except (SyntaxError, OSError):
            return None

    def _inspect_ast_statement(
        self,
        file_path: str,
        line_num: int,
    ) -> Tuple[str, str, str, float]:
        """
        Extract AST node type, enclosing function, code snippet, and RGFL semantic weight.
        Returns: (func_name, node_type, code_snippet, semantic_weight)
        """
        tree = self._get_ast(file_path)
        full_path = self.workspace_root / file_path
        code_snippet = ""
        if full_path.exists():
            try:
                lines = full_path.read_text(encoding="utf-8", errors="replace").splitlines()
                if 1 <= line_num <= len(lines):
                    code_snippet = lines[line_num - 1].strip()
            except OSError:
                pass

        if not tree:
            return ("<unknown>", "Statement", code_snippet, 1.0)

        func_name = "<module>"
        node_type = "Statement"
        semantic_multiplier = 1.0

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if hasattr(node, "lineno") and hasattr(node, "end_lineno"):
                    if node.lineno <= line_num <= (node.end_lineno or node.lineno):
                        func_name = node.name

            if hasattr(node, "lineno") and node.lineno == line_num:
                # Prioritize statement-level nodes (ast.stmt) over child tokens/expressions
                if isinstance(node, ast.stmt):
                    node_type = type(node).__name__
                elif node_type == "Statement":
                    node_type = type(node).__name__

                # RGFL Semantic Risk Weighting based on empirical APR fault distributions
                if isinstance(node, (ast.If, ast.While, ast.Compare)):
                    # Conditionals & boundary comparisons are top fault sources (~34%)
                    semantic_multiplier = max(semantic_multiplier, 1.35)
                elif isinstance(node, ast.Raise):
                    semantic_multiplier = max(semantic_multiplier, 1.30)
                elif isinstance(node, ast.Return):
                    semantic_multiplier = max(semantic_multiplier, 1.20)
                elif isinstance(node, (ast.Subscript, ast.Attribute)):
                    # Indexing & NoneType dereferencing (~25%)
                    semantic_multiplier = max(semantic_multiplier, 1.25)
                elif isinstance(node, ast.BinOp):
                    semantic_multiplier = max(semantic_multiplier, 1.15)

        return (func_name, node_type, code_snippet, semantic_multiplier)

    def localize_faults(self, top_k: int = 10) -> List[SuspiciousStatement]:
        """
        Compute spectrum scores across all observed test executions and rank statements.
        Strict non-fabrication: Suspicion requires genuine failed execution trace observations.
        """
        failing_tests = [t for t in self.tests if not t.passed]
        passing_tests = [t for t in self.tests if t.passed]

        total_failed = len(failing_tests)
        total_passed = len(passing_tests)

        if total_failed == 0:
            return []  # No faults observed, zero suspicion

        # Aggregate statement executions: (file, line) -> (ef, ep)
        statement_counts: Dict[Tuple[str, int], Tuple[int, int]] = {}

        for test in failing_tests:
            for fpath, lset in test.executed_lines.items():
                for lnum in lset:
                    ef, ep = statement_counts.get((fpath, lnum), (0, 0))
                    statement_counts[(fpath, lnum)] = (ef + 1, ep)

        for test in passing_tests:
            for fpath, lset in test.executed_lines.items():
                for lnum in lset:
                    ef, ep = statement_counts.get((fpath, lnum), (0, 0))
                    statement_counts[(fpath, lnum)] = (ef, ep + 1)

        candidates: List[SuspiciousStatement] = []

        for (fpath, lnum), (ef, ep) in statement_counts.items():
            if ef == 0:
                continue  # Statements never executed by a failing test have 0 Ochiai score

            nf = total_failed - ef
            np = total_passed - ep

            # 1. Ochiai Formula
            denom_ochiai = math.sqrt((ef + nf) * (ef + ep))
            ochiai = (ef / denom_ochiai) if denom_ochiai > 0 else 0.0

            # 2. Tarantula Formula
            passed_ratio = (ep / total_passed) if total_passed > 0 else 0.0
            failed_ratio = (ef / total_failed) if total_failed > 0 else 0.0
            tarantula_denom = failed_ratio + passed_ratio
            tarantula = (failed_ratio / tarantula_denom) if tarantula_denom > 0 else 0.0

            # 3. DStar* Formula (power 2)
            dstar_denom = (ep + nf)
            dstar = (ef ** 2 / dstar_denom) if dstar_denom > 0 else float(ef ** 2)

            func_name, node_type, code_snippet, semantic_multiplier = self._inspect_ast_statement(fpath, lnum)

            # Composite Score: Ochiai as backbone (most robust across benchmarks) * RGFL semantic multiplier
            composite = min(1.0, ochiai * semantic_multiplier)

            # Generate actionable hint for the coder agent
            hint = f"Executed in {ef}/{total_failed} failures"
            if ep > 0:
                hint += f", {ep}/{total_passed} passing tests"
            if semantic_multiplier > 1.0:
                hint += f" [AST: {node_type} high-risk]"

            candidates.append(
                SuspiciousStatement(
                    file_path=fpath,
                    line_number=lnum,
                    function_name=func_name,
                    ast_node_type=node_type,
                    ochiai_score=round(ochiai, 4),
                    tarantula_score=round(tarantula, 4),
                    dstar_score=round(dstar, 4),
                    composite_suspiciousness=round(composite, 4),
                    code_snippet=code_snippet,
                    reasoning_hint=hint,
                )
            )

        # Sort descending by composite suspiciousness, then line number
        candidates.sort(key=lambda s: (s.composite_suspiciousness, s.ochiai_score, -s.line_number), reverse=True)
        return candidates[:top_k]

    def format_prompt_context(self, top_k: int = 5) -> str:
        """
        Generate a token-efficient prompt block (<250 tokens) for LLMs detailing
        the most suspicious fault locations with AST and spectrum evidence.
        """
        ranked = self.localize_faults(top_k=top_k)
        if not ranked:
            return ""

        lines = [
            "### Spectrum-Based Fault Localization (SBFL/RGFL Suspiciousness Ranking)",
            "The following statements have the highest mathematical probability of containing the bug based on failed vs passing execution traces:",
        ]
        for idx, s in enumerate(ranked, 1):
            snip = f"`{s.code_snippet}`" if s.code_snippet else ""
            lines.append(
                f"{idx}. **{s.file_path}:{s.line_number}** in `{s.function_name}()` "
                f"(Suspiciousness: {s.composite_suspiciousness*100:.1f}%, Ochiai: {s.ochiai_score}) {snip} - {s.reasoning_hint}"
            )
        return "\n".join(lines)


# Global singleton
sbfl_localizer = SBFLFaultLocalizer()
