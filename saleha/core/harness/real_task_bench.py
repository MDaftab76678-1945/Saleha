"""Saleha Core: the honest local task benchmark.

Every task here has three parts, and the third is what makes the number mean
anything:

  * a real prompt, sent to a real model,
  * a real test that must fail on wrong code,
  * a deliberately wrong implementation, run **before** the benchmark starts.

If any test passes against its wrong implementation, the run refuses to
start. A test that cannot fail cannot measure anything -- that is precisely
how `swe_leaderboard.py` used to report 100%: it "generated" each fix by
returning `task["expected_fix"]`, the answer key, and then checked the answer
key against the test.

## Why this module exists at all

The logic here was already written and already honest, but it lived in
`scripts/measure_real_pass_rate.py`. `pyproject.toml` ships only `saleha*`,
and `scripts/` has no `__init__.py` -- so the one trustworthy measurement in
this repository was unreachable from the installed package and from every
CLI command. The fabricated harnesses were the ones wired up. Moving the
engine here makes the honest path the importable one.

## What a number from this module is, and is not

Twelve small self-contained programming problems, run against one local
model on one machine. It is **not** SWE-bench, not a leaderboard position,
and not a claim about multi-file repository work. Report it as
"9/12, with these three failures", never as a percentage standing alone.

Scored SWE-bench is not currently possible on this machine and this module
does not pretend otherwise: the `swebench` package is not installed, the
Docker daemon is not running, and HuggingFace `datasets` is absent (the
importable `datasets` name resolves to this repo's own synthesizer folder,
which is not a package). `swe_bench_runner.py` covers the real
predictions.jsonl path for when that infrastructure exists.
"""

from __future__ import annotations

import ast
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Tuple

DEFAULT_MODEL = "qwen2.5-coder:3b"
DEFAULT_SEED = 7


@dataclass
class Task:
    task_id: str
    prompt: str
    # Appended to the generated code and executed. Must raise on wrong output.
    test: str
    # A deliberately wrong implementation. The test must fail against this --
    # checked before any run, so a test that cannot fail never counts.
    wrong_impl: str


TASKS: List[Task] = [
    Task(
        "two_sum",
        "Write a Python function `two_sum(nums, target)` that returns the "
        "indices of the two numbers in `nums` that add up to `target`, as a "
        "list of two ints. Assume exactly one solution exists. Return only "
        "the function.",
        "r = two_sum([2,7,11,15], 9)\n"
        "assert sorted(r) == [0,1], r\n"
        "r = two_sum([3,2,4], 6)\n"
        "assert sorted(r) == [1,2], r\n",
        "def two_sum(nums, target):\n    return [0, 0]\n",
    ),
    Task(
        "reverse_words",
        "Write a Python function `reverse_words(s)` that reverses the order "
        "of words in a string, collapsing runs of whitespace to one space and "
        "stripping leading/trailing space. Return only the function.",
        "assert reverse_words('  the sky   is blue  ') == 'blue is sky the'\n"
        "assert reverse_words('hello') == 'hello'\n",
        "def reverse_words(s):\n    return s[::-1]\n",
    ),
    Task(
        "binary_search",
        "Write a Python function `binary_search(arr, target)` that returns "
        "the index of `target` in the sorted list `arr`, or -1 if absent. "
        "Return only the function.",
        "assert binary_search([1,3,5,7,9], 7) == 3\n"
        "assert binary_search([1,3,5,7,9], 1) == 0\n"
        "assert binary_search([1,3,5,7,9], 9) == 4\n"
        "assert binary_search([1,3,5,7,9], 4) == -1\n"
        "assert binary_search([], 1) == -1\n",
        "def binary_search(arr, target):\n"
        "    lo, hi = 0, len(arr) - 1\n"
        "    while lo < hi:\n"          # off-by-one: misses the boundary
        "        mid = (lo + hi) // 2\n"
        "        if arr[mid] == target: return mid\n"
        "        if arr[mid] < target: lo = mid + 1\n"
        "        else: hi = mid - 1\n"
        "    return -1\n",
    ),
    Task(
        "group_anagrams",
        "Write a Python function `group_anagrams(words)` that groups a list "
        "of strings into lists of anagrams. Return a list of lists. Return "
        "only the function.",
        "r = group_anagrams(['eat','tea','tan','ate','nat','bat'])\n"
        "norm = sorted(sorted(g) for g in r)\n"
        "assert norm == [['ate','eat','tea'],['bat'],['nat','tan']], r\n",
        "def group_anagrams(words):\n    return [words]\n",
    ),
    Task(
        "merge_intervals",
        "Write a Python function `merge_intervals(intervals)` that merges "
        "overlapping intervals given as a list of [start, end] pairs and "
        "returns the merged list sorted by start. Return only the function.",
        "assert merge_intervals([[1,3],[2,6],[8,10],[15,18]]) == "
        "[[1,6],[8,10],[15,18]]\n"
        "assert merge_intervals([[1,4],[4,5]]) == [[1,5]]\n"
        "assert merge_intervals([]) == []\n",
        "def merge_intervals(intervals):\n    return intervals\n",
    ),
    Task(
        "lru_cache",
        "Write a Python class `LRUCache` with `__init__(self, capacity)`, "
        "`get(self, key)` returning -1 if absent, and `put(self, key, value)` "
        "evicting the least recently used entry when over capacity. Return "
        "only the class.",
        "c = LRUCache(2)\n"
        "c.put(1,1); c.put(2,2)\n"
        "assert c.get(1) == 1\n"
        "c.put(3,3)\n"
        "assert c.get(2) == -1\n"
        "assert c.get(3) == 3\n",
        "class LRUCache:\n"
        "    def __init__(self, capacity): self.d = {}\n"
        "    def get(self, key): return self.d.get(key, -1)\n"
        "    def put(self, key, value): self.d[key] = value\n",
    ),
    Task(
        "valid_parentheses",
        "Write a Python function `is_valid(s)` returning True if a string of "
        "'()[]{}' is correctly bracketed. Return only the function.",
        "assert is_valid('()[]{}') is True\n"
        "assert is_valid('(]') is False\n"
        "assert is_valid('([)]') is False\n"
        "assert is_valid('') is True\n",
        "def is_valid(s):\n    return len(s) % 2 == 0\n",
    ),
    Task(
        "flatten_dict",
        "Write a Python function `flatten(d, sep='.')` that flattens a nested "
        "dictionary into one level, joining keys with `sep`. Return only the "
        "function.",
        "assert flatten({'a': {'b': {'c': 1}}, 'd': 2}) == {'a.b.c': 1, 'd': 2}\n"
        "assert flatten({'x': 1}) == {'x': 1}\n",
        "def flatten(d, sep='.'):\n    return d\n",
    ),
    Task(
        "roman_to_int",
        "Write a Python function `roman_to_int(s)` converting a Roman numeral "
        "string to an int. Handle subtractive pairs like IV and IX. Return "
        "only the function.",
        "assert roman_to_int('III') == 3\n"
        "assert roman_to_int('LVIII') == 58\n"
        "assert roman_to_int('MCMXCIV') == 1994\n",
        "def roman_to_int(s):\n"
        "    v = {'I':1,'V':5,'X':10,'L':50,'C':100,'D':500,'M':1000}\n"
        "    return sum(v[c] for c in s)\n",   # ignores subtractive pairs
    ),
    Task(
        "safe_divide",
        "Write a Python function `safe_divide(a, b)` returning a / b as a "
        "float, or None if b is zero. It must not raise. Return only the "
        "function.",
        "assert safe_divide(10, 2) == 5.0\n"
        "assert safe_divide(1, 0) is None\n"
        "assert safe_divide(-9, 3) == -3.0\n",
        "def safe_divide(a, b):\n    return a / b\n",
    ),
    Task(
        "longest_common_prefix",
        "Write a Python function `longest_common_prefix(strs)` returning the "
        "longest common prefix of a list of strings, or '' if there is none. "
        "Return only the function.",
        "assert longest_common_prefix(['flower','flow','flight']) == 'fl'\n"
        "assert longest_common_prefix(['dog','racecar','car']) == ''\n"
        "assert longest_common_prefix([]) == ''\n",
        "def longest_common_prefix(strs):\n"
        "    return strs[0] if strs else ''\n",
    ),
    Task(
        "fibonacci",
        "Write a Python function `fib(n)` returning the nth Fibonacci number, "
        "with fib(0)=0 and fib(1)=1. Return only the function.",
        "assert fib(0) == 0\n"
        "assert fib(1) == 1\n"
        "assert fib(10) == 55\n"
        "assert fib(20) == 6765\n",
        "def fib(n):\n    return n\n",
    ),
]


@dataclass
class TaskOutcome:
    task_id: str
    passed: bool
    duration_sec: float
    error: str = ""
    code: str = ""


@dataclass
class BenchRunReport:
    model: str
    outcomes: List[TaskOutcome] = field(default_factory=list)
    total_sec: float = 0.0
    # False when the run never started (tests could not fail, or the model was
    # unreachable). A report that did not run reports no score.
    did_run: bool = True
    refused_reason: str = ""

    @property
    def passed(self) -> int:
        return sum(1 for o in self.outcomes if o.passed)

    @property
    def total(self) -> int:
        return len(self.outcomes)

    @property
    def pass_rate(self) -> float:
        if not self.did_run or not self.outcomes:
            return 0.0
        return round(self.passed / len(self.outcomes) * 100, 1)

    def summary_line(self) -> str:
        if not self.did_run:
            return f"Did not run: {self.refused_reason}"
        return (f"{self.passed}/{self.total} tasks passed on {self.model} "
                f"in {self.total_sec}s")


def ollama_host() -> str:
    """Normalised Ollama base URL (shared rules: saleha.core.platform.ollama_endpoint).

    On this machine OLLAMA_HOST is set scheme-less to `0.0.0.0:11434`; urllib
    cannot open that, and 0.0.0.0 is a bind address, not a client address.
    """
    from saleha.core.platform.ollama_endpoint import ollama_base_url
    return ollama_base_url()


def _bench_ctx_len() -> int:
    """Read SALEHA_BENCH_CTX with a safe default and lower bound."""
    raw = os.environ.get("SALEHA_BENCH_CTX", "8192")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = 8192
    return max(256, value)


def generate(prompt: str, model: str, timeout: int = 180,
             temperature: float = 0.0, think: Optional[bool] = None,
             seed: int = 7) -> str:
    """One real completion from Ollama. Raises on transport failure.

    `think=False` turns off a reasoning model's thinking phase (qwen3);
    leave it None for models that have none. Sampling above temperature 0
    needs a different `seed` per sample, or every sample is the same text.
    """
    kv_type = os.environ.get("OLLAMA_KV_CACHE_TYPE", "").strip().lower()
    ctx_len = _bench_ctx_len()
    opts: dict = {"temperature": temperature, "seed": seed, "num_ctx": ctx_len, "use_mmap": True}
    if not kv_type or kv_type == "f16":
        opts["f16_kv"] = True
    body: dict = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "keep_alive": "30m",
        "options": opts,
    }
    if think is not None:
        body["think"] = think
    payload = json.dumps(body).encode()
    req = urllib.request.Request(
        f"{ollama_host()}/api/generate", data=payload,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read()).get("response", "")


def extract_code(text: str) -> str:
    """Take the fenced block if there is one, then keep only definitions.

    Models routinely append their own demo calls and self-written tests. An
    earlier version of this harness executed all of it, and that measured the
    wrong thing: `reverse_words` was recorded FAIL on a run where the function
    was correct, because the model's own appended test asserted `("  ", " ")`
    and the right answer is `""`. Its bad assert raised, the file exited
    non-zero, and a correct answer went down as a failure -- a fabricated
    failure, the same defect as a fabricated pass, arrived at from the other
    side.

    Code that does not parse is returned untouched: a syntax error is a real
    failure and stays one.
    """
    # Reasoning models (qwen3, deepseek-r1) emit a <think> block before the
    # answer. Left in, it is a syntax error and the task fails for a reason
    # that has nothing to do with the code.
    if "</think>" in text:
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    elif "<think>" in text:
        # Opened and never closed -- the model ran out of budget mid-thought.
        after = re.split(r"<think>", text, maxsplit=1)[1]
        fenced: List[str] = re.findall(r"```(?:python)?\s*\n(.*?)```", after, re.DOTALL)
        text = max(fenced, key=lambda s: len(s)) if fenced else ""

    fences: List[str] = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    code = (max(fences, key=lambda s: len(s)) if fences else text).strip()

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code

    kept: List[ast.stmt] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef, ast.Import, ast.ImportFrom,
                             ast.Assign, ast.AnnAssign)):
            kept.append(node)
        # Everything else -- bare calls, prints, `if __name__`, the model's
        # own asserts -- is demo code, not the answer.

    if not kept:
        clean = code
    else:
        clean = ast.unparse(ast.Module(body=kept, type_ignores=[]))

    try:
        from saleha.core.loop.self_healing import SelfHealingEngine
        return SelfHealingEngine().auto_patch_code(clean)
    except Exception:
        return clean


def _extract_last_error(lines: List[str]) -> str:
    """Format and extract the actionable error from process output."""
    if not lines:
        return ""
    last = lines[-1]
    if last.strip() == "AssertionError":
        source = [ln.strip() for ln in lines[:-1] if ln.strip().strip("^~ ")]
        if source and not source[-1].startswith("File "):
            last = f"AssertionError at: {source[-1]}"
    elif len(lines) > 1:
        tb_tail = [ln.strip() for ln in lines[-6:] if ln.strip()]
        last = "\n".join(tb_tail)
    return last[:500]


def _run_in_docker_sandbox(script: str, end_line: str, timeout: int) -> Optional[Tuple[bool, str]]:
    """Try executing inside an ephemeral Docker container if available."""
    try:
        from saleha.core.sandbox.docker_sandbox import DockerSandboxRunner, is_docker_available
        if not is_docker_available():
            return None
        runner = DockerSandboxRunner(fallback_to_venv=False)
        rc, stdout, stderr = runner.run_script_in_container(script, timeout=timeout)
        if rc == 0:
            if end_line in stdout:
                return True, ""
            return False, "exited with 0 before the tests finished"
        err = (stderr or stdout or "").strip().splitlines()
        if not err:
            return False, f"exit {rc}"
        return False, _extract_last_error(err)
    except Exception:
        return None


def run_in_subprocess(code: str, test: str, timeout: int = 15,
                      use_docker: Optional[bool] = None) -> Tuple[bool, str]:
    """Execute code + test in a separate process or Docker container. Never in this one.

    Exit code 0 alone is not a pass. `extract_code` keeps assignments, so a
    candidate carrying `_ = sys.exit(0)` stopped the process before the first
    assert and was graded correct (probe: a wrong `add` returning 0 passed).
    The script now ends by writing a per-run nonce; a run that never reaches
    the end of the tests has not passed them.
    """
    nonce = secrets.token_hex(8)
    end_line = f"SALEHA_TESTS_DONE:{nonce}"
    script = (f"{code}\n\n{test}\n\n"
              f"import os as _saleha_end_os\n"
              f"_saleha_end_os.write(1, b'\\n{end_line}\\n')\n")

    should_docker = (
        use_docker
        if use_docker is not None
        else (os.environ.get("SALEHA_BENCH_DOCKER") == "1")
    )
    if should_docker:
        docker_res = _run_in_docker_sandbox(script, end_line, timeout)
        if docker_res is not None:
            return docker_res

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "candidate.py")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(script)
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", path],
                capture_output=True, text=True, timeout=timeout,
                cwd=tmp, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return False, f"timed out after {timeout}s"
        if proc.returncode == 0:
            if end_line in (proc.stdout or ""):
                return True, ""
            return False, "exited with 0 before the tests finished"
        err = (proc.stderr or proc.stdout or "").strip().splitlines()
        if not err:
            return False, f"exit {proc.returncode}"
        return False, _extract_last_error(err)


def verify_tests_can_fail(tasks: Optional[List[Task]] = None,
                          use_docker: Optional[bool] = None) -> List[str]:
    """Return the ids of any task whose test passes against wrong code.

    This is the gate the fabricated harnesses did not have. `swe_leaderboard`
    graded the answer key against the test; `saleha/harness/`'s tasks carry
    `test_patch="assert True"`. Both could only ever score 100%.
    """
    broken = []
    for task in (tasks or TASKS):
        ok, _ = run_in_subprocess(task.wrong_impl, task.test, use_docker=use_docker)
        if ok:
            broken.append(task.task_id)
    return broken


def _diagnosis_hint(err: str) -> str:
    """Derive a concise root-cause checklist from a subprocess failure message."""
    low = (err or "").lower()
    hints: List[str] = []
    if "unboundlocalerror" in low:
        hints.append("Initialize variables before branches and avoid shadowing outer-scope locals inside helpers (use nonlocal or explicit state).")
    if "keyerror" in low or "indexerror" in low or "typeerror" in low:
        hints.append("Verify container types (dict vs list) and bounds before indexing; handle missing keys/indices explicitly.")
    if "valueerror" in low:
        hints.append("Check parsing/tokenization, operator precedence, empty inputs, and return shapes before unpacking or casting.")
    if "assertionerror" in low:
        hints.append("Re-check boundary conditions, deterministic tie-breaking/ordering, and exact return values against the specification.")
    if "timed out" in low:
        hints.append("Replace exponential/redundant loops with iterative O(n) or DP passes.")
    return " ".join(hints)


def run_benchmark(model: str = DEFAULT_MODEL,
                  tasks: Optional[List[Task]] = None,
                  limit: Optional[int] = None,
                  on_task: Optional[Callable[[TaskOutcome], Any]] = None,
                  think: Optional[bool] = None,
                  max_repairs: int = 0,
                  use_docker: Optional[bool] = None) -> BenchRunReport:
    """Run every task against a real model and report what actually passed.

    Refuses to run -- rather than reporting a score -- if any test passes
    against its own deliberately wrong implementation, or if not one call
    reached the model at all. A run where every call failed at the transport
    layer measured nothing, so it reports ``did_run=False`` with the reason;
    only the mixed case (some calls reached the model) counts unanswered
    tasks as failures.

    ``think`` is passed straight to the Ollama API: ``False`` disables the
    thinking phase of reasoning models (qwen3, qwen3.5, deepseek-r1), None
    leaves the model's default alone. Without this knob a thinking model
    burns its whole budget thinking and every call times out -- which is a
    fact about the budget, not about coding ability, and must not be
    reported as 0/N.

    ``max_repairs`` controls the closed-loop agentic self-repair budget:
    when > 0, tasks that fail their initial test execution receive feedback
    with their exact subprocess error and traceback, allowing the model
    up to ``max_repairs`` iterative rounds to inspect and fix the failure.
    """
    task_list = list(tasks or TASKS)
    if limit:
        task_list = task_list[:limit]

    broken = verify_tests_can_fail(task_list, use_docker=use_docker)
    if broken:
        return BenchRunReport(
            model=model, did_run=False,
            refused_reason=(f"these tests pass against deliberately wrong "
                            f"code and so cannot measure anything: {broken}"))

    report = BenchRunReport(model=model)
    run_start = time.time()

    for task in task_list:
        started = time.time()
        try:
            reply = generate(task.prompt, model, think=think)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            elapsed = round(time.time() - started, 1)
            outcome = TaskOutcome(task.task_id, False, elapsed,
                                  f"model call failed: {exc}")
            report.outcomes.append(outcome)
            if on_task:
                on_task(outcome)
            continue

        code = extract_code(reply)
        ok, err = run_in_subprocess(code, task.test, use_docker=use_docker)

        repair_count = 0
        prior_errors: List[str] = []
        while not ok and repair_count < max_repairs:
            repair_count += 1
            err_tail = "\n".join((err or "").splitlines()[-6:]).strip()
            if err_tail:
                prior_errors.append(f"Attempt {repair_count - 1}: {err_tail}")
            diag = _diagnosis_hint(err)
            diag_block = f"\nDiagnosis hints: {diag}\n" if diag else "\n"
            if repair_count == 1:
                # Round 1: Targeted traceback repair
                repair_prompt = (
                    f"Task: {task.prompt}\n\n"
                    f"Failing code:\n```python\n{code}\n```\n\n"
                    f"Test execution error:\n{err_tail or err}\n"
                    f"{diag_block}"
                    f"Instructions:\n"
                    f"1. Identify why this failure happened in 1-2 sentences.\n"
                    f"2. Write the complete corrected Python implementation inside a ```python ``` block."
                )
            else:
                # Round 2+: Phase reset with full prior failure log and diverse sampling
                history_block = "\n".join(prior_errors[-3:])
                repair_prompt = (
                    f"Task: {task.prompt}\n\n"
                    f"Prior failed attempts:\n{history_block}\n"
                    f"{diag_block}"
                    f"Previous failing code:\n```python\n{code}\n```\n\n"
                    f"Write a fresh, clean Python implementation using a corrected algorithm/control flow that avoids every error above. "
                    f"Return ONLY the complete code inside a ```python ``` block."
                )
            try:
                temp = 0.25 if repair_count == 1 else 0.45
                seed = DEFAULT_SEED + repair_count
                rep_reply = generate(repair_prompt, model, think=think, temperature=temp, seed=seed)
                rep_code = extract_code(rep_reply)
                re_ok, re_err = run_in_subprocess(rep_code, task.test, use_docker=use_docker)
                if re_ok:
                    ok = True
                    err = ""
                    code = rep_code
                    break
                else:
                    code = rep_code
                    err = re_err
            except (urllib.error.URLError, OSError, ValueError):
                break

        elapsed = round(time.time() - started, 1)
        outcome = TaskOutcome(task.task_id, ok, elapsed, err, code)
        report.outcomes.append(outcome)
        if on_task:
            on_task(outcome)

    report.total_sec = round(time.time() - run_start, 1)

    if report.outcomes and all(
            o.error.startswith("model call failed") for o in report.outcomes):
        report.did_run = False
        first = report.outcomes[0].error
        report.refused_reason = (
            f"no call reached the model -- all {len(report.outcomes)} failed "
            f"at the transport layer (first: {first})")
    return report


def scored_swebench_availability() -> Tuple[bool, str]:
    """Whether a genuinely scored SWE-bench run is possible here.

    Checked rather than assumed, because claiming a SWE-bench number without
    this infrastructure is exactly the fabrication this module replaces.
    """
    import importlib
    missing = []
    try:
        importlib.import_module("swebench")
    except ImportError:
        missing.append("the `swebench` package is not installed")

    try:
        datasets = importlib.import_module("datasets")
        if not hasattr(datasets, "load_dataset"):
            missing.append("`datasets` resolves to a non-package directory, "
                           "not HuggingFace datasets")
    except ImportError:
        missing.append("HuggingFace `datasets` is not installed")

    try:
        proc = subprocess.run(["docker", "info"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=5)
        if proc.returncode != 0:
            from saleha.core.platform.ide_environment import ide_inspector
            info = ide_inspector.inspect_docker()
            if info.docker_desktop_path:
                missing.append("Docker Desktop is installed at "
                               f"'{info.docker_desktop_path}' but not currently running")
            elif info.wsl_distros_with_docker:
                missing.append(f"Docker is installed inside WSL ({', '.join(info.wsl_distros_with_docker)}) "
                               "but the native Windows daemon is not running")
            else:
                missing.append("the Docker daemon is not running")
    except (OSError, subprocess.SubprocessError):
        missing.append("Docker is not available")

    if missing:
        return False, "; ".join(missing)
    return True, "swebench, datasets and Docker are all available"
