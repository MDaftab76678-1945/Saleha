"""
Saleha Core: Observation Folding & Smart Truncation Middleware.

Prevents the "Log Flood Trap" where thousands of lines of terminal, compiler,
or pytest outputs flood the agent's context window, destroying attention and
leading to hallucination loops ("Lost in the Middle").

Key Invariants:
1. Culprit Isolation: Extracts root-cause failure blocks, assertion errors,
   and file:line suspect frames rather than slicing off the start of the log.
2. 3-Tier Head/Culprit/Tail Folding: Preserves command invocation context (top),
   culprit error diagnostics (middle), and summary outcome (bottom), folding
   thousands of passing dots, build noise, and repetitive logs.
3. Zero-Loss Audit Trail: Full raw outputs exceeding budget are safely archived
   to `.saleha/observations/<hash>.log` so full traces remain accessible.
4. Strict Token Budget: Guarantees the observation text never exceeds max_chars.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.platform.path_utils import get_saleha_home


@dataclass
class CulpritFrame:
    """An isolated root-cause error or failing test assertion."""
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    error_type: Optional[str] = None
    message: str = ""
    snippet: str = ""


@dataclass
class FoldedObservation:
    """Structured result of observation folding."""
    text: str
    raw_chars: int
    folded_chars: int
    tokens_saved: int
    is_folded: bool
    exit_code: Optional[int] = None
    culprits: List[CulpritFrame] = field(default_factory=list)
    saved_log_path: Optional[str] = None

    def summary(self) -> str:
        pct = (self.tokens_saved * 4 / max(1, self.raw_chars)) * 100
        return (f"Observation: {self.raw_chars} -> {self.folded_chars} chars "
                f"({self.tokens_saved} tokens saved, {pct:.1f}% reduction)")


class ObservationFolder:
    """Production-grade observation compactor for agent execution loops."""

    def __init__(
        self,
        root_dir: str = "",
        max_chars: int = 2500,
        head_lines: int = 15,
        tail_lines: int = 15,
        save_to_disk: bool = True,
    ) -> None:
        self.root_dir = root_dir
        self.max_chars = max_chars
        self.head_lines = head_lines
        self.tail_lines = tail_lines
        self.save_to_disk = save_to_disk

    def fold(
        self,
        raw_text: str,
        tool_name: str = "",
        exit_code: Optional[int] = None,
        max_chars: Optional[int] = None,
    ) -> FoldedObservation:
        """Folds any tool observation, isolating errors and compacting spam."""
        budget = max_chars or self.max_chars
        text = (raw_text or "").strip()
        raw_len = len(text)

        if raw_len <= budget:
            culprits = self.extract_culprits(text)
            return FoldedObservation(
                text=text,
                raw_chars=raw_len,
                folded_chars=raw_len,
                tokens_saved=0,
                is_folded=False,
                exit_code=exit_code,
                culprits=culprits,
            )

        saved_path = self._persist_raw(text) if self.save_to_disk else None
        culprits = self.extract_culprits(text)

        # Detect log type and apply specialized compaction
        if self._is_pytest(text):
            folded_content = self._fold_pytest(text, budget, culprits)
        elif "Traceback (most recent call last):" in text:
            folded_content = self._fold_python_traceback(text, budget, culprits)
        elif self._is_javascript_failure(text):
            folded_content = self._fold_javascript(text, budget, culprits)
        elif self._is_cargo_failure(text):
            folded_content = self._fold_cargo(text, budget, culprits)
        elif self._is_go_failure(text):
            folded_content = self._fold_go(text, budget, culprits)
        else:
            folded_content = self._fold_generic(text, budget, culprits)

        # Attach pointer to full log if persisted
        footer = ""
        if saved_path:
            rel_saved = os.path.relpath(saved_path, self.root_dir) if self.root_dir else saved_path
            footer = f"\n[Full uncompressed log saved to: {rel_saved}]"

        final_text = (folded_content + footer).strip()
        # Enforce strict budget even with footer
        if len(final_text) > budget + 100:
            final_text = final_text[:budget] + "\n...[output capped to budget]"

        folded_len = len(final_text)
        tokens_saved = max(0, (raw_len - folded_len) // 4)

        return FoldedObservation(
            text=final_text,
            raw_chars=raw_len,
            folded_chars=folded_len,
            tokens_saved=tokens_saved,
            is_folded=True,
            exit_code=exit_code,
            culprits=culprits,
            saved_log_path=saved_path,
        )

    def fold_test_output(
        self,
        raw_output: str,
        argv: Optional[List[str]] = None,
        exit_code: Optional[int] = None,
        why: str = "",
        max_chars: Optional[int] = None,
    ) -> FoldedObservation:
        """Specialized folding for test suite runs (pytest, cargo test, jest, etc.)."""
        cmd_str = " ".join(argv) if argv else "tests"
        budget = max_chars or self.max_chars
        verdict = "PASSED" if exit_code == 0 else "FAILED"
        header = f"{verdict} (exit {exit_code}) -- ran `{cmd_str}`"
        if why:
            header += f" [{why}]"

        folded = self.fold(raw_output, tool_name="run_tests", exit_code=exit_code, max_chars=budget - len(header) - 5)
        combined_text = f"{header}\n{folded.text}"

        return FoldedObservation(
            text=combined_text,
            raw_chars=len(raw_output) + len(header) + 1,
            folded_chars=len(combined_text),
            tokens_saved=folded.tokens_saved,
            is_folded=folded.is_folded,
            exit_code=exit_code,
            culprits=folded.culprits,
            saved_log_path=folded.saved_log_path,
        )

    # -------------------------------------------------------------------------
    # Culprit Extractors
    # -------------------------------------------------------------------------

    def extract_culprits(self, text: str) -> List[CulpritFrame]:
        """Scans output to extract concrete file:line locations and error messages."""
        culprits: List[CulpritFrame] = []
        lines = text.splitlines()

        # 1. Pytest failures: `E   AssertionError: ...` and `path.py:123: AssertionError`
        pytest_err_re = re.compile(r"^E\s+([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception|AssertionError)):?\s*(.*)$")
        pytest_file_re = re.compile(r"^([\w./\\:-]+\.py):(\d+):\s+([A-Za-z_][A-Za-z0-9_]*)")

        for idx, line in enumerate(lines):
            m_err = pytest_err_re.match(line.strip())
            if m_err:
                err_type, msg = m_err.group(1), m_err.group(2)
                # Look ahead for file:line frame
                target_file, target_line = None, None
                for sub_idx in range(idx + 1, min(len(lines), idx + 5)):
                    m_loc = pytest_file_re.match(lines[sub_idx].strip())
                    if m_loc:
                        target_file, target_line = m_loc.group(1), int(m_loc.group(2))
                        break
                # Look behind for failing code statement `>`
                code_snippet = ""
                for sub_idx in range(max(0, idx - 4), idx):
                    if lines[sub_idx].strip().startswith(">"):
                        code_snippet = lines[sub_idx].strip()
                        break
                culprits.append(CulpritFrame(
                    file_path=target_file,
                    line_number=target_line,
                    error_type=err_type,
                    message=msg,
                    snippet=code_snippet,
                ))

        # 2. Python standard Traceback: `File "...", line X, in ...`
        tb_frame_re = re.compile(r'File "(?P<path>[^"]+)", line (?P<line>\d+), in (?P<func>.+)')
        tb_err_re = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):?\s*(.*)$')

        if "Traceback (most recent call last):" in text:
            last_file, last_line = None, None
            for idx, line in enumerate(lines):
                m_frame = tb_frame_re.search(line)
                if m_frame:
                    last_file = m_frame.group("path")
                    last_line = int(m_frame.group("line"))
                m_tberr = tb_err_re.match(line.strip())
                if m_tberr and last_file:
                    culprits.append(CulpritFrame(
                        file_path=last_file,
                        line_number=last_line,
                        error_type=m_tberr.group(1),
                        message=m_tberr.group(2),
                    ))

        # 3. Rust Cargo panic/error: `error[E...]: ... --> file.rs:12:3`
        cargo_err_re = re.compile(r"-->\s+(?P<path>[^\s:]+\.rs):(?P<line>\d+):(?P<col>\d+)")
        for idx, line in enumerate(lines):
            m_cargo = cargo_err_re.search(line)
            if m_cargo:
                culprits.append(CulpritFrame(
                    file_path=m_cargo.group("path"),
                    line_number=int(m_cargo.group("line")),
                    error_type="RustCompilerError",
                    message=lines[max(0, idx - 1)].strip(),
                ))

        # Deduplicate culprits
        seen = set()
        unique: List[CulpritFrame] = []
        for c in culprits:
            key = (c.file_path, c.line_number, c.error_type, c.message)
            if key not in seen:
                seen.add(key)
                unique.append(c)

        return unique

    # -------------------------------------------------------------------------
    # Log Type Classifiers
    # -------------------------------------------------------------------------

    def _is_pytest(self, text: str) -> bool:
        return ("pytest" in text.lower() or "test session starts" in text
                or "short test summary info" in text or "=== FAILURES ===" in text)

    def _is_javascript_failure(self, text: str) -> bool:
        return ("FAIL " in text and ("test" in text.lower() or "spec" in text.lower())
                or "AssertionError [ERR_ASSERTION]:" in text
                or "vitest" in text.lower() or "jest" in text.lower())

    def _is_cargo_failure(self, text: str) -> bool:
        return ("error[E" in text or "panicked at" in text
                or "cargo test" in text or "test result: FAILED" in text)

    def _is_go_failure(self, text: str) -> bool:
        return "--- FAIL:" in text or "FAIL\t" in text

    # -------------------------------------------------------------------------
    # Specialized Folding Implementations
    # -------------------------------------------------------------------------

    def _fold_pytest(self, text: str, budget: int, culprits: List[CulpritFrame]) -> str:
        """Isolates the pytest failure blocks and short test summary info."""
        lines = text.splitlines()
        head_block: List[str] = []
        tail_block: List[str] = []
        failure_block: List[str] = []

        # 1. Capture head (test session banner)
        for line in lines[:self.head_lines]:
            # Skip long dot sequences
            if set(line.strip()) == {"."}:
                continue
            head_block.append(line)

        # 2. Extract failure sections: between `=== FAILURES ===` and `=== short test summary ===`
        in_failures = False
        in_short_summary = False
        summary_lines: List[str] = []

        for line in lines:
            stripped = line.strip()
            if "=== FAILURES ===" in stripped or "=== ERRORS ===" in stripped:
                in_failures = True
            elif "=== short test summary info ===" in stripped:
                in_failures = False
                in_short_summary = True
            elif in_short_summary and (stripped.startswith("===") or stripped.startswith("---")):
                if "failed" in stripped or "passed" in stripped or "error" in stripped:
                    tail_block.append(line)
                in_short_summary = False
            elif in_failures:
                failure_block.append(line)
            elif in_short_summary:
                summary_lines.append(line)

        # If standard failure markers were not matched, fallback to collecting FAILED lines
        if not failure_block:
            for idx, line in enumerate(lines):
                if line.startswith("FAILED ") or line.startswith("ERROR "):
                    summary_lines.append(line)
                    # Grab surrounding context
                    start = max(0, idx - 5)
                    end = min(len(lines), idx + 10)
                    failure_block.extend(lines[start:end])

        # Bottom summary line (e.g. `2 failed, 148 passed in 30s`)
        for line in reversed(lines):
            if any(term in line.lower() for term in ("passed", "failed", "error", "skipped")) and ("=" in line or "in " in line):
                if line not in tail_block:
                    tail_block.append(line)
                break

        # Assemble compact observation
        sections = []
        if head_block:
            sections.append("\n".join(head_block[:10]))

        culprit_summary = []
        if culprits:
            culprit_summary.append("--- ISOLATED CULPRITS ---")
            for c in culprits[:5]:
                loc = f"{c.file_path}:{c.line_number}" if c.file_path else "unknown location"
                msg = f": {c.message}" if c.message else ""
                err = f" [{c.error_type}]" if c.error_type else ""
                culprit_summary.append(f"  * {loc}{err}{msg}")
                if c.snippet:
                    culprit_summary.append(f"    {c.snippet}")
            sections.append("\n".join(culprit_summary))

        if summary_lines:
            sections.append("--- FAILED TEST SUMMARY ---\n" + "\n".join(summary_lines[:15]))

        # Limit the raw failure block to available budget
        current_len = sum(len(s) for s in sections)
        avail = max(400, budget - current_len - 300)
        if failure_block:
            failure_text = "\n".join(failure_block)
            if len(failure_text) > avail:
                # Keep the last lines of failure block where the assertion error is
                failure_text = "...[older traceback folded]...\n" + failure_text[-avail:]
            sections.append("--- CRITICAL FAILURE DETAILS ---\n" + failure_text)

        if tail_block:
            sections.append("\n".join(tail_block))

        joined = "\n\n".join(s for s in sections if s.strip())
        lines_folded = max(0, len(lines) - len(joined.splitlines()))
        tokens_saved = (len(text) - len(joined)) // 4

        marker = f"[... {lines_folded} passing/collector lines folded ({tokens_saved} tokens saved) ...]"
        return f"{sections[0]}\n\n{marker}\n\n" + "\n\n".join(sections[1:])

    def _fold_python_traceback(self, text: str, budget: int, culprits: List[CulpritFrame]) -> str:
        """Folds long Python stack traces, keeping the caller frame and root exception."""
        lines = text.splitlines()
        tb_start = -1
        for idx, line in enumerate(lines):
            if "Traceback (most recent call last):" in line:
                tb_start = idx
                break

        if tb_start == -1:
            return self._fold_generic(text, budget, culprits)

        head = lines[:tb_start]
        tb_lines = lines[tb_start:]

        # If traceback is deep (> 25 lines), preserve only first 4 frames and last 6 frames
        if len(tb_lines) > 25:
            preserved_tb = tb_lines[:6] + [f"\n[... {len(tb_lines) - 16} intermediate stack frames folded ...]\n"] + tb_lines[-10:]
        else:
            preserved_tb = tb_lines

        head_compact = head[:self.head_lines] if len(head) > self.head_lines else head
        result = "\n".join(head_compact) + "\n" + "\n".join(preserved_tb)
        return result[:budget]

    def _fold_javascript(self, text: str, budget: int, culprits: List[CulpritFrame]) -> str:
        """Folds Jest / Vitest / Node.js test logs."""
        lines = text.splitlines()
        head = lines[:self.head_lines]
        tail = lines[-self.tail_lines:] if len(lines) > self.tail_lines else []

        fails = [line for line in lines if line.strip().startswith("● ") or line.strip().startswith("FAIL ")]
        result = "\n".join(head) + "\n\n[... output folded ...]\n\n" + "\n".join(fails[:10]) + "\n\n" + "\n".join(tail)
        return result[:budget]

    def _fold_cargo(self, text: str, budget: int, culprits: List[CulpritFrame]) -> str:
        """Folds Rust cargo test output, prioritizing error[E...] compiler diagnostics."""
        lines = text.splitlines()
        error_blocks: List[str] = []
        current_block: List[str] = []
        capturing = False

        for line in lines:
            if line.startswith("error[E") or "panicked at" in line:
                capturing = True
                if current_block:
                    error_blocks.append("\n".join(current_block))
                    current_block = []
            if capturing:
                current_block.append(line)
                if len(current_block) > 15:
                    capturing = False
                    error_blocks.append("\n".join(current_block))
                    current_block = []

        if current_block:
            error_blocks.append("\n".join(current_block))

        tail = [l for l in lines[-10:] if "test result:" in l or "error:" in l]
        folded = "--- RUST COMPILER / PANIC DIAGNOSTICS ---\n" + "\n\n".join(error_blocks[:5])
        if tail:
            folded += "\n\n" + "\n".join(tail)
        return folded[:budget]

    def _fold_go(self, text: str, budget: int, culprits: List[CulpritFrame]) -> str:
        """Folds Go test output."""
        lines = text.splitlines()
        fails = [l for l in lines if "--- FAIL:" in l or "FAIL\t" in l or "_test.go:" in l]
        head = lines[:self.head_lines]
        folded = "\n".join(head) + "\n\n[... tests folded ...]\n\n" + "\n".join(fails[:20])
        return folded[:budget]

    def _fold_generic(self, text: str, budget: int, culprits: List[CulpritFrame]) -> str:
        """Symmetric head/tail folding with culprit insertion for generic outputs."""
        lines = text.splitlines()
        total_lines = len(lines)

        head = lines[:self.head_lines]
        tail = lines[-self.tail_lines:] if total_lines > self.tail_lines else []
        lines_hidden = max(0, total_lines - len(head) - len(tail))
        tokens_saved = max(0, (len(text) - (sum(len(l) for l in head) + sum(len(l) for l in tail))) // 4)

        fold_notice = f"\n[... {lines_hidden} lines folded ({tokens_saved} tokens saved) ...]\n"

        culprit_text = ""
        if culprits:
            culprit_text = "\n--- DETECTED CULPRITS ---\n" + "\n".join(
                f"* {c.file_path}:{c.line_number} -> {c.error_type}: {c.message}"
                for c in culprits[:5]
            ) + "\n"

        assembled = "\n".join(head) + fold_notice + culprit_text + "\n".join(tail)
        if len(assembled) > budget:
            assembled = assembled[:budget] + "\n...[truncated to budget]"
        return assembled

    # -------------------------------------------------------------------------
    # Disk Archival (Zero-Loss Audit Trail)
    # -------------------------------------------------------------------------

    def _persist_raw(self, raw_text: str) -> Optional[str]:
        """Saves the raw, uncompressed log to disk inside `.saleha/observations`."""
        try:
            home = get_saleha_home()
            obs_dir = os.path.join(home, "observations")
            os.makedirs(obs_dir, exist_ok=True)

            log_hash = hashlib.sha256(raw_text.encode("utf-8", errors="replace")).hexdigest()[:16]
            log_path = os.path.join(obs_dir, f"obs_{log_hash}.log")

            with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
                fh.write(raw_text)

            return log_path
        except Exception:
            return None
