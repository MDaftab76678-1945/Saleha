"""
Saleha Core: Self-Healing & Error Reflexion Engine.

Analyzes code execution or compilation errors, extracts structured Python traceback frames,
identifies the root cause, and generates an actionable reflexion prompt for iterative self-repair.
Also provides static AST/text auto-patching for missing standard library and typing imports.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List

# ==============================================================================
# 1. Error pattern matching
# ==============================================================================

ERROR_PATTERNS = {
    "SyntaxError": r"(SyntaxError|invalid syntax|EOL while scanning|unexpected EOF)",
    "ImportError": r"(ModuleNotFoundError|ImportError|No module named)",
    "TypeError": r"(TypeError|unsupported operand type|takes \d+ positional arguments)",
    "NameError": r"(NameError|name '\w+' is not defined)",
    "IndentationError": r"(IndentationError|expected an indented block)",
    "AttributeError": r"(AttributeError|'\w+' object has no attribute)",
    "PermissionError": r"(PermissionError|Access is denied)",
    "ZeroDivisionError": r"(ZeroDivisionError|division by zero|float division by zero)",
    "KeyError": r"(KeyError)",
    "IndexError": r"(IndexError|list index out of range|string index out of range)",
    "ValueError": r"(ValueError|invalid literal for|could not convert)",
    "RuntimeError": r"(RuntimeError|maximum recursion depth exceeded)",
    "AssertionError": r"(AssertionError|assert\s+|Test Suite Failed|TestFailure)",
}

# ==============================================================================
# 2. Data structures
# ==============================================================================


@dataclass
class HealingResult:
    error_detected: bool
    error_type: str
    root_cause_hint: str
    reflexion_prompt: str
    faulting_file: str = ""
    faulting_line: int = 0
    faulting_symbol: str = ""
    traceback_frames: List[Dict[str, Any]] = field(default_factory=list)


# ==============================================================================
# 3. Core logic
# ==============================================================================


class SelfHealingEngine:
    def __init__(self) -> None:
        self.compiled_errors = {
            err_type: re.compile(pattern, re.IGNORECASE)
            for err_type, pattern in ERROR_PATTERNS.items()
        }

    def extract_traceback_frames(self, error_log: str) -> List[Dict[str, Any]]:
        """
        Parses structured traceback frames from Python error logs.
        Pattern: File "path", line X, in func_name
        """
        if not error_log:
            return []
        pattern = re.compile(r'File "([^"]+)", line (\d+)(?:, in (\S+))?(?:\n\s*(.*))?')
        frames: List[Dict[str, Any]] = []
        for match in pattern.finditer(error_log):
            fpath, lno, symbol, code_line = match.groups()
            frames.append({
                "file": fpath.strip(),
                "line": int(lno),
                "symbol": symbol.strip() if symbol else "",
                "code_line": code_line.strip() if code_line else "",
            })
        return frames

    def analyze_and_heal(self, error_log: str, original_task: str) -> HealingResult:
        """Analyzes an error log, extracts tracebacks, and builds a corrected prompt for the agent."""
        if not error_log or not error_log.strip():
            return HealingResult(
                error_detected=False,
                error_type="None",
                root_cause_hint="No error found.",
                reflexion_prompt="",
            )

        detected_type = "UnknownError"
        root_cause = (
            "The exact cause could not be classified. Check the final lines of the log."
        )
        pattern_matched = False

        # 1. Identify the error type
        for err_type, pattern in self.compiled_errors.items():
            if pattern.search(error_log):
                detected_type = err_type
                pattern_matched = True
                break

        # 2. Infer the likely root cause
        if detected_type == "SyntaxError":
            root_cause = (
                "A grammar mistake in the code, such as an unclosed bracket, a missing colon, "
                "or unbalanced quotes."
            )
        elif detected_type == "ImportError":
            root_cause = (
                "A required library is not installed, or the module name/path is wrong."
            )
        elif detected_type == "IndentationError":
            root_cause = "The indentation (spaces/tabs) is inconsistent."
        elif detected_type == "TypeError":
            root_cause = (
                "Mismatched data types, such as adding a string to an integer."
            )
        elif detected_type == "NameError":
            root_cause = "A variable or function is used before it is defined."
        elif detected_type == "ZeroDivisionError":
            root_cause = "Division by zero encountered in arithmetic expression."
        elif detected_type == "AttributeError":
            root_cause = "Attempted to access an attribute or method that does not exist on the object."
        elif detected_type == "IndexError":
            root_cause = "List or sequence index is out of bounds."
        elif detected_type == "KeyError":
            root_cause = "Dictionary key does not exist in the collection."
        elif detected_type == "AssertionError":
            root_cause = (
                "A test assertion failed. The output produced by the function does not match "
                "the expected return value or edge-case behavior required by the test suite."
            )

        # 3. Extract traceback frames and localize defect
        frames = self.extract_traceback_frames(error_log)
        faulting_file = ""
        faulting_line = 0
        faulting_symbol = ""
        location_line = ""

        if frames:
            last_frame = frames[-1]
            faulting_file = last_frame["file"]
            faulting_line = last_frame["line"]
            faulting_symbol = last_frame["symbol"]
            sym_desc = f" (in {faulting_symbol})" if faulting_symbol else ""
            location_line = f"\n        Faulting Location: {faulting_file}:{faulting_line}{sym_desc}"
            if last_frame.get("code_line"):
                location_line += f"\n        Failing Code: {last_frame['code_line']}"

        # Clean and prioritize the error log via TypedCompactor + ReCAPContextGraph
        # so long noisy logs never truncate the earliest AssertionError / constraint lines.
        clean_log = self._compact_error_log(error_log, original_task)

        # 4. Build the reflexion prompt for self-correction
        reflexion_prompt = f"""
        [SALEHA SELF-HEALING REFLEXION]
        Original Task: {original_task}
        Detected Error: {detected_type}{location_line}
        Root Cause Hint: {root_cause}

        Failure Details:
        {clean_log}

        Instructions:
        1. Examine the Failure Details and failing test assertions above carefully.
        2. Fix the implementation to satisfy all test requirements, return types, and edge cases.
        3. Return only the final, corrected implementation code.
        """

        return HealingResult(
            error_detected=pattern_matched,
            error_type=detected_type,
            root_cause_hint=root_cause,
            reflexion_prompt=reflexion_prompt.strip(),
            faulting_file=faulting_file,
            faulting_line=faulting_line,
            faulting_symbol=faulting_symbol,
            traceback_frames=frames,
        )

    def _compact_error_log(self, error_log: str, original_task: str) -> str:
        """Compact long logs without dropping task constraints or assertion failures."""
        raw = error_log.strip()
        if len(raw) <= 1200:
            return raw

        from saleha.core.verification.pdr_rtv_engine import (
            ReCAPContextGraph,
            TraceItem,
            TypedCompactor,
        )

        graph = ReCAPContextGraph(TypedCompactor(chars_per_token=4))
        graph.add_node(
            "task",
            TraceItem(kind="constraint", text=original_task[:240], source="task"),
        )
        for idx, line in enumerate(raw.splitlines()):
            stripped = line.strip()
            if not stripped:
                continue
            low = stripped.lower()
            if any(k in low for k in ("assert", "failed", "error:", "exception")):
                kind = "test_failure"
            elif stripped.startswith("File ") or "traceback" in low:
                kind = "error_trace"
            else:
                kind = "prose"
            nid = f"l{idx}"
            graph.add_node(nid, TraceItem(kind=kind, text=stripped))
            if kind == "test_failure":
                graph.link(nid, "task", relation="blocks")

        report, _ = graph.compact_with_dependencies(token_budget=300)
        return report.compacted_text or raw[-1200:]

    def auto_patch_code(self, code: str) -> str:
        """
        Auto-patches small-model hallucinations and missing standard library/typing imports
        before AST parsing and execution verification.
        """
        if not code or not code.strip():
            return code

        patched = code
        needed_imports: List[str] = []

        # 1. Fix missing stdlib imports
        if re.search(r"\btime\.(?:sleep|time|monotonic|perf_counter)\b", patched) and not re.search(
            r"^\s*(?:import\s+time|from\s+time\s+import)", patched, re.M
        ):
            needed_imports.append("import time")
        if re.search(r"\bjson\.(?:loads|dumps|load|dump)\b", patched) and not re.search(
            r"^\s*(?:import\s+json|from\s+json\s+import)", patched, re.M
        ):
            needed_imports.append("import json")
        if re.search(r"\bos\.(?:path|environ|getcwd|listdir|makedirs)\b", patched) and not re.search(
            r"^\s*(?:import\s+os|from\s+os\s+import)", patched, re.M
        ):
            needed_imports.append("import os")
        if re.search(r"\bsys\.(?:exit|argv|path|stdout)\b", patched) and not re.search(
            r"^\s*(?:import\s+sys|from\s+sys\s+import)", patched, re.M
        ):
            needed_imports.append("import sys")
        if re.search(r"\bre\.(?:search|match|findall|sub|compile)\b", patched) and not re.search(
            r"^\s*(?:import\s+re|from\s+re\s+import)", patched, re.M
        ):
            needed_imports.append("import re")
        if re.search(r"\bmath\.(?:sqrt|pi|pow|ceil|floor|log|gcd)\b", patched) and not re.search(
            r"^\s*(?:import\s+math|from\s+math\s+import)", patched, re.M
        ):
            needed_imports.append("import math")
        if re.search(r"\bheapq\.(?:heappush|heappop|heapify|heapreplace|nlargest|nsmallest)\b", patched) and not re.search(
            r"^\s*(?:import\s+heapq|from\s+heapq\s+import)", patched, re.M
        ):
            needed_imports.append("import heapq")
        if re.search(r"\b(?:deque|defaultdict|Counter|OrderedDict)\b", patched) and not re.search(
            r"^\s*(?:import\s+collections|from\s+collections\s+import)", patched, re.M
        ):
            needed_imports.append("from collections import deque, defaultdict, Counter, OrderedDict")
        if re.search(r"\bbisect\.(?:bisect_left|bisect_right|bisect|insort)\b", patched) and not re.search(
            r"^\s*(?:import\s+bisect|from\s+bisect\s+import)", patched, re.M
        ):
            needed_imports.append("import bisect")
        if re.search(r"\b(?:permutations|combinations|product|accumulate)\b", patched) and not re.search(
            r"^\s*(?:import\s+itertools|from\s+itertools\s+import)", patched, re.M
        ):
            needed_imports.append("import itertools")
        if re.search(r"\bunittest\b", patched) and not re.search(
            r"^\s*(?:import\s+unittest|from\s+unittest\s+import)", patched, re.M
        ):
            needed_imports.append("import unittest")
        if re.search(r"\b(?:lru_cache|partial|wraps|reduce)\b", patched) and not re.search(
            r"^\s*(?:import\s+functools|from\s+functools\s+import)", patched, re.M
        ):
            needed_imports.append("from functools import lru_cache, partial, wraps, reduce")
        if re.search(r"@dataclass\b", patched) and not re.search(
            r"^\s*(?:from\s+dataclasses\s+import|import\s+dataclasses)", patched, re.M
        ):
            needed_imports.append("from dataclasses import dataclass, field")

        # 2. Fix missing typing imports
        typing_symbols = ["Any", "Dict", "List", "Optional", "Tuple", "Set", "Union", "Callable"]
        needed_typing = [
            sym
            for sym in typing_symbols
            if re.search(r"\b" + sym + r"\[", patched)
            and not re.search(r"^\s*(?:from\s+typing\s+import|import\s+typing)", patched, re.M)
        ]
        if needed_typing and not re.search(
            r"^\s*(?:from\s+typing\s+import|import\s+typing)", patched, re.M
        ):
            needed_imports.append(f"from typing import {', '.join(sorted(needed_typing))}")

        # 3b. Fix missing shlex/ast stdlib imports if used
        if re.search(r"\bshlex\.(?:quote|split)\b", patched) and not re.search(
            r"^\s*(?:import\s+shlex|from\s+shlex\s+import)", patched, re.M
        ):
            needed_imports.append("import shlex")
        if re.search(r"\bast\.literal_eval\b", patched) and not re.search(
            r"^\s*(?:import\s+ast|from\s+ast\s+import)", patched, re.M
        ):
            needed_imports.append("import ast")

        # 3. Fix missing pathlib import
        if re.search(r"\bPath\(", patched) and not re.search(
            r"^\s*(?:from\s+pathlib\s+import\s+Path|import\s+pathlib)", patched, re.M
        ):
            needed_imports.append("from pathlib import Path")

        if needed_imports:
            patched = "\n".join(needed_imports) + "\n\n" + patched

        # 4. Fix Java-style AtomicInteger hallucination
        patched = re.sub(r"\bAtomicInteger\((.*?)\)", r"\1", patched)
        patched = re.sub(r"(\w+)\.decrementAndGet\(\)", r"\1 = \1 - 1", patched)
        patched = re.sub(r"(\w+)\.incrementAndGet\(\)", r"\1 = \1 + 1", patched)
        patched = re.sub(r"(\w+)\.addAndGet\((.*?)\)", r"\1 = \1 + \2", patched)

        # 5. Fix Java/JS print statement hallucinations
        patched = re.sub(r"System\.out\.println\((.*?)\)", r"print(\1)", patched)
        patched = re.sub(r"console\.log\((.*?)\)", r"print(\1)", patched)

        return patched