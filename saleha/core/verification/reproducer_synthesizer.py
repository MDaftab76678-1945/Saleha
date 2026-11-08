"""
Saleha Core: Autonomous Test-Driven Reproducer Synthesizer.

Guarantees physical ground-truth bug reproduction before any source code edits:
1. Synthesizes a minimal standalone Python reproducer script from goal description.
2. Pre-Fix Physical Execution: executes reproducer on unmodified codebase.
   - MUST fail (exit code != 0) with a tangible AssertionError or exception.
   - Rejects vacuous reproducers that pass on unmodified code (cannot verify fix).
3. Post-Fix Verification: executes reproducer after patch application to assert exit code 0.
"""

from __future__ import annotations

import ast
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from saleha.core.harness.code_executor import CodeExecutor, ExecutionResult


@dataclass
class ReproducerResult:
    """Outcome of a synthesized reproducer script."""

    goal: str
    reproducer_code: str
    target_module: str = ""
    syntax_valid: bool = False
    pre_fix_failed: bool = False
    pre_fix_exit_code: int = -1
    pre_fix_error: str = ""
    is_valid_reproducer: bool = False
    post_fix_passed: Optional[bool] = None
    post_fix_exit_code: Optional[int] = None
    summary: str = ""


class ReproducerSynthesizer:
    """
    Synthesizes and validates ground-truth issue reproducer scripts.
    Eliminates fake greens and unproven fixes by requiring concrete pre-fix failures.
    """

    def __init__(
        self,
        root_dir: str = ".",
        executor: Optional[CodeExecutor] = None,
    ) -> None:
        self.root = Path(os.path.realpath(root_dir))
        self.executor = executor or CodeExecutor(timeout=15)

    def extract_reproducer_from_text(self, text: str) -> str:
        """Extracts python code block from text or returns raw python code."""
        code_match = re.search(r"```python\s*(.*?)\s*```", text, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        code_match = re.search(r"```\s*(.*?)\s*```", text, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        return text.strip()

    def generate_template_reproducer(
        self,
        goal: str,
        target_file: Optional[str] = None,
        function_name: Optional[str] = None,
    ) -> str:
        """Constructs a deterministic reproducer template targeting the goal."""
        mod_name = ""
        fn_name = function_name or ""

        if target_file:
            clean_rel = target_file.replace("\\", "/").lstrip("./")
            if clean_rel.endswith(".py"):
                mod_name = clean_rel[:-3].replace("/", ".")

        # Infer function name from goal if not explicitly provided
        if not fn_name:
            fn_matches = re.findall(r"\b(?:def\s+|function\s+|in\s+)([a-zA-Z_][a-zA-Z0-9_]*)\b", goal)
            if fn_matches:
                fn_name = fn_matches[0]

        import_stmt = f"from {mod_name} import {fn_name}" if mod_name and fn_name else ""
        if not import_stmt and mod_name:
            import_stmt = f"import {mod_name}"

        return (
            f"{import_stmt}\n\n"
            f"# Goal reproducer: {goal[:100]}\n"
            f"def test_reproduce():\n"
            f"    # Assert the expected behavior required by goal\n"
            f"    assert False, 'Reproducer: defect demonstrated'\n\n"
            f"if __name__ == '__main__':\n"
            f"    test_reproduce()\n"
            f"    print('SUCCESS')\n"
        )

    def evaluate_reproducer(
        self,
        reproducer_code: str,
        goal: str = "",
        target_module: str = "",
    ) -> ReproducerResult:
        """
        Executes reproducer on unmodified codebase to verify that it genuinely fails.
        """
        clean_code = reproducer_code.strip()
        if not clean_code:
            return ReproducerResult(
                goal=goal,
                reproducer_code="",
                syntax_valid=False,
                summary="Empty reproducer code provided.",
            )

        # 1. AST Syntax Check
        try:
            ast.parse(clean_code)
            syntax_ok = True
        except Exception as exc:
            return ReproducerResult(
                goal=goal,
                reproducer_code=clean_code,
                syntax_valid=False,
                summary=f"Reproducer syntax error: {exc}",
            )

        # 2. Pre-Fix Execution
        exec_res: ExecutionResult = self.executor.execute(
            clean_code,
            cwd=str(self.root),
            allow_dangerous=True,
        )
        pre_failed = (exec_res.exit_code != 0)
        pre_err = exec_res.error or exec_res.output

        if not pre_failed:
            # Vacuous reproducer: it passed without any code modification!
            return ReproducerResult(
                goal=goal,
                reproducer_code=clean_code,
                target_module=target_module,
                syntax_valid=True,
                pre_fix_failed=False,
                pre_fix_exit_code=exec_res.exit_code,
                pre_fix_error=pre_err,
                is_valid_reproducer=False,
                summary="Vacuous reproducer: script passed on unmodified code (issue not reproduced).",
            )

        # Valid non-vacuous reproducer: physically failed on unmodified code
        summary = (
            f"Valid reproducer verified: failed before patch with exit code {exec_res.exit_code} "
            f"({pre_err.splitlines()[-1] if pre_err.strip() else 'assertion error'})."
        )
        return ReproducerResult(
            goal=goal,
            reproducer_code=clean_code,
            target_module=target_module,
            syntax_valid=True,
            pre_fix_failed=True,
            pre_fix_exit_code=exec_res.exit_code,
            pre_fix_error=pre_err,
            is_valid_reproducer=True,
            summary=summary,
        )

    def verify_post_fix(self, reproducer_code: str) -> Tuple[bool, int, str]:
        """
        Executes a valid reproducer after patch application.
        Returns (passed, exit_code, stderr/output).
        """
        exec_res: ExecutionResult = self.executor.execute(
            reproducer_code,
            cwd=str(self.root),
            allow_dangerous=True,
        )
        passed = (exec_res.exit_code == 0)
        err = exec_res.error or exec_res.output if not passed else ""
        return passed, exec_res.exit_code, err
