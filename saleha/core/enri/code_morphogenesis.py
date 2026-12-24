"""ENRI-4 Verified Code Morphogenesis Engine.

Enables safe, reversible, test-verified Python AST/module rewriting:
1. Validates candidate source with ast.parse (zero syntax hallucinations).
2. Runs the caller's real test command in an isolated temporary workspace.
3. Applies the change to the target file ONLY if the subprocess exits 0.
4. Leaves the target file byte-for-byte untouched on any failure or timeout.
"""

from __future__ import annotations

import ast
import hashlib
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from saleha.core.memory.hdc_memory import HDCMemoryStore


@dataclass(frozen=True)
class MorphogenesisResult:
    """Measured outcome of a verified code-rewriting attempt."""

    applied: bool
    did_run: bool
    exit_code: int | None
    reason: str
    before_sha256: str
    after_sha256: str
    stdout_tail: str = ""
    stderr_tail: str = ""


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify_and_apply_module_rewrite(
    target_file: Path,
    candidate_source: str,
    workspace_root: Path,
    test_command: Sequence[str],
    timeout_s: float = 30.0,
) -> MorphogenesisResult:
    """Verify candidate_source in an isolated copy before overwriting target_file."""
    target = Path(target_file).resolve()
    root = Path(workspace_root).resolve()
    if not target.is_file():
        raise FileNotFoundError(f"Target file not found: {target}")
    if not test_command:
        raise ValueError("test_command must be non-empty")

    original_source = target.read_text(encoding="utf-8")
    before_hash = _sha256_text(original_source)

    try:
        ast.parse(candidate_source)
    except SyntaxError as exc:
        return MorphogenesisResult(
            applied=False,
            did_run=False,
            exit_code=None,
            reason=f"syntax_error: {exc.msg} (line {exc.lineno})",
            before_sha256=before_hash,
            after_sha256=before_hash,
        )

    rel_target = target.relative_to(root)
    with tempfile.TemporaryDirectory() as tmp:
        sandbox_root = Path(tmp) / "sandbox"
        shutil.copytree(
            root,
            sandbox_root,
            ignore=shutil.ignore_patterns(
                ".git", ".venv", ".venv_train", "__pycache__", ".pytest_cache"
            ),
        )
        sandbox_target = sandbox_root / rel_target
        sandbox_target.write_text(candidate_source, encoding="utf-8")

        cmd = [sys.executable if part == "{python}" else part for part in test_command]
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(sandbox_root),
                capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return MorphogenesisResult(
                applied=False,
                did_run=True,
                exit_code=None,
                reason="timeout",
                before_sha256=before_hash,
                after_sha256=before_hash,
            )

        if proc.returncode != 0:
            return MorphogenesisResult(
                applied=False,
                did_run=True,
                exit_code=proc.returncode,
                reason=f"tests_failed (exit_code={proc.returncode})",
                before_sha256=before_hash,
                after_sha256=before_hash,
                stdout_tail=proc.stdout[-400:],
                stderr_tail=proc.stderr[-400:],
            )

    # Physical subprocess exited 0: safe to commit to target_file.
    target.write_text(candidate_source, encoding="utf-8")
    after_hash = _sha256_text(candidate_source)
    return MorphogenesisResult(
        applied=True,
        did_run=True,
        exit_code=0,
        reason="verified_and_applied",
        before_sha256=before_hash,
        after_sha256=after_hash,
        stdout_tail=proc.stdout[-400:],
        stderr_tail=proc.stderr[-400:],
    )


def synthesize_best_rewrite(
    target_file: Path,
    candidates: Sequence[tuple[str, str]],
    workspace_root: Path,
    test_command: Sequence[str],
    timeout_s: float = 30.0,
) -> tuple[str | None, MorphogenesisResult]:
    """Try multiple (label, source) candidates and apply the first verified one."""
    last_result = MorphogenesisResult(
        applied=False,
        did_run=False,
        exit_code=None,
        reason="no_candidates",
        before_sha256="",
        after_sha256="",
    )
    for label, source in candidates:
        res = verify_and_apply_module_rewrite(
            target_file=target_file,
            candidate_source=source,
            workspace_root=workspace_root,
            test_command=test_command,
            timeout_s=timeout_s,
        )
        last_result = res
        if res.applied:
            return label, res
    return None, last_result


def verify_and_apply_multi_file_rewrite(
    file_rewrites: Sequence[tuple[Path, str]],
    workspace_root: Path,
    test_command: Sequence[str],
    timeout_s: float = 30.0,
) -> MorphogenesisResult:
    """Verify a chunked multi-file rewrite together in one isolated sandbox before applying."""
    root = Path(workspace_root).resolve()
    if not file_rewrites:
        raise ValueError("file_rewrites must be non-empty")

    originals: list[tuple[Path, str, str]] = []
    for target_file, cand_src in file_rewrites:
        target = Path(target_file).resolve()
        if not target.is_file():
            raise FileNotFoundError(f"Target file not found: {target}")
        orig = target.read_text(encoding="utf-8")
        try:
            ast.parse(cand_src)
        except SyntaxError as exc:
            h = _sha256_text(orig)
            return MorphogenesisResult(
                applied=False,
                did_run=False,
                exit_code=None,
                reason=f"syntax_error in {target.name}: {exc.msg} (line {exc.lineno})",
                before_sha256=h,
                after_sha256=h,
            )
        originals.append((target, orig, cand_src))

    before_bundle = _sha256_text("\n".join(orig for _, orig, _ in originals))
    with tempfile.TemporaryDirectory() as tmp:
        sandbox_root = Path(tmp) / "sandbox"
        shutil.copytree(
            root,
            sandbox_root,
            ignore=shutil.ignore_patterns(
                ".git", ".venv", ".venv_train", "__pycache__", ".pytest_cache"
            ),
        )
        for target, _, cand_src in originals:
            sandbox_target = sandbox_root / target.relative_to(root)
            sandbox_target.write_text(cand_src, encoding="utf-8")

        cmd = [sys.executable if part == "{python}" else part for part in test_command]
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(sandbox_root),
                capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired:
            return MorphogenesisResult(
                applied=False,
                did_run=True,
                exit_code=None,
                reason="timeout",
                before_sha256=before_bundle,
                after_sha256=before_bundle,
            )

        if proc.returncode != 0:
            return MorphogenesisResult(
                applied=False,
                did_run=True,
                exit_code=proc.returncode,
                reason=f"tests_failed (exit_code={proc.returncode})",
                before_sha256=before_bundle,
                after_sha256=before_bundle,
                stdout_tail=proc.stdout[-400:],
                stderr_tail=proc.stderr[-400:],
            )

    for target, _, cand_src in originals:
        target.write_text(cand_src, encoding="utf-8")
    after_bundle = _sha256_text("\n".join(cand for _, _, cand in originals))
    return MorphogenesisResult(
        applied=True,
        did_run=True,
        exit_code=0,
        reason="verified_and_applied_multi",
        before_sha256=before_bundle,
        after_sha256=after_bundle,
        stdout_tail=proc.stdout[-400:],
        stderr_tail=proc.stderr[-400:],
    )


@dataclass(frozen=True)
class SelfHealingRewriteResult:
    """Outcome of closed-loop stderr-feedback test-time self-healing."""

    solved: bool
    attempts: int
    final_result: MorphogenesisResult
    history: tuple[str, ...]
    compounded_to_hdc: bool = False


def self_healing_rewrite(
    target_file: Path,
    workspace_root: Path,
    test_command: Sequence[str],
    generator_fn: Callable[[int, str, str], str],
    max_attempts: int = 3,
    timeout_s: float = 30.0,
    hdc: HDCMemoryStore | None = None,
    bug_signature: str = "",
) -> SelfHealingRewriteResult:
    """Iteratively repair target_file using real pytest stdout/stderr feedback."""
    target = Path(target_file).resolve()
    original_src = target.read_text(encoding="utf-8")
    prev_code = original_src
    last_feedback = ""
    seen_hashes: set[str] = set()
    history: list[str] = []
    last_res = MorphogenesisResult(
        applied=False,
        did_run=False,
        exit_code=None,
        reason="no_attempts",
        before_sha256=_sha256_text(original_src),
        after_sha256=_sha256_text(original_src),
    )

    for attempt in range(1, max(1, max_attempts) + 1):
        candidate_src = generator_fn(attempt, prev_code, last_feedback)
        cand_hash = _sha256_text(candidate_src)
        if cand_hash in seen_hashes:
            history.append(f"attempt {attempt}: duplicate_candidate_aborted")
            last_res = MorphogenesisResult(
                applied=False,
                did_run=False,
                exit_code=last_res.exit_code,
                reason="limit_cycle_duplicate_candidate",
                before_sha256=last_res.before_sha256,
                after_sha256=last_res.before_sha256,
                stdout_tail=last_res.stdout_tail,
                stderr_tail=last_res.stderr_tail,
            )
            break
        seen_hashes.add(cand_hash)

        res = verify_and_apply_module_rewrite(
            target_file=target,
            candidate_source=candidate_src,
            workspace_root=workspace_root,
            test_command=test_command,
            timeout_s=timeout_s,
        )
        last_res = res
        history.append(f"attempt {attempt}: {res.reason}")
        if res.applied:
            compounded = False
            if hdc is not None and bug_signature.strip():
                hdc.store_pattern(bug_signature.strip(), candidate_src)
                compounded = True
            return SelfHealingRewriteResult(
                solved=True,
                attempts=attempt,
                final_result=res,
                history=tuple(history),
                compounded_to_hdc=compounded,
            )

        prev_code = candidate_src
        combined_err = (res.stdout_tail + "\n" + res.stderr_tail).strip()
        last_feedback = combined_err or res.reason

    return SelfHealingRewriteResult(
        solved=False,
        attempts=len(history),
        final_result=last_res,
        history=tuple(history),
        compounded_to_hdc=False,
    )
