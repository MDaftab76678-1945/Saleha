"""
Saleha Core: Multi-File Hard Repo Benchmark & Octopus Test-Time Search Engine.

Why this exists:
Single-function benchmarks and single-file buggy repos can saturate near 100%
even on 3B models (`TouristSolver` rewrites one file in one shot). Real software
engineering bugs cross module boundaries: two or more files must change together,
minimal existing tests often already pass on the buggy code, and blind 1-shot
edits produce false success claims.

This module adds:
1. `MULTI_FILE_HARD_TASKS`: 8 multi-file Python repository bugs where fixing a
   single file is not enough; every task passes the strict double gate
   (hidden integration tests MUST fail on the buggy repo and PASS on the
   reference multi-file fix).
2. `solve_repo_octopus`: multi-model test-time search (`qwen2.5-coder:3b` ->
   `phi4-mini` -> `gemma4:e4b` -> `qwen3.5:9b`) with:
   - Cross-file AST/source context packing under small-model token budgets
   - Self-generated failing reproducer gate (must fail on buggy repo; zero
     hidden-test leakage)
   - Isolated candidate evaluation + targeted traceback repair + RL/SFT
     trajectory capture (`.saleha/trajectories/octopus_repo_bench.jsonl`).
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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from saleha.core.harness.agent_bench import (
    AgentBenchReport,
    AgentOutcome,
    AgentTask,
    _write,
    check_task,
    run_hidden_test,
)

OCTOPUS_DEFAULT_ROSTER: Tuple[str, ...] = (
    "qwen2.5-coder:7b",
    "qwen2.5-coder:3b",
)

_FILE_FENCE_RE = re.compile(
    r"(?:^|\n)[^\n]*?([A-Za-z0-9_./\\-]+\.py)[^\n]*\n+\s*```(?:python|py|diff)?[^\n]*\n(.*?)```",
    re.DOTALL,
)
_INNER_FILE_FENCE_RE = re.compile(
    r"```(?:python|py|diff)?[^\n]*\n\s*(?:#\s*(?:FILE\s*:\s*)?)([A-Za-z0-9_./\\-]+\.py)\s*\n(.*?)```",
    re.DOTALL,
)
_SEARCH_REPLACE_RE = re.compile(
    r"<<<<<<< SEARCH\s*\n(.*?)\n=======\s*\n(.*?)\n>>>>>>> REPLACE",
    re.DOTALL,
)
_JSON_BLOCK_RE = re.compile(r"```json\s*\n(.*?)```", re.DOTALL)
_PY_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL)


@dataclass
class OctopusSolveResult:
    """Result of one Octopus multi-model search run on a repository."""

    solved_locally: bool
    winning_model: str = ""
    attempts: int = 0
    reproducer_active: bool = False
    modified_files: List[str] = field(default_factory=list)
    detail: str = ""
    seconds: float = 0.0


def _installed_octopus_roster(requested: Optional[Sequence[str]] = None) -> List[str]:
    """Filter Octopus candidate models to installed local models when reachable."""
    roster = list(requested or OCTOPUS_DEFAULT_ROSTER)
    local_only = os.environ.get("SALEHA_LOCAL_ONLY", "").strip() == "1"
    if local_only:
        roster = [m for m in roster if "-cloud" not in m.lower() and ":cloud" not in m.lower()]
    try:
        from saleha.core.platform.smart_router import get_installed_ollama_models
        installed = get_installed_ollama_models()
    except Exception:
        installed = set()
    if not installed:
        return roster
    filtered = [m for m in roster if m in installed or m.split(":")[0] in installed]
    return filtered or roster


def _collect_repo_files(root: Path) -> Tuple[List[str], List[str]]:
    """Return sorted (source_files, test_files) relative POSIX paths."""
    src_files: List[str] = []
    test_files: List[str] = []
    for p in sorted(root.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        rel = p.relative_to(root).as_posix()
        if p.parts[0] in ("tests", "test") or p.name.startswith("test_"):
            test_files.append(rel)
        else:
            src_files.append(rel)
    return src_files, test_files


def _hash_files(root: Path, rel_paths: Sequence[str]) -> Dict[str, str]:
    digests: Dict[str, str] = {}
    for rel in rel_paths:
        p = root / rel
        if p.exists():
            digests[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return digests


def _top_level_defs(source: str) -> set[str]:
    try:
        tree = ast.parse(source.removeprefix("\ufeff"))
    except SyntaxError:
        return set()
    return {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }


def _build_repo_context(root: Path, max_chars: int = 5600) -> str:
    """Pack source and visible test modules cleanly for small-context local models."""
    src_files, test_files = _collect_repo_files(root)
    chunks: List[str] = []
    used = 0
    for rel in src_files + test_files:
        text = (root / rel).read_text(encoding="utf-8", errors="replace").strip()
        if not text and rel.endswith("__init__.py"):
            continue
        block = f"### {rel}\n```python\n{text}\n```\n"
        if used + len(block) > max_chars and chunks:
            break
        chunks.append(block)
        used += len(block)
    return "\n".join(chunks)


def _run_repo_pytest(
    root: Path,
    extra_test_code: Optional[str] = None,
    timeout: int = 30,
) -> Tuple[bool, str]:
    """Run pytest inside `root` with optional ephemeral reproducer test."""
    repro_path: Optional[Path] = None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as cache_tmp:
        env = dict(
            os.environ,
            PYTHONPATH=str(root),
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPYCACHEPREFIX=cache_tmp,
        )
        try:
            if extra_test_code:
                repro_path = root / "_octopus_repro_tmp_test.py"
                repro_path.write_text(extra_test_code, encoding="utf-8", newline="\n")
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(root),
                env=env,
                timeout=timeout,
            )
            out = (proc.stdout + "\n" + proc.stderr).strip()
            return proc.returncode == 0, out[-1200:]
        except subprocess.TimeoutExpired:
            return False, f"pytest timed out after {timeout}s"
        finally:
            if repro_path is not None and repro_path.exists():
                repro_path.unlink()


def _extract_python_code(reply: str) -> str:
    m = _PY_BLOCK_RE.search(reply or "")
    return m.group(1).strip() if m else (reply or "").strip()


def _resolve_allowed_rel(raw_path: str, allowed_src: Sequence[str]) -> Optional[str]:
    norm = raw_path.strip().lstrip("./").replace("\\", "/")
    if norm in allowed_src:
        return norm
    base = norm.rsplit("/", 1)[-1]
    matches = [p for p in allowed_src if p.rsplit("/", 1)[-1] == base]
    return matches[0] if len(matches) == 1 else None


def _apply_search_replace_if_present(
    rel: str,
    block: str,
    root: Optional[Path],
) -> Optional[str]:
    """Apply `<<<<<<< SEARCH ... ======= ... >>>>>>> REPLACE` hunks onto existing file."""
    hunks = _SEARCH_REPLACE_RE.findall(block)
    if not hunks:
        stripped = block.strip()
        if any(marker in stripped for marker in ("<<<<<<< SEARCH", ">>>>>>> REPLACE", "@@ ", "--- a/", "+++ b/")):
            return None
        return stripped + "\n"
    if root is None:
        return None
    target = root / rel
    if not target.is_file():
        return None
    text = target.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    for search_txt, replace_txt in hunks:
        if search_txt in text:
            text = text.replace(search_txt, replace_txt, 1)
            continue
        # Fallback: line-trimmed match when trailing whitespace differs
        src_lines = text.splitlines()
        needle = [ln.rstrip() for ln in search_txt.splitlines()]
        matched_idx = -1
        if needle and len(needle) <= len(src_lines):
            for idx in range(len(src_lines) - len(needle) + 1):
                if [ln.rstrip() for ln in src_lines[idx:idx + len(needle)]] == needle:
                    matched_idx = idx
                    break
        if matched_idx < 0:
            return None
        rep_lines = replace_txt.splitlines()
        src_lines = src_lines[:matched_idx] + rep_lines + src_lines[matched_idx + len(needle):]
        text = "\n".join(src_lines)
    return text.rstrip() + "\n"


def _parse_multi_file_edits(
    reply: str,
    allowed_src: Sequence[str],
    root: Optional[Path] = None,
) -> Dict[str, str]:
    """Extract {rel_path: new_content} from surgical SEARCH/REPLACE, FILE:, or JSON blocks."""
    edits: Dict[str, str] = {}
    if not reply:
        return edits

    for match in _FILE_FENCE_RE.finditer(reply):
        rel = _resolve_allowed_rel(match.group(1), allowed_src)
        if not rel:
            continue
        code = _apply_search_replace_if_present(rel, match.group(2), root)
        if code is None:
            continue
        if rel not in edits:
            edits[rel] = code
        else:
            try:
                ast.parse(code)
                edits[rel] = code
            except SyntaxError:
                pass

    for match in _INNER_FILE_FENCE_RE.finditer(reply):
        rel = _resolve_allowed_rel(match.group(1), allowed_src)
        if not rel:
            continue
        code = _apply_search_replace_if_present(rel, match.group(2), root)
        if code is not None and rel not in edits:
            edits[rel] = code

    if edits:
        return edits

    # JSON object fallback: {"files": {"a/b.py": "..."}} or {"a/b.py": "..."}
    raw_json = ""
    jm = _JSON_BLOCK_RE.search(reply)
    if jm:
        raw_json = jm.group(1).strip()
    elif reply.strip().startswith("{"):
        raw_json = reply.strip()

    if raw_json:
        try:
            parsed = json.loads(raw_json)
            mapping = parsed.get("files", parsed) if isinstance(parsed, dict) else {}
            if isinstance(mapping, dict):
                for k, v in mapping.items():
                    rel = _resolve_allowed_rel(str(k), allowed_src)
                    if rel and isinstance(v, str) and v.strip():
                        edits[rel] = v.rstrip() + "\n"
        except (ValueError, TypeError):
            pass

    return edits


def _default_think(
    model: str,
    prompt: str,
    reasoning: bool = False,
    temperature: float = 0.0,
) -> str:
    from saleha.core.platform.model_provider import OllamaProvider

    provider = OllamaProvider(timeout=75)
    resp = provider.generate(
        model=model,
        prompt=prompt,
        options={"temperature": temperature, "num_ctx": 4096, "num_predict": 2400},
        disable_reasoning=not reasoning,
    )
    if not resp.success:
        raise RuntimeError(resp.error_message or f"model {model} failed")
    return resp.content


def _call_think(
    think_fn: Callable[..., str],
    model: str,
    prompt: str,
    reasoning: bool,
    temperature: float = 0.0,
) -> str:
    if think_fn is _default_think:
        return _default_think(model, prompt, reasoning, temperature=temperature)
    return think_fn(model, prompt, reasoning)


def _extract_ast_contract_summary(root: Path, src_files: Sequence[str]) -> str:
    """Extract deterministic import paths, class/function signatures, and raised exceptions."""
    lines: List[str] = []
    for rel in src_files:
        p = root / rel
        if not p.is_file() or p.suffix != ".py":
            continue
        mod_path = rel[:-3].replace("\\", ".").replace("/", ".")
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        items: List[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [
                    m.name for m in node.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                items.append(f"class {node.name}({', '.join(methods)})")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args]
                items.append(f"def {node.name}({', '.join(args)})")
        raises = sorted({
            ast.unparse(n.exc)
            for n in ast.walk(tree)
            if isinstance(n, ast.Raise) and n.exc is not None
        })
        raise_txt = f" | raises: {', '.join(raises[:4])}" if raises else ""
        if items or raises:
            lines.append(f"- from {mod_path}: {'; '.join(items)}{raise_txt}")
    return "\n".join(lines)


def _clean_reproducer_code(code: str) -> Optional[str]:
    """Ensure reproducer parses cleanly and strip module-level test calls."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    drop: set[int] = set()
    has_test = False
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            has_test = True
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            fn = node.value.func
            if isinstance(fn, ast.Name) and fn.id.startswith("test_"):
                drop.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
        elif isinstance(node, ast.If):
            drop.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    if not has_test:
        return None
    kept = [ln for idx, ln in enumerate(code.splitlines(), 1) if idx not in drop]
    cleaned = "\n".join(kept).strip() + "\n"
    try:
        ast.parse(cleaned)
    except SyntaxError:
        return None
    return cleaned


def _generate_failing_reproducer(
    goal: str,
    root: Path,
    models: Sequence[str],
    think_fn: Callable[[str, str, bool], str],
) -> Optional[str]:
    """Generate a pytest test that physically FAILS on the buggy repo (never sees hidden tests)."""
    ctx = _build_repo_context(root)
    src_files, _ = _collect_repo_files(root)
    contract_summary = _extract_ast_contract_summary(root, src_files)
    contract_block = f"Verified Module Contracts:\n{contract_summary}\n\n" if contract_summary else ""
    prompt = (
        "Write ONE focused pytest test function (or up to 3 independent `def test_repro_1():`, `def test_repro_2():`, `def test_repro_3():` functions) "
        "verifying the exact invariants broken by the bug report below.\n"
        f"Bug report: {goal}\n\n"
        f"{contract_block}"
        f"Repository files:\n{ctx}\n\n"
        "Strict rules:\n"
        "- Import `pytest` and ONLY symbols listed in Verified Module Contracts above.\n"
        "- Test state invariants directly: e.g. unchanged balances/empty audit logs on failure, cycle detection on 3-node cycles, or downstream skipped status on upstream failure.\n"
        "- Do NOT call any test function at top level.\n"
        "- Return ONLY one ```python block.\n"
    )
    bad_markers = (
        "ImportError",
        "ModuleNotFoundError",
        "SyntaxError",
        "NameError",
        "timed out",
    )
    temps = (0.0, 0.45)
    for model in models:
        active_prompt = prompt
        for attempt_idx in range(2):
            try:
                reply = _call_think(think_fn, model, active_prompt, False, temperature=temps[attempt_idx])
            except Exception:
                break
            raw_code = _extract_python_code(reply)
            code = _clean_reproducer_code(raw_code)
            if not code:
                break
            ok, out = _run_repo_pytest(root, extra_test_code=code, timeout=20)
            if not ok and not any(m in out for m in bad_markers) and (
                "FAILED" in out or "AssertionError" in out or "DID NOT RAISE" in out
            ):
                return code
            reason = (
                "Your tests PASSED on the buggy repo instead of failing."
                if ok
                else f"Your tests errored instead of cleanly failing:\n{out[-400:]}"
            )
            active_prompt = (
                f"{prompt}\nPrevious attempt failed to reproduce the bug:\n{reason}\n"
                "Fix the imports or assertions so at least one `def test_repro_*():` FAILS on the buggy repo."
            )
    return None


def _apply_and_verify_candidate(
    root: Path,
    edits: Dict[str, str],
    test_digests: Dict[str, str],
    repro_code: Optional[str],
) -> Tuple[bool, str, Optional[Path]]:
    """Apply multi-file edits into a clean temp copy and verify AST + tests + reproducer."""
    if not edits:
        return False, "no valid source edits extracted", None

    tmp_dir = Path(tempfile.mkdtemp(prefix="octopus_cand_"))
    cand_root = tmp_dir / "repo"
    try:
        shutil.copytree(root, cand_root)
        for rel, content in edits.items():
            target = cand_root / rel
            if not target.exists():
                return False, f"target does not exist: {rel}", tmp_dir
            try:
                ast.parse(content)
            except SyntaxError as exc:
                return False, f"syntax error in {rel}: {exc}", tmp_dir
            orig_defs = _top_level_defs(target.read_text(encoding="utf-8", errors="replace"))
            new_defs = _top_level_defs(content)
            dropped = sorted(orig_defs - new_defs)
            if dropped:
                return False, f"{rel} dropped definitions: {dropped}", tmp_dir
            target.write_text(content, encoding="utf-8", newline="\n")

        _, test_files = _collect_repo_files(cand_root)
        if _hash_files(cand_root, test_files) != test_digests:
            return False, "test files modified", tmp_dir

        ok_vis, out_vis = _run_repo_pytest(cand_root, extra_test_code=None, timeout=25)
        if not ok_vis:
            return False, f"visible pytest failed:\n{out_vis}", tmp_dir

        if repro_code:
            ok_rep, out_rep = _run_repo_pytest(cand_root, extra_test_code=repro_code, timeout=25)
            if not ok_rep:
                return False, f"reproducer failed:\n{out_rep}", tmp_dir

        return True, "verified", tmp_dir
    except Exception as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return False, f"candidate verification error: {exc}", None


def _record_trajectory(
    trajectory_path: Optional[Path],
    entry: Dict[str, Any],
) -> None:
    if trajectory_path is None:
        if os.environ.get("SALEHA_TEST_MODE") == "1":
            return
        trajectory_path = Path.cwd() / ".saleha" / "trajectories" / "octopus_repo_bench.jsonl"
    try:
        trajectory_path.parent.mkdir(parents=True, exist_ok=True)
        with open(trajectory_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def solve_repo_octopus(
    goal: str,
    root_dir: str,
    models: Optional[Sequence[str]] = None,
    think_fn: Optional[Callable[[str, str, bool], str]] = None,
    timeout_sec: float = 180.0,
    trajectory_path: Optional[Path] = None,
) -> OctopusSolveResult:
    """Solve a multi-file repo bug using Octopus multi-model search + reproducer gate."""
    started = time.time()
    root = Path(root_dir).resolve()
    think = think_fn or _default_think
    roster = _installed_octopus_roster(models)
    src_files, test_files = _collect_repo_files(root)
    test_digests = _hash_files(root, test_files)
    repo_ctx = _build_repo_context(root)
    try:
        from saleha.tools.repo_mapper import build_repo_map
        repo_map_text = build_repo_map(str(root), goal=goal, max_chars=1200, use_rust=False).get("rendered_map", "")
    except Exception:
        repo_map_text = ""

    # Stage 1: build failing reproducer using fast 3B first, escalating to 7B if needed
    repro_candidates = [m for m in ("qwen2.5-coder:3b", "qwen2.5-coder:7b") if m in roster]
    if not repro_candidates:
        repro_candidates = list(roster)[:1]
    repro_code = _generate_failing_reproducer(goal, root, repro_candidates, think)
    baseline_vis_ok, _ = _run_repo_pytest(root, extra_test_code=None, timeout=20)
    search_roster = list(roster)

    attempts = 0
    last_detail = "no candidate passed verification"
    allowed_list = ", ".join(src_files)

    # Stage 2: escalate across Octopus brains, 1 initial + 1 repair per brain
    for model in search_roster:
        if time.time() - started >= timeout_sec:
            last_detail = "octopus search timed out"
            break

        map_section = f"Dependency RepoMap:\n{repo_map_text}\n\n" if repo_map_text else ""
        repro_section = (
            f"Failing Reproducer Test (MUST pass after your fix):\n```python\n{repro_code}\n```\n\n"
            if repro_code
            else ""
        )
        hdc_hint = ""
        if os.environ.get("SALEHA_TEST_MODE") != "1":
            try:
                from saleha.core.memory.hdc_memory import hdc_memory
                recalled = hdc_memory.query_memory(goal, top_k=2)
                if recalled:
                    snippets = [
                        f"- {r.get('bug_signature', '')[:80]} -> {r.get('fix_pattern', '')[:120]}"
                        for r in recalled
                        if float(r.get("score", 0.0)) >= 0.15
                    ]
                    if snippets:
                        hdc_hint = "HDC Recalled Patterns:\n" + "\n".join(snippets) + "\n\n"
            except Exception:
                hdc_hint = ""
        prompt = (
            "Fix the multi-file repository bug described below.\n"
            f"Goal: {goal}\n\n"
            f"Editable source files (you may modify multiple files): {allowed_list}\n\n"
            f"{map_section}"
            f"{hdc_hint}"
            f"{repro_section}"
            f"Repository context:\n{repo_ctx}\n\n"
            "Instructions:\n"
            "- Enforce strict invariants across all modules: validate preconditions or stage changes before mutating shared state, and never leave partial/compensating side effects on failure.\n"
            "- Output modified source files using EITHER complete files OR surgical SEARCH/REPLACE blocks:\n"
            "FILE: relative/path.py\n"
            "```python\n<complete updated file content>\n```\n"
            "OR:\n"
            "FILE: relative/path.py\n"
            "```diff\n<<<<<<< SEARCH\n<exact old code>\n=======\n<new code>\n>>>>>>> REPLACE\n```\n"
            "- If the bug spans multiple modules, output ALL required files together.\n"
            "- Keep all existing public functions and class definitions intact.\n"
            "- Do NOT modify any test files.\n"
        )

        feedback = ""
        prev_edits: Dict[str, str] = {}
        max_rounds = 3 if repro_code else 2
        round_temps = (0.0, 0.35, 0.65)
        for round_idx in range(max_rounds):
            if time.time() - started >= timeout_sec:
                break
            attempts += 1
            active_prompt = prompt if round_idx == 0 else (
                f"{prompt}\nYour previous attempt failed verification:\n{feedback}\n\n"
                f"Previous edits JSON keys: {sorted(prev_edits.keys())}\n"
                "Fix the failing cause cleanly and output corrected FILE: blocks."
            )
            try:
                reply = _call_think(
                    think,
                    model,
                    active_prompt,
                    False,
                    temperature=round_temps[min(round_idx, len(round_temps) - 1)],
                )
            except Exception as exc:
                last_detail = f"{model} call error: {exc}"
                _record_trajectory(trajectory_path, {
                    "goal": goal, "model": model, "round": round_idx,
                    "passed": False, "detail": last_detail,
                })
                break

            edits = _parse_multi_file_edits(reply, src_files, root=root)
            prev_edits = edits
            ecc_blocked = ""
            try:
                from saleha.tools.openshell_gate import audit_ecc_compliance
                for rel_path, src_text in edits.items():
                    if rel_path.endswith(".py"):
                        ecc_res = audit_ecc_compliance(src_text)
                        if not ecc_res.get("passed", True):
                            ecc_blocked = f"OpenShell ECC blocked {rel_path}: {ecc_res.get('high_count', 1)} HIGH findings"
                            break
            except Exception:
                ecc_blocked = ""
            if ecc_blocked:
                ok, msg, cand_tmp = False, ecc_blocked, None
            else:
                ok, msg, cand_tmp = _apply_and_verify_candidate(root, edits, test_digests, repro_code)
            if ok and repro_code is None and baseline_vis_ok and len(edits) < 2 and len(src_files) >= 2 and round_idx == 0:
                if cand_tmp is not None:
                    shutil.rmtree(cand_tmp, ignore_errors=True)
                ok = False
                msg = (
                    f"Only {len(edits)} file edited while visible tests already pass on buggy repo; "
                    f"check cross-file interactions across {allowed_list}."
                )
            _record_trajectory(trajectory_path, {
                "goal": goal,
                "model": model,
                "round": round_idx,
                "reproducer_active": bool(repro_code),
                "modified_files": sorted(edits.keys()),
                "passed": ok,
                "detail": msg[:240],
                "files": edits if ok else {},
            })
            if ok and cand_tmp is not None:
                if os.environ.get("SALEHA_TEST_MODE") != "1":
                    try:
                        from saleha.core.memory.hdc_memory import hdc_memory
                        hdc_memory.bind_repair(
                            bug_signature=goal[:200],
                            fix_pattern=", ".join(sorted(edits.keys())),
                            file_context=msg[:120],
                        )
                    except Exception:
                        pass
                try:
                    cand_repo = cand_tmp / "repo"
                    for rel in edits:
                        (root / rel).write_text(
                            (cand_repo / rel).read_text(encoding="utf-8"),
                            encoding="utf-8",
                            newline="\n",
                        )
                finally:
                    shutil.rmtree(cand_tmp, ignore_errors=True)
                return OctopusSolveResult(
                    solved_locally=True,
                    winning_model=model,
                    attempts=attempts,
                    reproducer_active=bool(repro_code),
                    modified_files=sorted(edits.keys()),
                    detail=f"solved by {model} (attempts={attempts}, repro={'on' if repro_code else 'off'})",
                    seconds=round(time.time() - started, 1),
                )

            if cand_tmp is not None:
                shutil.rmtree(cand_tmp, ignore_errors=True)
            suspect_note = ""
            try:
                from saleha.core.loop.trace_localizer import suspects_from_output
                suspects = suspects_from_output(str(root), msg, top=4)
                if suspects:
                    suspect_lines = [f"- {s.file}:{s.line} ({s.func}): {s.code}" for s in suspects]
                    suspect_note = "\nLocalized Trace Suspects:\n" + "\n".join(suspect_lines)
            except Exception:
                suspect_note = ""
            blast_note = ""
            try:
                from saleha.core.verification.blast_radius_guard import BlastRadiusGuard
                guard = BlastRadiusGuard(str(root))
                deps: List[str] = []
                for rel in edits:
                    deps.extend(guard.find_importers(rel))
                if deps:
                    blast_note = f"\nAffected Dependents (Blast Radius): {', '.join(sorted(set(deps))[:8])}"
            except Exception:
                blast_note = ""
            feedback = f"{msg}{suspect_note}{blast_note}"
            last_detail = f"{model}: {msg[:180]}"

    return OctopusSolveResult(
        solved_locally=False,
        winning_model="",
        attempts=attempts,
        reproducer_active=bool(repro_code),
        modified_files=[],
        detail=last_detail,
        seconds=round(time.time() - started, 1),
    )


def run_octopus_bench(
    tasks: Optional[List[AgentTask]] = None,
    models: Optional[Sequence[str]] = None,
    on_task: Optional[Callable[[AgentOutcome], None]] = None,
    timeout_sec: float = 180.0,
) -> AgentBenchReport:
    """Run Octopus multi-model test-time search against tasks with hidden-test grading."""
    roster = _installed_octopus_roster(models)
    report = AgentBenchReport(model="octopus:" + "+".join(roster))
    for task in tasks or MULTI_FILE_HARD_TASKS:
        why = check_task(task)
        if why:
            report.refused.append(f"{task.task_id}: {why}")
            continue
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            _write(root, task.files)
            res = solve_repo_octopus(
                task.goal,
                root_dir=root,
                models=roster,
                timeout_sec=timeout_sec,
            )
            solved, hidden_detail = run_hidden_test(root, task.hidden_test)
        outcome = AgentOutcome(
            task_id=task.task_id,
            solved=solved,
            agent_claimed=res.solved_locally,
            steps=res.attempts,
            seconds=res.seconds,
            detail=res.detail if solved else f"{hidden_detail} | {res.detail}"[:160],
        )
        report.outcomes.append(outcome)
        if on_task:
            on_task(outcome)
    return report


def export_dpo_pairs_from_trajectories(
    trajectory_path: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Distill recorded multi-file trajectories into DPO (prompt, chosen, rejected) pairs."""
    src = trajectory_path or (Path.cwd() / ".saleha" / "trajectories" / "octopus_repo_bench.jsonl")
    dst = output_path or (Path.cwd() / ".saleha" / "trajectories" / "octopus_dpo_pairs.jsonl")
    if not src.is_file():
        return {"pairs": 0, "output_path": str(dst)}

    by_goal: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for line in src.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        goal = str(row.get("goal", "")).strip()
        if not goal:
            continue
        bucket = by_goal.setdefault(goal, {"chosen": [], "rejected": []})
        if row.get("passed") and row.get("files"):
            bucket["chosen"].append(row)
        elif not row.get("passed"):
            bucket["rejected"].append(row)

    pairs: List[Dict[str, Any]] = []
    for goal, bucket in by_goal.items():
        if not bucket["chosen"] or not bucket["rejected"]:
            continue
        chosen_row = bucket["chosen"][-1]
        rejected_row = bucket["rejected"][-1]
        pairs.append({
            "prompt": goal,
            "chosen": json.dumps(chosen_row.get("files", {}), ensure_ascii=False),
            "rejected": str(rejected_row.get("detail", "")),
            "chosen_model": chosen_row.get("model", ""),
        })

    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "w", encoding="utf-8") as fh:
        for pair in pairs:
            fh.write(json.dumps(pair, ensure_ascii=False) + "\n")
    return {"pairs": len(pairs), "output_path": str(dst)}


def run_multi_file_bench(
    model: str = "qwen2.5-coder:3b",
    octopus: bool = False,
    tasks: Optional[List[AgentTask]] = None,
    on_task: Optional[Callable[[AgentOutcome], None]] = None,
    max_steps: int = 8,
    timeout_sec: float = 90.0,
    use_fast_path: bool = True,
    limit: Optional[int] = None,
) -> AgentBenchReport:
    """Run MULTI_FILE_HARD_TASKS either as single-model baseline or Octopus search."""
    chosen = list(tasks or MULTI_FILE_HARD_TASKS)
    if limit is not None and limit > 0:
        chosen = chosen[:limit]
    if octopus:
        return run_octopus_bench(tasks=chosen, on_task=on_task, timeout_sec=timeout_sec)
    from saleha.core.harness.agent_bench import run_bench
    return run_bench(
        model=model,
        tasks=chosen,
        on_task=on_task,
        max_steps=max_steps,
        timeout_sec=timeout_sec,
        use_fast_path=use_fast_path,
    )


def _t(
    task_id: str,
    goal: str,
    files: Dict[str, str],
    fix: Dict[str, str],
    hidden: str,
) -> AgentTask:
    return AgentTask(task_id, goal, files, fix, hidden)


MULTI_FILE_HARD_TASKS: List[AgentTask] = [
    _t(
        "ledger_atomic_rollback",
        "Transferring funds between accounts leaves source debited when destination does not exist or fee check fails, and audit logs still record the failed debit. Make transfer atomic across store, service, and audit.",
        {
            "ledger/__init__.py": "",
            "ledger/store.py": (
                "class AccountStore:\n"
                "    def __init__(self, initial=None):\n"
                "        self.balances = dict(initial or {})\n\n"
                "    def get(self, acct: str) -> float:\n"
                "        return self.balances[acct]\n\n"
                "    def debit(self, acct: str, amount: float) -> None:\n"
                "        if self.balances[acct] < amount:\n"
                "            raise ValueError('insufficient funds')\n"
                "        self.balances[acct] -= amount\n\n"
                "    def credit(self, acct: str, amount: float) -> None:\n"
                "        if acct not in self.balances:\n"
                "            raise KeyError(f'missing account: {acct}')\n"
                "        self.balances[acct] += amount\n"
            ),
            "ledger/audit.py": (
                "class AuditLog:\n"
                "    def __init__(self):\n"
                "        self.entries = []\n\n"
                "    def record(self, src: str, dst: str, amount: float) -> None:\n"
                "        self.entries.append((src, dst, amount))\n"
            ),
            "ledger/service.py": (
                "def transfer(store, audit, src: str, dst: str, amount: float, fee: float = 0.0) -> None:\n"
                "    if amount <= 0:\n"
                "        raise ValueError('amount must be positive')\n"
                "    store.debit(src, amount)\n"
                "    audit.record(src, dst, amount)\n"
                "    if fee < 0:\n"
                "        raise ValueError('negative fee')\n"
                "    store.credit(dst, amount - fee)\n"
            ),
            "tests/test_ledger.py": (
                "from ledger.store import AccountStore\n"
                "from ledger.audit import AuditLog\n"
                "from ledger.service import transfer\n\n"
                "def test_happy_transfer():\n"
                "    s = AccountStore({'a': 100.0, 'b': 10.0})\n"
                "    a = AuditLog()\n"
                "    transfer(s, a, 'a', 'b', 25.0)\n"
                "    assert s.get('a') == 75.0 and s.get('b') == 35.0\n"
            ),
        },
        {
            "ledger/store.py": (
                "class AccountStore:\n"
                "    def __init__(self, initial=None):\n"
                "        self.balances = dict(initial or {})\n\n"
                "    def exists(self, acct: str) -> bool:\n"
                "        return acct in self.balances\n\n"
                "    def snapshot(self) -> dict:\n"
                "        return dict(self.balances)\n\n"
                "    def restore(self, snap: dict) -> None:\n"
                "        self.balances = dict(snap)\n\n"
                "    def get(self, acct: str) -> float:\n"
                "        return self.balances[acct]\n\n"
                "    def debit(self, acct: str, amount: float) -> None:\n"
                "        if self.balances[acct] < amount:\n"
                "            raise ValueError('insufficient funds')\n"
                "        self.balances[acct] -= amount\n\n"
                "    def credit(self, acct: str, amount: float) -> None:\n"
                "        if acct not in self.balances:\n"
                "            raise KeyError(f'missing account: {acct}')\n"
                "        self.balances[acct] += amount\n"
            ),
            "ledger/service.py": (
                "def transfer(store, audit, src: str, dst: str, amount: float, fee: float = 0.0) -> None:\n"
                "    if amount <= 0:\n"
                "        raise ValueError('amount must be positive')\n"
                "    if fee < 0 or fee > amount:\n"
                "        raise ValueError('invalid fee')\n"
                "    snap = store.snapshot() if hasattr(store, 'snapshot') else dict(store.balances)\n"
                "    try:\n"
                "        store.debit(src, amount)\n"
                "        store.credit(dst, amount - fee)\n"
                "    except Exception:\n"
                "        if hasattr(store, 'restore'):\n"
                "            store.restore(snap)\n"
                "        else:\n"
                "            store.balances = snap\n"
                "        raise\n"
                "    audit.record(src, dst, amount)\n"
            ),
        },
        (
            "import pytest\n"
            "from ledger.store import AccountStore\n"
            "from ledger.audit import AuditLog\n"
            "from ledger.service import transfer\n\n"
            "def test_missing_dst_rolls_back_and_skips_audit():\n"
            "    s = AccountStore({'a': 100.0})\n"
            "    a = AuditLog()\n"
            "    with pytest.raises(KeyError):\n"
            "        transfer(s, a, 'a', 'ghost', 40.0)\n"
            "    assert s.get('a') == 100.0\n"
            "    assert a.entries == []\n\n"
            "def test_negative_fee_rolls_back_and_skips_audit():\n"
            "    s = AccountStore({'a': 100.0, 'b': 10.0})\n"
            "    a = AuditLog()\n"
            "    with pytest.raises(ValueError):\n"
            "        transfer(s, a, 'a', 'b', 40.0, fee=-5.0)\n"
            "    assert s.get('a') == 100.0 and s.get('b') == 10.0\n"
            "    assert a.entries == []\n"
        ),
    ),

    _t(
        "dag_cycle_scheduler",
        "TaskGraph allows indirect cycles (A->B->C->A) because cycle detection only checks direct 2-node cycles, and Scheduler runs downstream tasks instead of marking them ('skipped', 'upstream failed') after an upstream dependency fails. Fix cycle detection in graph.py and failure propagation in scheduler.py.",
        {
            "engine/__init__.py": "",
            "engine/graph.py": (
                "class CycleError(ValueError):\n"
                "    pass\n\n"
                "class TaskGraph:\n"
                "    def __init__(self):\n"
                "        self.deps = {}\n\n"
                "    def add_task(self, name: str, depends_on=None) -> None:\n"
                "        dep_list = list(depends_on or [])\n"
                "        for d in dep_list:\n"
                "            if name in self.deps.get(d, []):\n"
                "                raise CycleError(f'cycle between {name} and {d}')\n"
                "        self.deps[name] = dep_list\n"
            ),
            "engine/scheduler.py": (
                "from engine.graph import CycleError\n\n"
                "def run_graph(graph, runners: dict) -> dict:\n"
                "    results = {}\n"
                "    pending = set(graph.deps.keys())\n"
                "    while pending:\n"
                "        progressed = False\n"
                "        for task in sorted(pending):\n"
                "            deps = graph.deps[task]\n"
                "            if all(d in results for d in deps):\n"
                "                try:\n"
                "                    results[task] = ('ok', runners[task]())\n"
                "                except Exception as exc:\n"
                "                    results[task] = ('failed', str(exc))\n"
                "                pending.remove(task)\n"
                "                progressed = True\n"
                "        if not progressed:\n"
                "            raise CycleError('unresolved cycle or missing dependency')\n"
                "    return results\n"
            ),
            "tests/test_engine.py": (
                "from engine.graph import TaskGraph\n"
                "from engine.scheduler import run_graph\n\n"
                "def test_linear_dag():\n"
                "    g = TaskGraph()\n"
                "    g.add_task('a')\n"
                "    g.add_task('b', ['a'])\n"
                "    out = run_graph(g, {'a': lambda: 1, 'b': lambda: 2})\n"
                "    assert out['a'] == ('ok', 1) and out['b'] == ('ok', 2)\n"
            ),
        },
        {
            "engine/graph.py": (
                "class CycleError(ValueError):\n"
                "    pass\n\n"
                "class TaskGraph:\n"
                "    def __init__(self):\n"
                "        self.deps = {}\n\n"
                "    def _reaches(self, start: str, target: str, seen=None) -> bool:\n"
                "        seen = seen or set()\n"
                "        if start == target:\n"
                "            return True\n"
                "        if start in seen:\n"
                "            return False\n"
                "        seen.add(start)\n"
                "        return any(self._reaches(nxt, target, seen) for nxt in self.deps.get(start, []))\n\n"
                "    def add_task(self, name: str, depends_on=None) -> None:\n"
                "        dep_list = list(depends_on or [])\n"
                "        for d in dep_list:\n"
                "            if d == name or self._reaches(d, name):\n"
                "                raise CycleError(f'cycle involving {name} -> {d}')\n"
                "        self.deps[name] = dep_list\n"
            ),
            "engine/scheduler.py": (
                "from engine.graph import CycleError\n\n"
                "def run_graph(graph, runners: dict) -> dict:\n"
                "    results = {}\n"
                "    pending = set(graph.deps.keys())\n"
                "    while pending:\n"
                "        progressed = False\n"
                "        for task in sorted(pending):\n"
                "            deps = graph.deps[task]\n"
                "            if all(d in results for d in deps):\n"
                "                if any(results[d][0] != 'ok' for d in deps):\n"
                "                    results[task] = ('skipped', 'upstream failed')\n"
                "                else:\n"
                "                    try:\n"
                "                        results[task] = ('ok', runners[task]())\n"
                "                    except Exception as exc:\n"
                "                        results[task] = ('failed', str(exc))\n"
                "                pending.remove(task)\n"
                "                progressed = True\n"
                "        if not progressed:\n"
                "            raise CycleError('unresolved cycle or missing dependency')\n"
                "    return results\n"
            ),
        },
        (
            "import pytest\n"
            "from engine.graph import TaskGraph, CycleError\n"
            "from engine.scheduler import run_graph\n\n"
            "def test_three_node_cycle_rejected():\n"
            "    g = TaskGraph()\n"
            "    g.add_task('a', ['b'])\n"
            "    g.add_task('b', ['c'])\n"
            "    with pytest.raises(CycleError):\n"
            "        g.add_task('c', ['a'])\n\n"
            "def test_downstream_skipped_when_upstream_fails():\n"
            "    g = TaskGraph()\n"
            "    g.add_task('a')\n"
            "    g.add_task('b', ['a'])\n"
            "    g.add_task('c')\n"
            "    called = []\n"
            "    def fail_a():\n"
            "        raise RuntimeError('boom')\n"
            "    def run_b():\n"
            "        called.append('b')\n"
            "        return 2\n"
            "    out = run_graph(g, {'a': fail_a, 'b': run_b, 'c': lambda: 3})\n"
            "    assert out['a'][0] == 'failed'\n"
            "    assert out['b'][0] == 'skipped'\n"
            "    assert out['c'] == ('ok', 3)\n"
            "    assert called == []\n"
        ),
    ),

    _t(
        "cache_stampede_ttl",
        "Cached mutable values get corrupted if callers mutate the returned dict/list, and invalidate_prefix() raises RuntimeError when deleting matching keys during dict iteration while also failing to match expires_at clock against memory.py (which uses time.monotonic vs time.time). Fix memory.py and invalidator.py.",
        {
            "cache/__init__.py": "",
            "cache/memory.py": (
                "import time\n\n"
                "class MemoryCache:\n"
                "    def __init__(self):\n"
                "        self.entries = {}\n\n"
                "    def set(self, key: str, value, ttl_sec: float) -> None:\n"
                "        self.entries[key] = (value, time.monotonic() + ttl_sec)\n\n"
                "    def get(self, key: str):\n"
                "        item = self.entries.get(key)\n"
                "        if item is None:\n"
                "            return None\n"
                "        val, exp = item\n"
                "        if time.time() > exp:\n"
                "            del self.entries[key]\n"
                "            return None\n"
                "        return val\n"
            ),
            "cache/invalidator.py": (
                "def invalidate_prefix(cache, prefix: str) -> int:\n"
                "    removed = 0\n"
                "    for key in cache.entries:\n"
                "        if key.startswith(prefix):\n"
                "            del cache.entries[key]\n"
                "            removed += 1\n"
                "    return removed\n"
            ),
            "tests/test_cache.py": (
                "from cache.memory import MemoryCache\n\n"
                "def test_basic_set_get():\n"
                "    c = MemoryCache()\n"
                "    c.set('k', 123, ttl_sec=60.0)\n"
                "    assert c.get('k') == 123\n"
            ),
        },
        {
            "cache/memory.py": (
                "import copy\n"
                "import time\n\n"
                "class MemoryCache:\n"
                "    def __init__(self):\n"
                "        self.entries = {}\n\n"
                "    def set(self, key: str, value, ttl_sec: float) -> None:\n"
                "        self.entries[key] = (copy.deepcopy(value), time.monotonic() + ttl_sec)\n\n"
                "    def get(self, key: str):\n"
                "        item = self.entries.get(key)\n"
                "        if item is None:\n"
                "            return None\n"
                "        val, exp = item\n"
                "        if time.monotonic() > exp:\n"
                "            del self.entries[key]\n"
                "            return None\n"
                "        return copy.deepcopy(val)\n"
            ),
            "cache/invalidator.py": (
                "def invalidate_prefix(cache, prefix: str) -> int:\n"
                "    keys = [key for key in list(cache.entries.keys()) if key.startswith(prefix)]\n"
                "    for key in keys:\n"
                "        del cache.entries[key]\n"
                "    return len(keys)\n"
            ),
        },
        (
            "from cache.memory import MemoryCache\n"
            "from cache.invalidator import invalidate_prefix\n\n"
            "def test_ttl_consistent_clock_and_isolation():\n"
            "    c = MemoryCache()\n"
            "    payload = {'roles': ['viewer']}\n"
            "    c.set('user:1', payload, ttl_sec=60.0)\n"
            "    payload['roles'].append('admin')\n"
            "    got = c.get('user:1')\n"
            "    assert got == {'roles': ['viewer']}\n"
            "    got['roles'].append('root')\n"
            "    assert c.get('user:1') == {'roles': ['viewer']}\n\n"
            "def test_invalidate_prefix_safe_iteration():\n"
            "    c = MemoryCache()\n"
            "    c.set('sess:a', 1, 60.0)\n"
            "    c.set('sess:b', 2, 60.0)\n"
            "    c.set('other:c', 3, 60.0)\n"
            "    assert invalidate_prefix(c, 'sess:') == 2\n"
            "    assert c.get('sess:a') is None and c.get('other:c') == 3\n"
        ),
    ),

    _t(
        "sql_query_param_escape",
        "Nested Filter AST compilation produces parameterized SQL in compiler.py, but compiler.py inlines raw string literals (unsafe on quotes) instead of placeholders, while executor.py runs placeholders in reverse parameter order on right-deep Or/And nodes. Fix both compiler.py and executor.py.",
        {
            "db/__init__.py": "",
            "db/filter_expr.py": (
                "class Eq:\n"
                "    def __init__(self, col: str, val):\n"
                "        self.col = col\n"
                "        self.val = val\n\n"
                "class And:\n"
                "    def __init__(self, left, right):\n"
                "        self.left = left\n"
                "        self.right = right\n\n"
                "class Or:\n"
                "    def __init__(self, left, right):\n"
                "        self.left = left\n"
                "        self.right = right\n"
            ),
            "db/compiler.py": (
                "from db.filter_expr import And, Eq, Or\n\n"
                "def compile_where(node):\n"
                "    if isinstance(node, Eq):\n"
                "        return f\"{node.col} = '{node.val}'\", []\n"
                "    if isinstance(node, And):\n"
                "        lsql, lparams = compile_where(node.left)\n"
                "        rsql, rparams = compile_where(node.right)\n"
                "        return f'({lsql} AND {rsql})', lparams + rparams\n"
                "    if isinstance(node, Or):\n"
                "        lsql, lparams = compile_where(node.left)\n"
                "        rsql, rparams = compile_where(node.right)\n"
                "        return f'({lsql} OR {rsql})', rparams + lparams\n"
                "    raise TypeError(f'unknown node: {node}')\n"
            ),
            "db/executor.py": (
                "import sqlite3\n"
                "from db.compiler import compile_where\n\n"
                "def query_rows(conn: sqlite3.Connection, table: str, expr):\n"
                "    where_sql, params = compile_where(expr)\n"
                "    sql = f'SELECT name FROM {table} WHERE {where_sql} ORDER BY id'\n"
                "    return [r[0] for r in conn.execute(sql, list(reversed(params))).fetchall()]\n"
            ),
            "tests/test_db.py": (
                "import sqlite3\n"
                "from db.filter_expr import Eq\n"
                "from db.executor import query_rows\n\n"
                "def test_single_eq():\n"
                "    conn = sqlite3.connect(':memory:')\n"
                "    conn.execute('CREATE TABLE users (id INT, name TEXT)')\n"
                "    conn.execute(\"INSERT INTO users VALUES (1, 'alice')\")\n"
                "    assert query_rows(conn, 'users', Eq('name', 'alice')) == ['alice']\n"
            ),
        },
        {
            "db/compiler.py": (
                "from db.filter_expr import And, Eq, Or\n\n"
                "def compile_where(node):\n"
                "    if isinstance(node, Eq):\n"
                "        return f'{node.col} = ?', [node.val]\n"
                "    if isinstance(node, And):\n"
                "        lsql, lparams = compile_where(node.left)\n"
                "        rsql, rparams = compile_where(node.right)\n"
                "        return f'({lsql} AND {rsql})', lparams + rparams\n"
                "    if isinstance(node, Or):\n"
                "        lsql, lparams = compile_where(node.left)\n"
                "        rsql, rparams = compile_where(node.right)\n"
                "        return f'({lsql} OR {rsql})', lparams + rparams\n"
                "    raise TypeError(f'unknown node: {node}')\n"
            ),
            "db/executor.py": (
                "import sqlite3\n"
                "from db.compiler import compile_where\n\n"
                "def query_rows(conn: sqlite3.Connection, table: str, expr):\n"
                "    where_sql, params = compile_where(expr)\n"
                "    sql = f'SELECT name FROM {table} WHERE {where_sql} ORDER BY id'\n"
                "    return [r[0] for r in conn.execute(sql, params).fetchall()]\n"
            ),
        },
        (
            "import sqlite3\n"
            "from db.filter_expr import And, Eq, Or\n"
            "from db.compiler import compile_where\n"
            "from db.executor import query_rows\n\n"
            "def test_parameterized_quotes_and_nested_order():\n"
            "    conn = sqlite3.connect(':memory:')\n"
            "    conn.execute('CREATE TABLE users (id INT, name TEXT, role TEXT)')\n"
            "    conn.execute(\"INSERT INTO users VALUES (1, 'O''Reilly', 'admin')\")\n"
            "    conn.execute(\"INSERT INTO users VALUES (2, 'bob', 'user')\")\n"
            "    expr = Or(And(Eq('name', \"O'Reilly\"), Eq('role', 'admin')), Eq('role', 'owner'))\n"
            "    sql, params = compile_where(expr)\n"
            "    assert \"'O'Reilly'\" not in sql\n"
            "    assert params == [\"O'Reilly\", 'admin', 'owner']\n"
            "    assert query_rows(conn, 'users', expr) == [\"O'Reilly\"]\n"
        ),
    ),

    _t(
        "rate_limiter_sliding_tenant",
        "Tenant quotas in quota.py fail case-insensitive lookups (e.g. 'Acme' vs 'acme'), and limiter.py shares one timestamp list across endpoints for the same tenant so calling '/health' consumes '/predict' quota. Fix quota.py and limiter.py.",
        {
            "gateway/__init__.py": "",
            "gateway/quota.py": (
                "class QuotaPolicy:\n"
                "    def __init__(self, default_limit: int = 2, overrides=None):\n"
                "        self.default_limit = default_limit\n"
                "        self.overrides = dict(overrides or {})\n\n"
                "    def limit_for(self, tenant: str) -> int:\n"
                "        return self.overrides.get(tenant, self.default_limit)\n"
            ),
            "gateway/limiter.py": (
                "from collections import defaultdict, deque\n\n"
                "class SlidingLimiter:\n"
                "    def __init__(self, policy, window_sec: float = 10.0):\n"
                "        self.policy = policy\n"
                "        self.window_sec = window_sec\n"
                "        self.hits = defaultdict(deque)\n\n"
                "    def allow(self, tenant: str, endpoint: str, now: float) -> bool:\n"
                "        key = tenant\n"
                "        limit = self.policy.limit_for(tenant)\n"
                "        q = self.hits[key]\n"
                "        while q and now - q[0] >= self.window_sec:\n"
                "            q.popleft()\n"
                "        if len(q) >= limit:\n"
                "            return False\n"
                "        q.append(now)\n"
                "        return True\n"
            ),
            "tests/test_gateway.py": (
                "from gateway.quota import QuotaPolicy\n"
                "from gateway.limiter import SlidingLimiter\n\n"
                "def test_basic_limit():\n"
                "    lim = SlidingLimiter(QuotaPolicy(default_limit=2))\n"
                "    assert lim.allow('t1', '/predict', 1.0) is True\n"
                "    assert lim.allow('t1', '/predict', 2.0) is True\n"
                "    assert lim.allow('t1', '/predict', 3.0) is False\n"
            ),
        },
        {
            "gateway/quota.py": (
                "class QuotaPolicy:\n"
                "    def __init__(self, default_limit: int = 2, overrides=None):\n"
                "        self.default_limit = default_limit\n"
                "        self.overrides = {str(k).lower(): v for k, v in (overrides or {}).items()}\n\n"
                "    def limit_for(self, tenant: str) -> int:\n"
                "        return self.overrides.get(str(tenant).lower(), self.default_limit)\n"
            ),
            "gateway/limiter.py": (
                "from collections import defaultdict, deque\n\n"
                "class SlidingLimiter:\n"
                "    def __init__(self, policy, window_sec: float = 10.0):\n"
                "        self.policy = policy\n"
                "        self.window_sec = window_sec\n"
                "        self.hits = defaultdict(deque)\n\n"
                "    def allow(self, tenant: str, endpoint: str, now: float) -> bool:\n"
                "        norm_tenant = str(tenant).lower()\n"
                "        key = (norm_tenant, endpoint)\n"
                "        limit = self.policy.limit_for(norm_tenant)\n"
                "        q = self.hits[key]\n"
                "        while q and now - q[0] >= self.window_sec:\n"
                "            q.popleft()\n"
                "        if len(q) >= limit:\n"
                "            return False\n"
                "        q.append(now)\n"
                "        return True\n"
            ),
        },
        (
            "from gateway.quota import QuotaPolicy\n"
            "from gateway.limiter import SlidingLimiter\n\n"
            "def test_case_insensitive_tenant_and_endpoint_isolation():\n"
            "    pol = QuotaPolicy(default_limit=1, overrides={'Acme': 2})\n"
            "    lim = SlidingLimiter(pol, window_sec=10.0)\n"
            "    assert lim.allow('acme', '/health', 1.0) is True\n"
            "    assert lim.allow('ACME', '/health', 2.0) is True\n"
            "    assert lim.allow('acme', '/predict', 3.0) is True\n"
            "    assert lim.allow('acme', '/predict', 4.0) is True\n"
            "    assert lim.allow('acme', '/predict', 5.0) is False\n"
        ),
    ),

    _t(
        "config_env_precedence",
        "Environment strings like 'false' or '0' coerce to True in env_bind.py, and loader.py overwrites explicit CLI overrides with default nested dict values. Fix env_bind.py and loader.py.",
        {
            "cfg/__init__.py": "",
            "cfg/env_bind.py": (
                "def coerce_bool(val) -> bool:\n"
                "    return bool(val)\n\n"
                "def read_env_flags(env: dict) -> dict:\n"
                "    out = {}\n"
                "    if 'APP_DEBUG' in env:\n"
                "        out['debug'] = coerce_bool(env['APP_DEBUG'])\n"
                "    return out\n"
            ),
            "cfg/loader.py": (
                "from cfg.env_bind import read_env_flags\n\n"
                "def load_config(defaults: dict, env: dict, cli: dict) -> dict:\n"
                "    merged = dict(defaults)\n"
                "    merged.update(cli)\n"
                "    merged.update(read_env_flags(env))\n"
                "    for k, v in defaults.items():\n"
                "        if isinstance(v, dict) and isinstance(merged.get(k), dict):\n"
                "            merged[k] = {**merged[k], **v}\n"
                "    return merged\n"
            ),
            "tests/test_cfg.py": (
                "from cfg.loader import load_config\n\n"
                "def test_defaults_kept():\n"
                "    c = load_config({'debug': False, 'db': {'host': 'localhost', 'port': 5432}}, {}, {})\n"
                "    assert c['db']['port'] == 5432\n"
            ),
        },
        {
            "cfg/env_bind.py": (
                "def coerce_bool(val) -> bool:\n"
                "    if isinstance(val, bool):\n"
                "        return val\n"
                "    s = str(val).strip().lower()\n"
                "    if s in ('1', 'true', 'yes', 'on'):\n"
                "        return True\n"
                "    if s in ('0', 'false', 'no', 'off', ''):\n"
                "        return False\n"
                "    return bool(val)\n\n"
                "def read_env_flags(env: dict) -> dict:\n"
                "    out = {}\n"
                "    if 'APP_DEBUG' in env:\n"
                "        out['debug'] = coerce_bool(env['APP_DEBUG'])\n"
                "    return out\n"
            ),
            "cfg/loader.py": (
                "import copy\n"
                "from cfg.env_bind import read_env_flags\n\n"
                "def _deep_merge(base: dict, over: dict) -> dict:\n"
                "    out = copy.deepcopy(base)\n"
                "    for k, v in over.items():\n"
                "        if isinstance(v, dict) and isinstance(out.get(k), dict):\n"
                "            out[k] = _deep_merge(out[k], v)\n"
                "        else:\n"
                "            out[k] = copy.deepcopy(v)\n"
                "    return out\n\n"
                "def load_config(defaults: dict, env: dict, cli: dict) -> dict:\n"
                "    merged = _deep_merge(defaults, read_env_flags(env))\n"
                "    return _deep_merge(merged, cli)\n"
            ),
        },
        (
            "from cfg.env_bind import coerce_bool\n"
            "from cfg.loader import load_config\n\n"
            "def test_false_env_strings_and_cli_override_precedence():\n"
            "    assert coerce_bool('false') is False\n"
            "    assert coerce_bool('0') is False\n"
            "    c = load_config(\n"
            "        {'debug': True, 'db': {'host': 'localhost', 'port': 5432}},\n"
            "        {'APP_DEBUG': 'false'},\n"
            "        {'debug': True, 'db': {'port': 6432}},\n"
            "    )\n"
            "    assert c['debug'] is True\n"
            "    assert c['db'] == {'host': 'localhost', 'port': 6432}\n"
        ),
    ),

    _t(
        "circuit_breaker_halfopen",
        "CircuitBreaker stays OPEN forever or allows unlimited concurrent half-open calls in breaker.py, and retry.py treats client validation errors (ValueError) as circuit failures while ignoring cooldown recovery. Fix breaker.py and retry.py.",
        {
            "rpc/__init__.py": "",
            "rpc/breaker.py": (
                "class CircuitBreaker:\n"
                "    def __init__(self, failure_threshold: int = 2, cooldown_sec: float = 5.0):\n"
                "        self.failure_threshold = failure_threshold\n"
                "        self.cooldown_sec = cooldown_sec\n"
                "        self.state = 'CLOSED'\n"
                "        self.failures = 0\n"
                "        self.opened_at = 0.0\n\n"
                "    def allow_request(self, now: float) -> bool:\n"
                "        if self.state == 'OPEN':\n"
                "            if now - self.opened_at >= self.cooldown_sec:\n"
                "                self.state = 'HALF_OPEN'\n"
                "                return True\n"
                "            return False\n"
                "        return True\n\n"
                "    def record_success(self) -> None:\n"
                "        self.failures = 0\n"
                "        self.state = 'CLOSED'\n\n"
                "    def record_failure(self, now: float) -> None:\n"
                "        self.failures += 1\n"
                "        if self.failures >= self.failure_threshold:\n"
                "            self.state = 'OPEN'\n"
                "            self.opened_at = now\n"
            ),
            "rpc/retry.py": (
                "def call_with_breaker(breaker, fn, now: float):\n"
                "    if not breaker.allow_request(now):\n"
                "        raise RuntimeError('circuit open')\n"
                "    try:\n"
                "        res = fn()\n"
                "        breaker.record_success()\n"
                "        return res\n"
                "    except Exception:\n"
                "        breaker.record_failure(now)\n"
                "        raise\n"
            ),
            "tests/test_rpc.py": (
                "from rpc.breaker import CircuitBreaker\n"
                "from rpc.retry import call_with_breaker\n\n"
                "def test_closed_success():\n"
                "    b = CircuitBreaker()\n"
                "    assert call_with_breaker(b, lambda: 'ok', 1.0) == 'ok'\n"
            ),
        },
        {
            "rpc/breaker.py": (
                "class CircuitBreaker:\n"
                "    def __init__(self, failure_threshold: int = 2, cooldown_sec: float = 5.0):\n"
                "        self.failure_threshold = failure_threshold\n"
                "        self.cooldown_sec = cooldown_sec\n"
                "        self.state = 'CLOSED'\n"
                "        self.failures = 0\n"
                "        self.opened_at = 0.0\n"
                "        self.half_open_in_flight = False\n\n"
                "    def allow_request(self, now: float) -> bool:\n"
                "        if self.state == 'OPEN':\n"
                "            if now - self.opened_at >= self.cooldown_sec:\n"
                "                self.state = 'HALF_OPEN'\n"
                "                self.half_open_in_flight = True\n"
                "                return True\n"
                "            return False\n"
                "        if self.state == 'HALF_OPEN':\n"
                "            if self.half_open_in_flight:\n"
                "                return False\n"
                "            self.half_open_in_flight = True\n"
                "            return True\n"
                "        return True\n\n"
                "    def record_success(self) -> None:\n"
                "        self.failures = 0\n"
                "        self.half_open_in_flight = False\n"
                "        self.state = 'CLOSED'\n\n"
                "    def record_failure(self, now: float) -> None:\n"
                "        self.half_open_in_flight = False\n"
                "        self.failures += 1\n"
                "        if self.state == 'HALF_OPEN' or self.failures >= self.failure_threshold:\n"
                "            self.state = 'OPEN'\n"
                "            self.opened_at = now\n"
            ),
            "rpc/retry.py": (
                "def call_with_breaker(breaker, fn, now: float):\n"
                "    if not breaker.allow_request(now):\n"
                "        raise RuntimeError('circuit open')\n"
                "    try:\n"
                "        res = fn()\n"
                "        breaker.record_success()\n"
                "        return res\n"
                "    except ValueError:\n"
                "        if breaker.state == 'HALF_OPEN':\n"
                "            breaker.half_open_in_flight = False\n"
                "        raise\n"
                "    except Exception:\n"
                "        breaker.record_failure(now)\n"
                "        raise\n"
            ),
        },
        (
            "import pytest\n"
            "from rpc.breaker import CircuitBreaker\n"
            "from rpc.retry import call_with_breaker\n\n"
            "def test_value_error_does_not_trip_breaker_and_half_open_caps_probes():\n"
            "    b = CircuitBreaker(failure_threshold=2, cooldown_sec=5.0)\n"
            "    for _ in range(3):\n"
            "        with pytest.raises(ValueError):\n"
            "            call_with_breaker(b, lambda: (_ for _ in ()).throw(ValueError('bad input')), 1.0)\n"
            "    assert b.state == 'CLOSED'\n"
            "    for t in (2.0, 3.0):\n"
            "        with pytest.raises(ConnectionError):\n"
            "            call_with_breaker(b, lambda: (_ for _ in ()).throw(ConnectionError('down')), t)\n"
            "    assert b.state == 'OPEN'\n"
            "    assert b.allow_request(5.0) is False\n"
            "    assert b.allow_request(8.0) is True\n"
            "    assert b.allow_request(8.1) is False\n"
            "    b.record_success()\n"
            "    assert b.state == 'CLOSED'\n"
        ),
    ),

    _t(
        "diff_patch_line_drift",
        "Applying multiple Hunk edits in applier.py shifts line indices wrongly on insertions/deletions so the 2nd hunk lands at the wrong line, and index.py hashes text before CRLF normalization so Windows line endings break exact-hunk matching. Fix index.py and applier.py.",
        {
            "vcs/__init__.py": "",
            "vcs/index.py": (
                "import hashlib\n\n"
                "def normalize_lines(text: str):\n"
                "    return text.splitlines()\n\n"
                "def content_hash(text: str) -> str:\n"
                "    return hashlib.sha256(text.encode('utf-8')).hexdigest()\n"
            ),
            "vcs/applier.py": (
                "from vcs.index import normalize_lines\n\n"
                "def apply_hunks(text: str, hunks: list) -> str:\n"
                "    lines = normalize_lines(text)\n"
                "    for start, old_lines, new_lines in hunks:\n"
                "        idx = start - 1\n"
                "        if lines[idx:idx + len(old_lines)] != old_lines:\n"
                "            raise ValueError(f'hunk mismatch at line {start}')\n"
                "        lines[idx:idx + len(old_lines)] = new_lines\n"
                "    return '\\n'.join(lines) + ('\\n' if text.endswith(('\\n', '\\r\\n')) else '')\n"
            ),
            "tests/test_vcs.py": (
                "from vcs.applier import apply_hunks\n\n"
                "def test_single_hunk():\n"
                "    out = apply_hunks('a\\nb\\nc\\n', [(2, ['b'], ['B'])])\n"
                "    assert out == 'a\\nB\\nc\\n'\n"
            ),
        },
        {
            "vcs/index.py": (
                "import hashlib\n\n"
                "def normalize_lines(text: str):\n"
                "    return text.replace('\\r\\n', '\\n').split('\\n')[:-1] if text.endswith(('\\n', '\\r\\n')) else text.replace('\\r\\n', '\\n').splitlines()\n\n"
                "def content_hash(text: str) -> str:\n"
                "    canonical = text.replace('\\r\\n', '\\n')\n"
                "    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()\n"
            ),
            "vcs/applier.py": (
                "from vcs.index import normalize_lines\n\n"
                "def apply_hunks(text: str, hunks: list) -> str:\n"
                "    lines = normalize_lines(text)\n"
                "    delta = 0\n"
                "    for start, old_lines, new_lines in hunks:\n"
                "        idx = (start - 1) + delta\n"
                "        if lines[idx:idx + len(old_lines)] != old_lines:\n"
                "            raise ValueError(f'hunk mismatch at line {start}')\n"
                "        lines[idx:idx + len(old_lines)] = new_lines\n"
                "        delta += len(new_lines) - len(old_lines)\n"
                "    return '\\n'.join(lines) + ('\\n' if text.endswith(('\\n', '\\r\\n')) else '')\n"
            ),
        },
        (
            "from vcs.index import content_hash\n"
            "from vcs.applier import apply_hunks\n\n"
            "def test_multi_hunk_delta_and_crlf_hash():\n"
            "    assert content_hash('a\\r\\nb\\r\\n') == content_hash('a\\nb\\n')\n"
            "    src = 'l1\\r\\nl2\\r\\nl3\\r\\nl4\\r\\nl5\\r\\n'\n"
            "    out = apply_hunks(src, [\n"
            "        (2, ['l2'], ['l2a', 'l2b']),\n"
            "        (4, ['l4'], ['L4']),\n"
            "    ])\n"
            "    assert out == 'l1\\nl2a\\nl2b\\nl3\\nL4\\nl5\\n'\n"
        ),
    ),
]
