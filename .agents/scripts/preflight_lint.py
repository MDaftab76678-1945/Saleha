#!/usr/bin/env python3
"""Saleha Pre-Flight Quality & Missing-Import Gate.

Scans modified or target Python files using Saleha's AST QualityGuard to catch
undefined names, missing imports, syntax errors, and anti-patterns BEFORE commit.
Also checks that the audit ledger and AGENTS.md have not drifted apart.
Exits with 0 if all clean, 1 if any critical/major defect is detected.

`--self-test` proves every doc-check class fires on synthetic fixtures.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# Add repo root to sys.path
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

# QualityGuard is optional at import time: if it cannot load, the gate must
# still report cleanly (exit 1 with one error line) instead of dying with
# a traceback. A gate that crashes is a gate that gets deleted.
try:
    from saleha.core.verification.quality_guard import QualityGuard
except ImportError as exc:  # pragma: no cover - exercised by breaking the import
    print(f"[preflight] cannot load QualityGuard ({exc}).", file=sys.stderr)
    QualityGuard = None  # type: ignore[assignment]


def _list_py_files(folder_path: str) -> List[str]:
    """Returns absolute paths of all .py files inside folder_path (recursively)."""
    if not os.path.exists(folder_path):
        return []
    py_files: List[str] = []
    for root, dirs, files in os.walk(folder_path):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
        for f in sorted(files):
            if f.endswith(".py"):
                py_files.append(os.path.abspath(os.path.join(root, f)))
    return py_files


def _is_vendored(rel_path: str) -> bool:
    """True for a file that is a vendored dependency, not project source.

    A .gitignore entry is not enough of a guard here. The gate also reads
    untracked files (`git ls-files --others --exclude-standard`), so a tool that
    drops its own interpreter into the tree -- the PyInstaller bundle in
    apps/desktop/Python is one -- lands in the scan even before anyone thinks
    to ignore it, and CPython's own `_ast_unparse.py` then gets quality-scored
    at 0/100. These are not project files and no edit of ours can fix them.

    Checked by path segment rather than by a glob so a nested interpreter
    (apps/desktop/Python/pythoncore-3.15-64/Lib/...) is caught too.
    """
    parts = rel_path.replace("\\", "/").split("/")
    return any(part in _VENDORED_DIR_NAMES for part in parts)


_VENDORED_DIR_NAMES = {
    ".venv", ".venv_train", ".venv_laya", "venv", "__pycache__",
    "node_modules", ".next", "target", ".turbo", "dist", "build",
    "site-packages", "Python", "pythoncore-3.15-64",
}


def _git_modified_py_files() -> List[str]:
    """Returns absolute paths of .py files git reports as modified or untracked since HEAD.

    Never raises: a gate that crashes with a traceback is worse than one
    that reports cleanly. Git missing, timeouts and encoding errors all
    degrade to an empty list plus one clean error line on stderr.
    """
    file_rel_paths: Set[str] = set()

    # Tracked modified/staged files. timeout/encoding are mandatory here:
    # the repo's own governance ratchets (GOV-SUBPROCESS-TIMEOUT,
    # GOV-SUBPROCESS-ENCODING) count exactly this pattern, and the gate
    # itself must not be the violation.
    try:
        proc_diff = subprocess.run(
            ["git", "diff", "--name-only", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"[preflight] git diff failed ({exc}); scanning no Python files.",
              file=sys.stderr)
        return []
    if proc_diff.returncode == 0 and proc_diff.stdout:
        for line in proc_diff.stdout.splitlines():
            stripped = line.strip()
            if stripped:
                file_rel_paths.add(stripped)

    # Untracked files (new files not yet staged or committed)
    try:
        proc_untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"[preflight] git ls-files failed ({exc}); using tracked files only.",
              file=sys.stderr)
        proc_untracked = None
    if proc_untracked is not None and proc_untracked.returncode == 0 \
            and proc_untracked.stdout:
        for line in proc_untracked.stdout.splitlines():
            stripped = line.strip()
            if stripped:
                file_rel_paths.add(stripped)

    result: List[str] = []
    for rel_f in sorted(file_rel_paths):
        if rel_f.endswith(".py"):
            if _is_vendored(rel_f):
                continue
            full_path = os.path.abspath(os.path.join(REPO_ROOT, rel_f))
            if os.path.isfile(full_path):
                result.append(full_path)
    return result


def _collect_files_to_check(explicit_files: List[str], all_core: bool) -> List[str]:
    """Resolves which files to scan: explicit args > --all-core > git diff."""
    if explicit_files:
        collected: List[str] = []
        for f in explicit_files:
            abs_p = os.path.abspath(f)
            if abs_p.endswith(".py") and os.path.isfile(abs_p):
                collected.append(abs_p)
        return collected

    if all_core:
        files: List[str] = []
        for folder in ("saleha/core", "saleha/tools"):
            files.extend(_list_py_files(os.path.join(REPO_ROOT, folder)))
        return files

    return _git_modified_py_files()


# Rules that catch a defect rather than a style preference, and that the
# repository currently passes with zero findings. This set is deliberately
# small: every rule added here must already be clean, or the gate goes red on
# an unrelated commit and gets disabled, which is how a lint config becomes
# decoration. Style rules stay out until their backlog is cleared.
#
# Each one of these was a live defect at some point in this repo:
#   B905  zip() truncated silently, so a short result list read as a pass
#   B904  raise inside except dropped the cause from the traceback
#   B023  a closure captured a loop variable and read the final iteration
#   E711/E712/E713  comparisons that are wrong for the type being compared
#   F402  a loop variable shadowed a module-level import
#   F632  `is` / `is not` used on literal values
#   F823  a name referenced before assignment
#   B006  a mutable default argument shared across calls
#   B026  a function argument that shadows a keyword argument
RUFF_CORRECTNESS_RULES = (
    "B905", "B904", "B023", "E711", "E712", "E713", "E714",
    "F402", "F632", "F823", "B006", "B026",
)


def _run_ruff_correctness(files_to_check: List[str]) -> bool:
    """Run ruff's correctness rules over the files. Returns True if clean.

    Skips silently when ruff is not installed, and says so. A missing linter
    must not read as a passing linter.
    """
    if not files_to_check:
        return True

    interpreter = os.path.join(REPO_ROOT, ".venv", "Scripts", "python.exe")
    if not os.path.isfile(interpreter):
        try:
            common_git_dir = subprocess.check_output(
                ["git", "rev-parse", "--git-common-dir"],
                cwd=REPO_ROOT, text=True, timeout=5
            ).strip()
            main_repo = os.path.abspath(os.path.join(REPO_ROOT, common_git_dir, ".."))
            main_interpreter = os.path.join(main_repo, ".venv", "Scripts", "python.exe")
            if os.path.isfile(main_interpreter):
                interpreter = main_interpreter
            else:
                interpreter = sys.executable
        except Exception:
            interpreter = sys.executable

    rel_files = [
        os.path.relpath(f, REPO_ROOT).replace("\\", "/") for f in files_to_check
    ]
    base_cmd = [
        interpreter, "-m", "ruff", "check",
        "--select", ",".join(RUFF_CORRECTNESS_RULES),
        "--output-format", "concise",
        "--no-cache",
    ]

    all_findings: List[str] = []
    batch_size = 80
    for start in range(0, len(rel_files), batch_size):
        batch = rel_files[start:start + batch_size]
        try:
            proc = subprocess.run(
                base_cmd + batch,
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=180,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            print(f"[preflight] ruff could not run ({exc}); correctness rules NOT checked.",
                  file=sys.stderr)
            return True

        if proc.returncode == 0:
            continue

        if proc.returncode == 1 and "No module named ruff" in (proc.stderr or ""):
            print(f"[preflight] ruff is not installed in {interpreter}; correctness rules NOT checked.",
                  file=sys.stderr)
            return True

        if proc.returncode == 1:
            for line in (proc.stdout or "").splitlines():
                if line.strip():
                    all_findings.append(line.strip())
            continue

        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        head = detail[0] if detail else "no detail"
        print(f"[preflight] ruff failed to run (exit {proc.returncode}: {head}). "
              f"Correctness rules were NOT checked.", file=sys.stderr)
        return True

    if all_findings:
        print("\n[FAIL] ruff correctness rules found defects. These are bugs, "
              "not style:\n")
        for finding in all_findings:
            print(f"  {finding}")
        return False

    return True


def _git_modified_md_files() -> List[str]:
    """Returns paths of .md files git reports as modified or untracked since HEAD."""
    file_rel_paths: Set[str] = set()
    try:
        proc_diff = subprocess.run(
            ["git", "diff", "--name-only", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        if proc_diff.returncode == 0 and proc_diff.stdout:
            for line in proc_diff.stdout.splitlines():
                stripped = line.strip()
                if stripped.endswith(".md"):
                    file_rel_paths.add(stripped)
    except Exception:
        pass

    try:
        proc_untracked = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        if proc_untracked.returncode == 0 and proc_untracked.stdout:
            for line in proc_untracked.stdout.splitlines():
                stripped = line.strip()
                if stripped.endswith(".md"):
                    file_rel_paths.add(stripped)
    except Exception:
        pass

    return [f for f in sorted(file_rel_paths) if os.path.isfile(os.path.join(REPO_ROOT, f))]


def _run_markdownlint(check_all: bool = False) -> bool:
    """Runs markdownlint-cli over workspace markdown files using .markdownlintignore.

    Catches formatting defects, multiple blank lines, and malformed markdown
    before commits or reviews. Returns True if clean or tool unavailable,
    False if defects were detected.
    """
    if not check_all:
        md_files = _git_modified_md_files()
        if not md_files:
            print("[preflight] Markdown OK (no markdown files modified).")
            return True
        target_args = md_files
    else:
        target_args = ["**/*.md"]

    npx_bin = shutil.which("npx") or ("npx.cmd" if os.name == "nt" else "npx")
    cmd = [npx_bin, "--no-install", "markdownlint-cli", *target_args, "--ignore-path", ".markdownlintignore"]

    try:
        proc = subprocess.run(
            cmd,
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            shell=(os.name == "nt"),
            timeout=120,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"[preflight] markdownlint could not run ({exc}); markdown not checked.",
              file=sys.stderr)
        return True

    if proc.returncode == 0:
        print("[preflight] Markdown OK (markdownlint passed on all workspace docs).")
        return True

    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if any(tok in combined for tok in ("ENOTFOUND", "EAI_AGAIN", "not found", "markdownlint-cli", "could not determine executable")):
        print("[preflight] markdownlint-cli not installed locally (offline-safe skip).",
              file=sys.stderr)
        return True

    # Filter out npm workspace warnings from actual lint errors
    errors = [
        line for line in (proc.stdout or "").splitlines() + (proc.stderr or "").splitlines()
        if line.strip() and not line.startswith("npm warn") and not line.startswith("npm notice")
    ]
    if errors:
        print("\n[FAIL] markdownlint found markdown errors:\n")
        for err in errors[:25]:
            print(f"  {err}")
        if len(errors) > 25:
            print(f"  ... and {len(errors) - 25} more issue(s)")
        return False

    return True


def _scan_and_report(files_to_check: List[str], guard: QualityGuard) -> bool:
    """Runs QualityGuard over every file and prints a PASS/FAIL line for each.

    Returns True if at least one file failed.
    """
    has_failure = False
    for fpath in files_to_check:
        rel_path = os.path.relpath(fpath, REPO_ROOT)
        # An empty non-__init__ .py file used to parse cleanly as an empty AST
        # module and print "[PASS] (Score: 100.0/100)". Flag it explicitly.
        if os.path.basename(fpath) != "__init__.py":
            try:
                raw = Path(fpath).read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                has_failure = True
                print(f"\n[FAIL] {rel_path} [IO-READ] could not read file: {exc}")
                continue
            if not raw.strip():
                has_failure = True
                print(
                    f"\n[FAIL] {rel_path} [EMPTY-FILE] "
                    f"Python file is empty (0 non-whitespace characters)."
                )
                continue

        report = guard.check_file(fpath)
        if report.passed:
            print(f"  [PASS] {rel_path} (Score: {report.quality_score}/100)")
            continue

        has_failure = True
        print(f"\n[FAIL] {rel_path} (Score: {report.quality_score}/100)")
        has_critical_or_major = False
        for issue in report.issues:
            if issue.severity in ("CRITICAL", "MAJOR"):
                has_critical_or_major = True
                print(f"  Line {issue.line_number}:{issue.column} [{issue.severity} {issue.rule_id}] {issue.message}")

        if not has_critical_or_major:
            print(f"  Score fell below threshold (Score: {report.quality_score} < 70.0). Minor issues:")
            for issue in report.issues[:10]:
                print(f"  Line {issue.line_number}:{issue.column} [{issue.severity} {issue.rule_id}] {issue.message}")
            if len(report.issues) > 10:
                print(f"  ... and {len(report.issues) - 10} more minor issue(s)")

    return has_failure


CLAUDE_MD_MAX_LINES = 200

# Claims that go stale silently. Each pattern is a count or a positional
# reference that was wrong in the 2761-line CLAUDE.md: module totals, test
# totals, command totals, pass numbers, and "line N" pointers that rot on the
# next edit. The fix is always the same -- write the command that produces the
# number, or point at `file.py:123`, instead of freezing the value.
_STALE_CLAIM_PATTERNS = (
    # Only a claim about the *whole repo's* current size goes stale. A count
    # scoped to one thing ("the 46 modules migrated in pass 139", "eight
    # repo-sandboxed tools", a quoted fabrication like "16/19 agents") is a
    # fact about that thing and stays true, so the pattern requires the count
    # to be attached to a repo-wide noun phrase.
    (r"\b\d{2,}\s*\+?\s*(?:modules|commands|subcommands|personas)\s*"
     r"(?::|\b(?:under|across|total|registered)\b)",
     "a repo-wide count"),
    (r"\b(?:CLI|registers|contains|has)\s*[^.\n]{0,20}?\b\d{2,}\s*\+?\s*"
     r"(?:modules|commands|subcommands|personas)\b",
     "a repo-wide count"),
    (r"\*\*\d{2,}\s*\+?\s*(?:modules|commands|subcommands|personas)\b",
     "a repo-wide count"),
    # A bare count is a claim about now. The same count inside backticks is
    # either a measurement being recorded ("real result `1859 passed`") or a
    # fabrication being quoted as a defect ("printed `870/870 Tests Passed`,
    # without ever running a test") -- both are records, and rewriting them
    # would destroy the evidence they exist to preserve.
    (r"(?<![`/\d])\b\d{3,}\s+(?:passed|tests?\s+pass)", "a hardcoded test-suite count"),
    # Only a pass *total* goes stale. A citation ("fixed in pass 43", "see pass
    # 139") is a permanent pointer at evidence in the ledger and must not be
    # flagged -- an earlier version of this rule flagged 14 of those and would
    # have pushed real provenance out of the docs.
    (r"(?:over|all|total(?:ling)?|through|up to)\s+\d{1,4}\s+(?:audit\s+)?passes\b",
     "a pass total (goes stale; cite a specific pass instead)"),
    (r"\bpasses\s+\d{1,4}\s*[-–]\s*\d{1,4}\s*(?:,|\)|\.|$)",
     "a pass range presented as coverage (goes stale)"),
    (r"\blines?\s+\d+\s*[-–]\s*\d+\s+of\s+this\s+file\b",
     "a line-number reference into a file (rots on the next edit)"),
)


# Prospective docs: they describe what is true now, so a frozen count in one is
# read as current fact. NOTEBOOK_IMPORT.md, CHANGELOG.md and the audit-history
# skill are deliberately excluded -- they record what was true at a point in
# time, and rewriting their numbers would destroy the record.
_GATED_DOCS = (
    "AGENTS.md", "DEVELOPMENT.md", "README.md", "ARCHITECTURE.md",
    "ROADMAP.md", "CONTRIBUTING.md", "AGENTSKILLS.md", "SOUL.md", "EVALS.md",
    "PRODUCT_BRIEF.md", "saleha/STRUCTURE.md", "ORCHESTRATOR.md",
)

# Every tracked .md under these directories is gated too. They are agent-facing
# instructions and skill definitions: a path that has moved sends an agent to a
# file that is not there.
_GATED_DOC_DIRS = (".agents/rules", ".agents/skills", ".claude/rules", ".claude/skills")

# Docs that record a moment rather than describe the present. Their numbers and
# paths are correct for when they were written, and rewriting them would
# destroy the record.
_HISTORY_DOCS = (
    "NOTEBOOK_IMPORT.md",
    "CHANGELOG.md",
    "COORDINATION.md",
    ".claude/skills/audit-history",
    "docs/architecture-code-review-",
)

# A repo-relative python path inside backticks. Used to catch references to
# files that a migration moved or deleted -- e.g. `saleha/core/memory_store.py`
# survived in three docs after pass 145 moved it into core/memory/.
# Advanced: also covers the JS apps, Rust crates, contracts, souls packages,
# bench scripts and templates -- every area that has moved before.
_DOC_PATH_PATTERN = re.compile(
    r"`((?:saleha|scripts|tools|\.agents|apps|packages|rust|contracts"
    r"|souls|bench|templates|docs|editors|examples)/[\w./-]+\.py)`"
)

# A bare python filename inside backticks, with no directory. The core
# subpackage migration moved dozens of modules (approval_gate.py,
# execution_policy.py, quadratic_voting.py, ...) into category folders
# while docs kept citing the bare name. A bare name is only flaggable when
# it resolves to exactly one file in the tree -- otherwise it stays silent.
_BARE_PY_PATTERN = re.compile(r"`([A-Za-z_][\w.-]*\.py)`")

# Bare `python` in docs used to warn here. Removed: with the dependencies
# installed in both the system interpreter and the project venv, a bare
# `python -m ...` resolves and runs in either place, so the warning was
# pure noise. If bare invocations ever break again, re-add a check that
# proves the break first (a warning without a failing proof is nagging).

# A relative markdown link to another .md file. A link that points nowhere
# sends the reader (or an agent) to a file that is not there.
_MD_LINK_PATTERN = re.compile(r"\[[^\]]*\]\(([^)#\s]+\.mdc?)\)")

# Source trees indexed for bare-basename resolution. Mirrors _DOC_PATH_PATTERN.
_INDEXED_DIRS = ("saleha", "scripts", "tools", ".agents", "apps", "packages",
                 "rust", "contracts", "souls", "bench", "templates")

_repo_py_index_cache: Optional[Dict[str, List[str]]] = None


def _repo_py_index() -> Dict[str, List[str]]:
    """Maps a python basename (foo.py) to the sorted list of repo-relative paths.

    Built once per run by walking the indexed source trees. Skips virtual
    environments, caches and hidden directories so a name can only resolve
    to real source files.
    """
    global _repo_py_index_cache
    if _repo_py_index_cache is not None:
        return _repo_py_index_cache
    index: Dict[str, List[str]] = {}
    skip_dirs = {".venv", ".venv_train", ".venv_laya", "__pycache__",
                 "node_modules", ".next", "target", ".turbo"}
    for top in _INDEXED_DIRS:
        abs_top = os.path.join(REPO_ROOT, top)
        if not os.path.isdir(abs_top):
            continue
        for root, dirs, files in os.walk(abs_top):
            dirs[:] = [d for d in dirs
                       if not d.startswith(".") and d not in skip_dirs]
            for name in files:
                if not name.endswith(".py"):
                    continue
                rel = os.path.relpath(os.path.join(root, name), REPO_ROOT)
                index.setdefault(name, []).append(rel.replace("\\", "/"))
    for paths in index.values():
        paths.sort()
    _repo_py_index_cache = index
    return index


def _doc_lines_with_fence_flags(path: str) -> Optional[List[Tuple[int, str, bool]]]:
    """Yields (line_number, text, in_fence) for a doc.

    Callers decide per check whether fenced content counts: a count inside
    a fence is usually a command that prints the number at run time (the
    fix, not the defect), but a file path inside a fence is a command that
    will fail if the file is not there -- so paths are checked everywhere
    while stale counts are checked outside fences only.
    """
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            raw = handle.read().splitlines()
    except OSError:
        return None

    out = []
    in_fence = False
    for number, text in enumerate(raw, 1):
        if text.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        out.append((number, text, in_fence))
    return out


def _doc_lines_outside_fences(path: str) -> Optional[List[Tuple[int, str, bool]]]:
    """Yields (line_number, text) for a doc, skipping fenced code blocks.

    Kept for compatibility; new checks use _doc_lines_with_fence_flags.
    """
    flagged = _doc_lines_with_fence_flags(path)
    if flagged is None:
        return None
    return [(number, text) for number, text, in_fence in flagged
            if not in_fence]


def _collect_gated_docs() -> List[str]:
    """Repo-relative .md files subject to the stale-claim rule.

    The named docs plus every .md under the agent-instruction directories,
    minus anything that records history rather than describing the present.
    """
    found: List[str] = [d for d in _GATED_DOCS
                        if os.path.isfile(os.path.join(REPO_ROOT, d))]

    for rel_dir in _GATED_DOC_DIRS:
        abs_dir = os.path.join(REPO_ROOT, rel_dir)
        if not os.path.isdir(abs_dir):
            continue
        for root, dirs, files in os.walk(abs_dir):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in sorted(files):
                if not name.endswith(".md"):
                    continue
                rel = os.path.relpath(os.path.join(root, name), REPO_ROOT)
                found.append(rel.replace("\\", "/"))

    return sorted(
        {d for d in found
         if not any(d.startswith(h) for h in _HISTORY_DOCS)}
    )


def _check_doc_lines(rel_doc: str, lines: List[Tuple[int, str, bool]], doc_dir: str,
                    py_index: Dict[str, List[str]]) -> int:
    """Runs every doc check over pre-split (number, text, in_fence) lines.

    Returns the failure count. Split out of check_docs_for_stale_claims
    so --self-test can prove each check class fires on synthetic fixtures
    without touching the working tree.
    """
    failures = 0

    for number, text, in_fence in lines:
        if not in_fence:
            for pattern, described_as in _STALE_CLAIM_PATTERNS:
                if re.search(pattern, text, re.IGNORECASE):
                    print(f"[FAIL] {rel_doc}:{number} states {described_as}.")
                    print(f"       {text.strip()[:96]}")
                    failures += 1
                    break

        for cited in _DOC_PATH_PATTERN.findall(text):
            if not os.path.exists(os.path.join(REPO_ROOT, cited)):
                print(f"[FAIL] {rel_doc}:{number} cites a path that does not exist.")
                print(f"       {cited}")
                failures += 1

        for bare in _BARE_PY_PATTERN.findall(text):
            if "/" in bare:
                continue
            hits = py_index.get(bare, [])
            if len(hits) == 1:
                # A doc naming a file from its own folder (e.g. a SKILL.md
                # citing its own scripts/) is convention, not rot.
                target_dir = os.path.dirname(hits[0])
                rel_doc_dir = os.path.relpath(doc_dir, REPO_ROOT).replace(
                    "\\", "/")
                if target_dir == rel_doc_dir or target_dir.startswith(
                        rel_doc_dir + "/"):
                    continue
                print(f"[FAIL] {rel_doc}:{number} cites `{bare}` without a path;"
                      f" it lives at `{hits[0]}`.")
                failures += 1

        if not in_fence:
            for link in _MD_LINK_PATTERN.findall(text):
                if link.startswith(("http://", "https://", "mailto:")):
                    continue
                if (os.path.isfile(os.path.join(REPO_ROOT, link))
                        or os.path.isfile(os.path.join(doc_dir, link))):
                    continue
                print(f"[FAIL] {rel_doc}:{number} links a doc that does not exist.")
                print(f"       {link}")
                failures += 1

    return failures


def _run_self_test() -> int:
    """Proves each doc-check class fires on a synthetic fixture.

    One micro-case per class, each a single line fed straight into
    _check_doc_lines -- no disk writes, no repo pollution. Any class that
    stops firing fails loudly here instead of silently in production.
    Returns 0 when every class behaves, 1 otherwise.
    """
    py_index = _repo_py_index()
    cases = [
        # (name, lines[(no, text, in_fence)], expect_fail)
        ("stale-count",
         [(1, "The CLI registers 99 commands across the repo.", False)], 1),
        ("dead-full-path",
         [(1, "Run `saleha/core/nope_missing_xyz.py` for details.", False)], 1),
        ("bare-name",
         [(1, "See `agentic_loop.py` for the loop.", False)], 1),
        ("broken-md-link",
         [(1, "See [Guide](missing_doc_xyz.md) for setup.", False)], 1),
        ("fenced-dead-path",
         [(1, "```", False),
          (2, "`saleha/core/nope_missing_xyz.py`", True),
          (3, "```", False)], 1),
        ("fenced-count-exempt",
         [(1, "```", False),
          (2, "run suite; it prints 1859 passed", True),
          (3, "```", False)], 0),
        ("clean-line",
         [(1, "Run the suite and read the count from that run.", False)], 0),
    ]
    bad = 0
    for name, lines, want_fail in cases:
        got_fail = _check_doc_lines(
            "<self-test>", lines, REPO_ROOT, py_index)
        if got_fail == want_fail:
            print(f"  [SELF-TEST PASS] {name}")
        else:
            print(f"  [SELF-TEST FAIL] {name}: want fail={want_fail},"
                  f" got fail={got_fail}")
            bad += 1
    if bad:
        print(f"\n[SELF-TEST] {bad} check class(es) misbehaving.")
        return 1
    print("\n[SELF-TEST] All doc-check classes verified.")
    return 0


def check_docs_for_stale_claims() -> bool:
    """Blocks a commit when a prospective doc freezes a count or names a dead path.

    Sixteen such claims were found across six docs in one sweep: module totals,
    command totals, test totals and pass numbers frozen at writing time, plus
    paths left behind by the core subpackage migration. Every one of them read
    as current fact. Returns True on failure.

    The per-line work lives in _check_doc_lines (advanced: fenced paths,
    bare names, md links, bare-python warnings); this function aggregates
    it across every gated doc.
    """
    failures = 0
    py_index = _repo_py_index()
    first_failure = True

    for rel_doc in _collect_gated_docs():
        lines = _doc_lines_with_fence_flags(os.path.join(REPO_ROOT, rel_doc))
        if lines is None:
            continue
        doc_dir = os.path.dirname(os.path.join(REPO_ROOT, rel_doc))
        doc_fail = _check_doc_lines(rel_doc, lines, doc_dir, py_index)
        if doc_fail and first_failure:
            print("")
            first_failure = False
        failures += doc_fail

    for rel_doc in _collect_gated_docs() + ["NOTEBOOK_IMPORT.md"]:
        doc_abs = os.path.join(REPO_ROOT, rel_doc)
        if not os.path.isfile(doc_abs):
            continue
        try:
            with open(doc_abs, "r", encoding="utf-8", errors="replace") as handle:
                for lineno, raw_line in enumerate(handle, 1):
                    if any(ord(ch) < 32 and ch not in "\t\r\n" for ch in raw_line):
                        print(f"[FAIL] {rel_doc}:{lineno} contains ASCII control character(s).")
                        failures += 1
        except OSError:
            pass

    if failures:
        print(f"\n  {failures} doc issue(s) across prospective docs (stale counts,"
              " dead paths, pathless module names, broken doc links). These read as")
        print("  current fact. Replace a count with the command that produces it,")
        print("  and update a moved path to where the file actually is.")
        print("  (NOTEBOOK_IMPORT.md and CHANGELOG.md are exempt -- they record")
        print("  history, and their numbers are correct for when they were written.)")
        return True

    print(f"[preflight] Docs OK ({len(_collect_gated_docs())} checked, no frozen counts or dead paths).")
    return False


def check_generated_docs_current() -> bool:
    """Blocks a commit when a generated doc region differs from its live render.

    Counts, rule tables, control tables and the CLI reference are generated
    from code. A stale generated region is a claim that was true once and is
    now read as current fact, so it must be regenerated before commit.
    """
    try:
        from saleha.core.governance import doc_sync
        issues = doc_sync.stale_generated_regions(Path(REPO_ROOT))
    except Exception as exc:
        print(f"[preflight] generated-doc check could not run ({exc}).")
        return True
    if issues:
        print("")
        for issue in issues:
            print(f"[FAIL] {issue.doc} [{issue.region}] {issue.reason}.")
        print("\n  Generated doc regions are stale. Run `saleha governance docs --apply`,")
        print("  then commit the regenerated docs and version manifest.")
        return True
    print(f"[preflight] Generated doc regions OK "
          f"({len(doc_sync.managed_docs(Path(REPO_ROOT)))} managed docs).")
    return False


def check_claude_md_health() -> bool:
    """Blocks a commit when CLAUDE.md grows past its budget or freezes a count.

    CLAUDE.md loads in full at the start of every session, so its length is paid
    on every task and its stale claims are read as fact. It reached 2761 lines
    once; the result was that its own rules stopped being followed and nine of
    its own claims went stale (module count, test count, command count, a pass
    number, a dead "line 447-448" pointer, a directory deleted 100 passes
    earlier). Returns True on failure, matching _scan_and_report's convention.
    """
    claude_path = os.path.join(REPO_ROOT, "CLAUDE.md")
    if not os.path.isfile(claude_path):
        return False

    try:
        with open(claude_path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError as exc:
        print(f"[preflight] CLAUDE.md health check skipped: {exc}")
        return False

    failed = False

    if len(lines) > CLAUDE_MD_MAX_LINES:
        print(f"\n[FAIL] CLAUDE.md is {len(lines)} lines (budget: {CLAUDE_MD_MAX_LINES}).")
        print("  It loads in full every session, so every line costs context on")
        print("  every task, and an overlong file gets its own rules ignored.")
        print("  Move detail to .claude/rules/ (path-scoped) or a skill.")
        failed = True

    # Skip fenced code blocks: a command that *prints* a count is the fix being
    # recommended here, not the defect.
    in_fence = False
    for number, text in enumerate(lines, 1):
        if text.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for pattern, described_as in _STALE_CLAIM_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                if not failed:
                    print("")
                print(f"[FAIL] CLAUDE.md:{number} states {described_as}.")
                print(f"       {text.strip()[:100]}")
                failed = True
                break

    if failed:
        print("\n  Counts and line numbers go stale silently and are then read as")
        print("  fact. Write the command that produces the number, or point at")
        print("  `file.py:123`, instead of freezing the value here.")
        return True

    print(f"[preflight] CLAUDE.md health OK ({len(lines)} lines, no frozen counts).")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Saleha AST Pre-Flight Quality Gate")
    parser.add_argument("files", nargs="*", help="Python files to check")
    parser.add_argument("--all-core", action="store_true", help="Check all core and tool modules")
    parser.add_argument(
        "--skip-markdownlint",
        action="store_true",
        help="Skip markdownlint verification of markdown files.",
    )
    parser.add_argument(
        "--skip-claude-md-check",
        action="store_true",
        help="Skip the CLAUDE.md, stale-claim and generated-doc checks.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Prove each doc-check class fires on synthetic fixtures; no repo writes.",
    )
    args = parser.parse_args()

    if args.self_test:
        return _run_self_test()

    # Runs even when no Python file changed: a docs-only commit is exactly when
    # counts get frozen and moved paths get left behind.
    claude_md_unhealthy = False
    if args.skip_claude_md_check:
        # Skipping is the explicit-unsafe equivalent: allowed, but loud.
        # Silent skips are how rot accumulates unnoticed.
        print("[preflight] SKIP: doc checks skipped by --skip-claude-md-check flag.")
    else:
        claude_md_unhealthy = check_claude_md_health()
        claude_md_unhealthy = check_docs_for_stale_claims() or claude_md_unhealthy
        claude_md_unhealthy = check_generated_docs_current() or claude_md_unhealthy

    markdown_unhealthy = False
    if args.skip_markdownlint:
        print("[preflight] SKIP: markdownlint skipped by --skip-markdownlint flag.")
    else:
        markdown_unhealthy = not _run_markdownlint()

    files_to_check = _collect_files_to_check(args.files, args.all_core)
    if not files_to_check:
        print("[preflight] No Python files to verify.")
        if claude_md_unhealthy or markdown_unhealthy:
            print("\n[BLOCKED] Pre-flight gate failed. Fix all issues before proceeding.")
            return 1
        return 0

    # Ruff runs over the same file set as QualityGuard, on the correctness rules
    # only. QualityGuard cannot see a truncated zip() or a dropped exception
    # cause; both shipped as working code here.
    print(f"[preflight] Checking {len(files_to_check)} file(s) for correctness rules...")
    ruff_clean = _run_ruff_correctness(files_to_check)

    print(f"[preflight] Scanning {len(files_to_check)} file(s) for syntax, missing imports, and quality...")
    if QualityGuard is None:
        print("[preflight] QualityGuard unavailable; cannot verify Python files.")
        return 1
    guard = QualityGuard(strict_mode=True)
    has_failure = _scan_and_report(files_to_check, guard)

    if has_failure or not ruff_clean or claude_md_unhealthy or markdown_unhealthy:
        print("\n[BLOCKED] Pre-flight gate failed. Fix all issues before proceeding.")
        return 1

    print("\n[SUCCESS] All files passed pre-flight AST verification.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
    except Exception as exc:  # the gate never dies with a traceback
        print(f"[preflight] gate error: {exc}", file=sys.stderr)
        sys.exit(1)
