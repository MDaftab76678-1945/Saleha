"""Saleha Training: Code World Model (CWM) Execution-Trace SFT Synthesizer.

Generates physically executed, assertion-verified Python execution-trace and
repair training pairs (never unverified text completions) inspired by Meta CWM
(arXiv:2510.02387), targeting recursive parsing, unary operator precedence,
nested path indexing, and algorithmic boundary bugs.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List


@dataclass(frozen=True)
class TraceProblem:
    """Verified Python implementation + state trace probe + edge-case assertions."""

    name: str
    prompt: str
    solution: str
    probe_exprs: List[str]
    tests: str


def _default_cwm_problems() -> List[TraceProblem]:
    """Curated general algorithmic + parser + structural problems (not benchmark leaks)."""
    return [
        TraceProblem(
            name="rpn_eval",
            prompt=(
                "Write a Python function `eval_rpn(tokens)` that evaluates a list of "
                "Reverse Polish Notation tokens including unary `~` negation, `+`, `-`, "
                "`*`, and integer truncation toward zero `/`."
            ),
            solution=(
                "def eval_rpn(tokens: list[str]) -> int:\n"
                "    stack: list[int] = []\n"
                "    for tok in tokens:\n"
                "        if tok == '~':\n"
                "            stack.append(-stack.pop())\n"
                "        elif tok in ('+', '-', '*', '/'):\n"
                "            b, a = stack.pop(), stack.pop()\n"
                "            if tok == '+':\n"
                "                stack.append(a + b)\n"
                "            elif tok == '-':\n"
                "                stack.append(a - b)\n"
                "            elif tok == '*':\n"
                "                stack.append(a * b)\n"
                "            else:\n"
                "                stack.append(int(a / b))\n"
                "        else:\n"
                "            stack.append(int(tok))\n"
                "    return stack[-1]\n"
            ),
            probe_exprs=["eval_rpn(['2', '3', '~', '+'])", "eval_rpn(['10', '3', '~', '/'])"],
            tests="assert eval_rpn(['2', '3', '~', '+']) == -1\nassert eval_rpn(['10', '3', '~', '/']) == -3\n",
        ),
        TraceProblem(
            name="recursive_descent_arith",
            prompt=(
                "Write a Python function `parse_math(expr)` supporting `+`, `-`, `*`, `/`, "
                "parentheses, whitespace, and leading or nested unary `+` / `-` operators."
            ),
            solution=(
                "def parse_math(expr: str) -> float:\n"
                "    pos = 0\n"
                "    n = len(expr)\n"
                "    def skip() -> None:\n"
                "        nonlocal pos\n"
                "        while pos < n and expr[pos].isspace():\n"
                "            pos += 1\n"
                "    def parse_expr() -> float:\n"
                "        nonlocal pos\n"
                "        val = parse_term()\n"
                "        while True:\n"
                "            skip()\n"
                "            if pos < n and expr[pos] in ('+', '-'):\n"
                "                op = expr[pos]; pos += 1\n"
                "                rhs = parse_term()\n"
                "                val = val + rhs if op == '+' else val - rhs\n"
                "            else:\n"
                "                return val\n"
                "    def parse_term() -> float:\n"
                "        nonlocal pos\n"
                "        val = parse_factor()\n"
                "        while True:\n"
                "            skip()\n"
                "            if pos < n and expr[pos] in ('*', '/'):\n"
                "                op = expr[pos]; pos += 1\n"
                "                rhs = parse_factor()\n"
                "                val = val * rhs if op == '*' else val / rhs\n"
                "            else:\n"
                "                return val\n"
                "    def parse_factor() -> float:\n"
                "        nonlocal pos\n"
                "        skip()\n"
                "        if pos < n and expr[pos] in ('+', '-'):\n"
                "            op = expr[pos]; pos += 1\n"
                "            inner = parse_factor()\n"
                "            return inner if op == '+' else -inner\n"
                "        if pos < n and expr[pos] == '(':\n"
                "            pos += 1\n"
                "            inner = parse_expr()\n"
                "            skip()\n"
                "            if pos < n and expr[pos] == ')':\n"
                "                pos += 1\n"
                "            return inner\n"
                "        start = pos\n"
                "        while pos < n and (expr[pos].isdigit() or expr[pos] == '.'):\n"
                "            pos += 1\n"
                "        return float(expr[start:pos])\n"
                "    return parse_expr()\n"
            ),
            probe_exprs=["parse_math('3 * (2 + -5)')", "parse_math('-(-4 + 1) * 2')"],
            tests="assert parse_math('3 * (2 + -5)') == -9.0\nassert parse_math('-(-4 + 1) * 2') == 6.0\n",
        ),
        TraceProblem(
            name="nested_path_lookup",
            prompt=(
                "Write a Python function `resolve_path(obj, path, default=None)` resolving "
                "dot keys and chained numeric brackets like `'users[0].tags[1]'` or `'m[0][2]'`."
            ),
            solution=(
                "def resolve_path(obj, path: str, default=None):\n"
                "    if not path:\n"
                "        return obj\n"
                "    import re\n"
                "    cur = obj\n"
                "    for token in re.findall(r'[^.\\[\\]]+', path):\n"
                "        try:\n"
                "            if token.isdigit() and isinstance(cur, (list, tuple)):\n"
                "                cur = cur[int(token)]\n"
                "            elif isinstance(cur, dict) and token in cur:\n"
                "                cur = cur[token]\n"
                "            else:\n"
                "                return default\n"
                "        except (IndexError, KeyError, TypeError, ValueError):\n"
                "            return default\n"
                "    return cur\n"
            ),
            probe_exprs=[
                "resolve_path({'m': [[10, 20], [30, 40]]}, 'm[1][0]')",
                "resolve_path({'a': [{'b': 9}]}, 'a[2].b', 'missing')",
            ],
            tests=(
                "assert resolve_path({'m': [[10, 20], [30, 40]]}, 'm[1][0]') == 30\n"
                "assert resolve_path({'a': [{'b': 9}]}, 'a[2].b', 'missing') == 'missing'\n"
            ),
        ),
        TraceProblem(
            name="interval_sweep_overlap",
            prompt=(
                "Write a Python function `max_overlap(intervals)` returning the maximum number "
                "of overlapping half-open `[start, end)` intervals using an event sweep."
            ),
            solution=(
                "def max_overlap(intervals: list[tuple[int, int]]) -> int:\n"
                "    events: list[tuple[int, int]] = []\n"
                "    for start, end in intervals:\n"
                "        events.append((start, 1))\n"
                "        events.append((end, -1))\n"
                "    events.sort(key=lambda x: (x[0], x[1]))\n"
                "    cur = 0\n"
                "    best = 0\n"
                "    for _, delta in events:\n"
                "        cur += delta\n"
                "        if cur > best:\n"
                "            best = cur\n"
                "    return best\n"
            ),
            probe_exprs=["max_overlap([(0, 5), (5, 10), (1, 6)])"],
            tests="assert max_overlap([(0, 5), (5, 10), (1, 6)]) == 2\nassert max_overlap([]) == 0\n",
        ),
    ]


def verify_and_capture_trace(problem: TraceProblem, timeout_sec: float = 10.0) -> Dict[str, Any]:
    """Execute the solution in a clean isolated Python subprocess and capture traces."""
    ast.parse(problem.solution)
    probes_src = ",\n".join(f"({expr!r}, repr({expr}))" for expr in problem.probe_exprs)
    script = (
        f"{problem.solution}\n"
        f"{problem.tests}\n"
        f"import json\n"
        f"_traces = [{probes_src}]\n"
        f"print(json.dumps({{'ok': True, 'traces': _traces}}))\n"
    )

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "cwm_probe.py"
        p.write_text(script, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(p)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"probe timed out after {timeout_sec}s"}
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[:400]}
    lines = proc.stdout.strip().splitlines()
    if not lines:
        return {"ok": False, "error": "probe produced no stdout"}
    try:
        data = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"probe output was not valid JSON: {exc}"}
    return {"ok": True, "traces": data.get("traces", [])}


def build_cwm_sft_records(problems: List[TraceProblem] | None = None) -> List[Dict[str, Any]]:
    """Produce verified ChatML records containing execution traces + code.

    Problems whose isolated probe fails or times out are skipped, never
    emitted with a `verified: True` stamp.
    """
    records: List[Dict[str, Any]] = []
    for prob in (problems or _default_cwm_problems()):
        res = verify_and_capture_trace(prob)
        if not res.get("ok"):
            continue
        trace_lines = "\n".join(f"# trace: {expr} -> {val}" for expr, val in res["traces"])
        assistant_msg = (
            f"<think>\n"
            f"Verify edge cases by tracing execution states:\n{trace_lines}\n"
            f"</think>\n"
            f"```python\n{prob.solution.rstrip()}\n```"
        )
        records.append(
            {
                "messages": [
                    {"role": "system", "content": "You are Saleha, a local-first autonomous coding assistant."},
                    {"role": "user", "content": prob.prompt},
                    {"role": "assistant", "content": assistant_msg},
                ],
                "metadata": {"source": "cwm_trace_sft", "task": prob.name, "verified": True},
            }
        )
    return records
