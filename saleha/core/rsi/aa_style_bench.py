"""Artificial Analysis Coding Agent Index-style internal benchmark for Saleha.

Mirrors the 3-pillar equal-weight methodology (mean over 3 attempts per task,
wall time per task, USD API cost per task) strictly on LOCAL tasks and THIS repo.
NOTE: This is an internal reproducible benchmark -- NOT an official Artificial
Analysis submission or score.

Pillars:
1. SWE Code Engineering (real buggy Python modules fixed and verified via subprocess).
2. Terminal-Use Tasks (real temp-workspace Python/CLI commands verified on disk).
3. Repo Technical Q&A (real questions about `saleha-0.1` graded against live AST/files).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from saleha.core.platform.ollama_endpoint import ollama_base_url
from saleha.core.rsi.crystal_engine import LLMClient, extract_code


@dataclass(frozen=True)
class AATask:
    task_id: str
    pillar: str  # "swe_code", "terminal", "repo_qna"
    prompt: str
    grounded_context: str
    verify_fn: Callable[[str, Path], bool]


@dataclass
class AttemptResult:
    task_id: str
    pillar: str
    attempt: int
    passed: bool
    elapsed_s: float
    tokens: int
    api_cost_usd: float


def _run_py_code(code: str, harness: str, cwd: Path) -> Tuple[bool, str]:
    script = cwd / "verify_task.py"
    script.write_text(code + "\n\n" + harness + "\n", encoding="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(script)],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            timeout=10,
        )
        return proc.returncode == 0, (proc.stderr or proc.stdout).strip()[:300]
    except subprocess.TimeoutExpired:
        return False, "timeout"


def _build_swe_tasks() -> List[AATask]:
    specs = [
        (
            "swe_merge_intervals",
            "Fix `def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:` so overlapping and touching intervals merge cleanly in sorted order, including empty input.",
            "def merge_intervals(intervals):\n    if not intervals:\n        return []\n    intervals.sort()\n    out = [intervals[0]]\n    for s, e in intervals[1:]:\n        if s < out[-1][1]:\n            out[-1][1] = e\n        else:\n            out.append([s, e])\n    return out\n",
            "assert merge_intervals([]) == []\nassert merge_intervals([[1, 4], [4, 5]]) == [[1, 5]]\nassert merge_intervals([[1, 10], [2, 3]]) == [[1, 10]]\nassert merge_intervals([[5, 6], [1, 3], [2, 4]]) == [[1, 4], [5, 6]]\n",
        ),
        (
            "swe_lru_cache",
            "Implement `class LRUCache:` with `__init__(self, cap: int)`, `get(self, key) -> int` (returns -1 if missing), and `put(self, key, val)` evicting the least recently used entry when capacity is exceeded.",
            "",
            "c = LRUCache(2)\nc.put(1, 1)\nc.put(2, 2)\nassert c.get(1) == 1\nc.put(3, 3)\nassert c.get(2) == -1\nc.put(4, 4)\nassert c.get(1) == -1\nassert c.get(3) == 3\nassert c.get(4) == 4\n",
        ),
        (
            "swe_toposort",
            "Implement `def topo_sort(nodes: list[str], edges: list[tuple[str, str]]) -> list[str]:` returning a valid topological order, or raising `ValueError` if there is a cycle.",
            "",
            "order = topo_sort(['a', 'b', 'c'], [('a', 'b'), ('b', 'c')])\nassert order.index('a') < order.index('b') < order.index('c')\ntry:\n    topo_sort(['a', 'b'], [('a', 'b'), ('b', 'a')])\n    raise AssertionError('cycle not detected')\nexcept ValueError:\n    pass\n",
        ),
        (
            "swe_flatten_json",
            "Implement `def flatten_dict(d: dict, sep: str = '.') -> dict:` flattening nested dicts into single-level keys joined by `sep`.",
            "",
            "assert flatten_dict({'a': {'b': 1, 'c': {'d': 2}}, 'e': 3}) == {'a.b': 1, 'a.c.d': 2, 'e': 3}\nassert flatten_dict({}) == {}\n",
        ),
    ]
    tasks: List[AATask] = []
    for tid, prompt, buggy, harness in specs:
        ctx = f"Buggy starter code:\n```python\n{buggy}```\n" if buggy else ""

        def _make_verifier(h: str) -> Callable[[str, Path], bool]:
            def _verify(raw: str, work: Path) -> bool:
                ok, _ = _run_py_code(extract_code(raw), h, work)
                return ok

            return _verify

        tasks.append(
            AATask(
                task_id=tid,
                pillar="swe_code",
                prompt=f"{prompt}\nReturn ONLY valid Python code inside ```python ... ```.",
                grounded_context=ctx,
                verify_fn=_make_verifier(harness),
            )
        )
    return tasks


def _build_terminal_tasks() -> List[AATask]:
    def _verify_sum_csv(raw: str, work: Path) -> bool:
        data = work / "sales.csv"
        data.write_text("item,amount\na,10\nb,25\na,15\nc,5\n", encoding="utf-8")
        harness = "import pathlib\nassert pathlib.Path('total.txt').read_text().strip() == '55'\n"
        ok, _ = _run_py_code(extract_code(raw), harness, work)
        return ok

    def _verify_count_err(raw: str, work: Path) -> bool:
        log = work / "app.log"
        log.write_text("INFO start\nERROR boom1\nWARN low\nERROR boom2\nERROR boom3\nINFO ok\n", encoding="utf-8")
        harness = "import pathlib\nassert pathlib.Path('err_count.txt').read_text().strip() == '3'\n"
        ok, _ = _run_py_code(extract_code(raw), harness, work)
        return ok

    def _verify_filter_py(raw: str, work: Path) -> bool:
        (work / "a.py").write_text("x=1\n", encoding="utf-8")
        (work / "b.txt").write_text("hi\n", encoding="utf-8")
        (work / "c.py").write_text("y=2\n", encoding="utf-8")
        harness = "import pathlib\nlines = sorted(x.strip() for x in pathlib.Path('py_files.txt').read_text().splitlines() if x.strip())\nassert lines == ['a.py', 'c.py']\n"
        ok, _ = _run_py_code(extract_code(raw), harness, work)
        return ok

    def _verify_json_extract(raw: str, work: Path) -> bool:
        (work / "cfg.json").write_text('{"service": "saleha", "port": 11434, "local": true}\n', encoding="utf-8")
        harness = "import pathlib\nassert pathlib.Path('port.txt').read_text().strip() == '11434'\n"
        ok, _ = _run_py_code(extract_code(raw), harness, work)
        return ok

    return [
        AATask(
            "term_sum_csv",
            "terminal",
            "Write a Python script that reads `sales.csv` (columns: item,amount), sums all `amount` integers, and writes only the integer sum to `total.txt`. Return ONLY Python code inside ```python ... ```.",
            "File `sales.csv` exists in cwd with header `item,amount`.",
            _verify_sum_csv,
        ),
        AATask(
            "term_count_errors",
            "terminal",
            "Write a Python script that counts lines containing `ERROR` in `app.log` and writes only that integer count to `err_count.txt`. Return ONLY Python code inside ```python ... ```.",
            "File `app.log` exists in cwd.",
            _verify_count_err,
        ),
        AATask(
            "term_list_py",
            "terminal",
            "Write a Python script that finds all `.py` files directly inside the current directory (excluding `verify_task.py`) and writes their sorted filenames one per line to `py_files.txt`. Return ONLY Python code inside ```python ... ```.",
            "Exclude `verify_task.py` from the list.",
            _verify_filter_py,
        ),
        AATask(
            "term_json_port",
            "terminal",
            "Write a Python script that reads `cfg.json` and writes the value of `port` as text to `port.txt`. Return ONLY Python code inside ```python ... ```.",
            "File `cfg.json` exists in cwd with key `port`.",
            _verify_json_extract,
        ),
    ]


def _build_repo_qna_tasks(repo_root: Path) -> List[AATask]:
    def _contains_all(needles: List[str]) -> Callable[[str, Path], bool]:
        def _check(raw: str, _work: Path) -> bool:
            low = raw.lower()
            return all(n.lower() in low for n in needles)

        return _check

    def _read_lines(rel_path: str, end_line: int) -> str:
        lines = (repo_root / rel_path).read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[:end_line])

    aor_lib = _read_lines("rust/crates/aor-ck/src/lib.rs", 25)
    aft_head = _read_lines("saleha/core/aft/unified_engine.py", 25)
    crystal_head = _read_lines("saleha/core/rsi/crystal_engine.py", 50)
    aiep_head = _read_lines("saleha/core/aiep/contracts.py", 50)

    return [
        AATask(
            "qna_aor_ck_modules",
            "repo_qna",
            "Name the Rust structs/managers re-exported by `aor-ck` for permissions, scheduling, and transactions. Answer concisely.",
            aor_lib,
            _contains_all(["PermissionKernel", "DependencyScheduler", "CognitiveTransactionEngine"]),
        ),
        AATask(
            "qna_aft_invariants",
            "repo_qna",
            "What do invariants I-01 and I-05 enforce in `saleha/core/aft/unified_engine.py`? Answer concisely.",
            aft_head,
            _contains_all(["unauthorized", "privileges"]),
        ),
        AATask(
            "qna_crystal_placeholder",
            "repo_qna",
            "What placeholder delimiter format does `crystal_engine.py` use, and which 3 languages does it support? Answer concisely.",
            crystal_head,
            _contains_all(["@@", "python", "rust", "sv"]),
        ),
        AATask(
            "qna_aiep_event_families",
            "repo_qna",
            "List the core contract protocol name and the task terminal states in `saleha/core/aiep/contracts.py`. Answer concisely.",
            aiep_head,
            _contains_all(["CognitiveEngine", "Completed", "Archived"]),
        ),
    ]


def build_aa_style_tasks(repo_root: Path) -> List[AATask]:
    return _build_swe_tasks() + _build_terminal_tasks() + _build_repo_qna_tasks(repo_root)


def run_aa_style_benchmark(
    repo_root: Path,
    model: str = "qwen2.5-coder:3b",
    attempts: int = 3,
    use_grounding: bool = True,
    out_path: Path | None = None,
) -> Dict[str, Any]:
    endpoint = f"{ollama_base_url()}/api/generate"
    llm = LLMClient("ollama", endpoint, model, timeout_s=90)
    with contextlib.suppress(OSError, RuntimeError):
        llm.generate("Reply with ok")

    tasks = build_aa_style_tasks(repo_root)
    records: List[AttemptResult] = []
    t_all = time.perf_counter()

    for task in tasks:
        prompt = (
            f"{task.grounded_context}\n{task.prompt}"
            if (use_grounding and task.grounded_context)
            else task.prompt
        )
        for att in range(1, attempts + 1):
            t0 = time.perf_counter()
            raw, pt, ct, _ = llm.generate(prompt)
            with tempfile.TemporaryDirectory(prefix="aa_bench_") as tmp:
                passed = bool(task.verify_fn(raw, Path(tmp)))
            dt = round(time.perf_counter() - t0, 3)
            rec = AttemptResult(
                task_id=task.task_id,
                pillar=task.pillar,
                attempt=att,
                passed=passed,
                elapsed_s=dt,
                tokens=pt + ct,
                api_cost_usd=0.0,
            )
            records.append(rec)
            print(
                f"[{task.pillar:<8}] {task.task_id:<22} att={att}/{attempts} "
                f"pass={int(passed)} tok={rec.tokens:<4} t={dt:.2f}s",
                flush=True,
            )

    pillar_scores: Dict[str, float] = {}
    for pillar in ("swe_code", "terminal", "repo_qna"):
        sub = [r for r in records if r.pillar == pillar]
        pillar_scores[pillar] = round((sum(r.passed for r in sub) / max(1, len(sub))) * 100.0, 2)

    # Equal-weight 3-pillar index mirroring Artificial Analysis v2.1 formula.
    index_score = round(sum(pillar_scores.values()) / 3.0, 2)
    avg_time_per_task_s = round(sum(r.elapsed_s for r in records) / max(1, len(records)), 2)
    summary: Dict[str, Any] = {
        "note": "Internal Saleha mirror benchmark (NOT an official Artificial Analysis score).",
        "model": model,
        "local_only": True,
        "cloud_bytes_sent": 0,
        "attempts_per_task": attempts,
        "tasks_count": len(tasks),
        "use_grounding": use_grounding,
        "pillar_scores_pct": pillar_scores,
        "equal_weight_index_pct": index_score,
        "avg_time_per_task_s": avg_time_per_task_s,
        "avg_api_cost_per_task_usd": 0.0,
        "total_tokens": sum(r.tokens for r in records),
        "total_elapsed_s": round(time.perf_counter() - t_all, 2),
        "attempts": [asdict(r) for r in records],
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5-coder:3b")
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--no-grounding", action="store_true")
    ap.add_argument("--out", default="scratch/aa_style_bench/summary.json")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[3]
    summary = run_aa_style_benchmark(
        repo_root=repo_root,
        model=args.model,
        attempts=args.attempts,
        use_grounding=(not args.no_grounding),
        out_path=Path(args.out),
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "attempts"}, indent=2))


if __name__ == "__main__":
    main()
