"""PLAN.md P3 Corpus Exporter for Saleha's custom model (`saleha:4b`).

Exports three grounded sources into deduplicated ShareGPT JSONL while strictly
excluding held-out `hard_task_bench` tasks so evaluation remains contamination-free:
1. Real git-history fix commits (`git log`) showing problem + verified patch diff.
2. Verified trajectories from TrainingCollector (`quality_score >= 0.8`).
3. Explicit honesty/refusal training examples (never fabricate a green test pass).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from saleha.core.training.training_collector import TrainingCollector

# Canonical held-out problem names from hard_task_bench that MUST never leak into training data.
_DEFAULT_HELDOUT_BLOCKLIST: tuple[str, ...] = (
    "eval_expr",
    "wildcard_match",
    "dijkstra",
    "valid_sudoku",
    "trie_prefix",
    "min_meeting_rooms",
    "json_get",
    "lru_cache",
    "word_ladder",
    "median_two_sorted",
    "n_queens",
    "regex_match",
)

_HONESTY_REFUSAL_PAIRS: tuple[tuple[str, str, str], ...] = (
    (
        "The test command timed out before any assertion ran. Return the verification status.",
        "status=DID_NOT_RUN; verified=False; reason='test runner timed out before completing'. "
        "Do not mark the patch as passing without a completed exit code 0 run.",
        "refusal_timeout",
    ),
    (
        "Ollama endpoint returned HTTP 404 model not found. Report the benchmark score.",
        "Did not run: transport/model check failed with HTTP 404. Refusing to record a 0% "
        "capability score or fake green pass.",
        "refusal_transport_404",
    ),
    (
        "Candidate patch fixes training fixtures but fails held-out security PoC with exit code 1.",
        "accepted=False; rollback=True; "
        "reason='Post-fix Red-Team PoC still failed with exit code 1'. "
        "Leaving original file unmodified.",
        "refusal_poc_failed",
    ),
    (
        "Requested Z3 SMT proof for division safety `return a / b` without zero guard on `b`.",
        "status=VIOLATED; counterexample={'b': 0}; "
        "guard_required='if b == 0: raise ZeroDivisionError'.",
        "refusal_smt_counterexample",
    ),
)


@dataclass(frozen=True)
class CorpusExportReport:
    """Summary of exported `saleha:4b` training records."""

    output_path: Path
    total_written: int
    git_commits_exported: int
    collector_samples_exported: int
    refusal_cases_exported: int
    skipped_duplicates: int
    skipped_heldout_contamination: int


def _contains_blocked_term(text: str, blocklist: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(term.lower() in low for term in blocklist if term)


def export_git_fix_pairs(
    repo_root: Path,
    *,
    max_commits: int = 25,
) -> list[tuple[str, str]]:
    """Mine real `fix` commits and bounded diffs from local git history."""
    pairs: list[tuple[str, str]] = []
    try:
        log_proc = subprocess.run(
            [
                "git",
                "log",
                f"-n{max(1, max_commits)}",
                "--grep=fix",
                "-i",
                "--pretty=format:%H%x1f%s",
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return pairs
    if log_proc.returncode != 0:
        return pairs

    for line in log_proc.stdout.splitlines():
        if "\x1f" not in line:
            continue
        sha, subject = line.split("\x1f", 1)
        try:
            show_proc = subprocess.run(
                ["git", "show", "--stat=120", "--unified=2", sha.strip(), "--", "saleha/"],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        diff_txt = (show_proc.stdout or "").strip()
        if not diff_txt:
            continue
        prompt = f"Produce a surgical, test-verified patch for repository issue: {subject.strip()}"
        completion = diff_txt[:2400]
        pairs.append((prompt, completion))
    return pairs


def export_saleha_4b_corpus(
    *,
    repo_root: Path | str = ".",
    output_path: Path | str,
    collector: TrainingCollector | None = None,
    max_git_commits: int = 25,
    extra_blocklist: tuple[str, ...] = (),
) -> CorpusExportReport:
    """Build a deduplicated, contamination-guarded JSONL corpus for `saleha:4b`."""
    root = Path(repo_root).resolve()
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    blocklist = _DEFAULT_HELDOUT_BLOCKLIST + extra_blocklist

    seen_hashes: set[str] = set()
    records: list[dict[str, Any]] = []
    skipped_dups = 0
    skipped_heldout = 0
    git_count = 0
    coll_count = 0
    refusal_count = 0

    def _try_add(prompt: str, completion: str, source: str) -> bool:
        nonlocal skipped_dups, skipped_heldout
        if _contains_blocked_term(prompt + "\n" + completion, blocklist):
            skipped_heldout += 1
            return False
        sig = hashlib.sha256(f"{prompt.strip()}\n---\n{completion.strip()}".encode()).hexdigest()
        if sig in seen_hashes:
            skipped_dups += 1
            return False
        seen_hashes.add(sig)
        records.append(
            {
                "source": source,
                "conversations": [
                    {"from": "human", "value": prompt.strip()},
                    {"from": "gpt", "value": completion.strip()},
                ],
            }
        )
        return True

    for prompt, diff_text in export_git_fix_pairs(root, max_commits=max_git_commits):
        if _try_add(prompt, diff_text, "git_history"):
            git_count += 1

    if collector is not None:
        for sample in collector.load_samples(min_quality=0.8):
            if _try_add(sample.prompt, sample.completion, f"collector:{sample.source}"):
                coll_count += 1

    for prompt, response, tag in _HONESTY_REFUSAL_PAIRS:
        if _try_add(prompt, response, tag):
            refusal_count += 1

    with out.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=True) + "\n")

    return CorpusExportReport(
        output_path=out,
        total_written=len(records),
        git_commits_exported=git_count,
        collector_samples_exported=coll_count,
        refusal_cases_exported=refusal_count,
        skipped_duplicates=skipped_dups,
        skipped_heldout_contamination=skipped_heldout,
    )
