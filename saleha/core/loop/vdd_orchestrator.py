"""
Saleha Core: Verification-Driven Development (VDD) Orchestrator.

Enforces the rigorous Red -> Green -> Zero-Regression -> Atomic Commit lifecycle:
1. Phase RED: Synthesize & physically execute reproducer on unmodified code.
   - Invariant: MUST fail (exit code != 0) before any edits to prevent vacuous passes.
2. Phase SEARCH: Deploy Test-Time Compute (MCTS search + Pearl causal feedback)
   - Discovers surgical AST patches that resolve the root cause.
3. Phase GREEN: Physically execute reproducer on candidate patch.
   - Invariant: MUST pass (exit code 0).
4. Phase BLAST RADIUS: Cross-file invariant check via BlastRadiusGuard.
   - Invariant: Zero downstream importers broken by interface/signature changes.
5. Phase COMMIT: Cryptographic audit log entry + atomic conventional commit.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from saleha.core.editing.diff_engine import DiffEngine, DiffResult
from saleha.core.harness.code_executor import CodeExecutor
from saleha.core.loop.mcts_search_engine import MCTSExecutionResult, MCTSSearchEngine
from saleha.core.telemetry.audit_log import AuditLog
from saleha.core.verification.blast_radius_guard import BlastRadiusGuard, BlastRadiusReport
from saleha.core.verification.reproducer_synthesizer import ReproducerResult, ReproducerSynthesizer


@dataclass
class VDDResult:
    """Outcome of Verification-Driven Development orchestration."""

    success: bool
    phase_reached: str
    goal: str
    target_file: str = ""
    reproducer_script: str = ""
    red_verified: bool = False
    red_exit_code: int = -1
    red_error: str = ""
    green_verified: bool = False
    green_exit_code: int = -1
    blast_radius_safe: bool = False
    importers_checked: List[str] = field(default_factory=list)
    diff_result: Optional[DiffResult] = None
    audit_hash: str = ""
    commit_hash: str = ""
    summary: str = ""
    error: str = ""


class VDDOrchestrator:
    """
    Coordinates end-to-end Verification-Driven Development.
    Guarantees that no code changes are accepted without verified pre-fix failure,
    post-fix success, and zero downstream blast-radius regressions.
    """

    def __init__(
        self,
        root_dir: str = ".",
        executor: Optional[CodeExecutor] = None,
        mcts_engine: Optional[MCTSSearchEngine] = None,
        synthesizer: Optional[ReproducerSynthesizer] = None,
        blast_guard: Optional[BlastRadiusGuard] = None,
        audit_log: Optional[AuditLog] = None,
    ) -> None:
        self.root = Path(os.path.realpath(root_dir))
        self.executor = executor or CodeExecutor(timeout=30)
        self.mcts = mcts_engine or MCTSSearchEngine()
        self.synthesizer = synthesizer or ReproducerSynthesizer(root_dir=str(self.root), executor=self.executor)
        self.blast_guard = blast_guard or BlastRadiusGuard(root_dir=str(self.root))
        self.audit_log = audit_log or AuditLog()
        self.diff_engine = DiffEngine()

    def _emit_event(
        self,
        callback: Optional[Callable[[Dict[str, Any]], None]],
        phase: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> None:
        if callback:
            payload = {"phase": phase, "message": message}
            if data:
                payload.update(data)
            try:
                callback(payload)
            except Exception:
                pass

    def locate_target_file(self, goal: str, target_file: Optional[str] = None) -> Optional[str]:
        """Locates the target source file from arguments or extracts from goal text."""
        if target_file:
            cand = self.root / target_file
            if cand.is_file():
                return str(cand.relative_to(self.root)).replace("\\", "/")
            if os.path.isabs(target_file) and os.path.isfile(target_file):
                return target_file

        # Pattern match for python files in goal
        matches = re.findall(r"([a-zA-Z0-9_\-\./\\]+\.py)\b", goal)
        for m in matches:
            cand = self.root / m
            if cand.is_file():
                return str(cand.relative_to(self.root)).replace("\\", "/")

        return None

    def execute_test_command(
        self,
        test_command: Sequence[str],
        timeout: int = 120,
    ) -> Tuple[bool, int, str]:
        """Executes external test command and captures physical returncode and output."""
        try:
            proc = subprocess.run(
                list(test_command),
                cwd=str(self.root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            passed = (proc.returncode == 0)
            output = ((proc.stdout or "") + (proc.stderr or "")).strip()
            return passed, proc.returncode, output or f"exit {proc.returncode}"
        except FileNotFoundError:
            return False, 127, f"Command not found: {test_command[0]}"
        except subprocess.TimeoutExpired:
            return False, 124, f"Test timed out after {timeout}s"
        except (OSError, subprocess.SubprocessError) as exc:
            return False, 1, f"Execution failed: {exc}"

    def run(
        self,
        goal: str,
        target_file: Optional[str] = None,
        reproducer_code: Optional[str] = None,
        test_command: Optional[Sequence[str]] = None,
        auto_commit: bool = False,
        max_mcts_simulations: int = 15,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> VDDResult:
        """
        Executes full Verification-Driven Development (VDD) loop.
        """
        # 0. Setup and Target Resolution
        resolved_target = self.locate_target_file(goal, target_file)
        if not resolved_target:
            msg = "Could not locate a target source file for the specified goal."
            self._emit_event(on_event, "INIT", msg)
            return VDDResult(
                success=False,
                phase_reached="INIT",
                goal=goal,
                error=msg,
                summary="Failed at INIT: Target file not found.",
            )

        abs_target = self.root / resolved_target
        try:
            original_code = abs_target.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            msg = f"Failed to read target file '{resolved_target}': {exc}"
            return VDDResult(
                success=False,
                phase_reached="INIT",
                goal=goal,
                target_file=resolved_target,
                error=msg,
                summary="Failed at INIT: Target file unreadable.",
            )

        original_symbols = self.blast_guard.extract_exported_symbols(abs_target)

        self._emit_event(
            on_event,
            "INIT",
            f"Target file resolved: {resolved_target}",
            {"target_file": resolved_target},
        )

        # -------------------------------------------------------------
        # Phase 1: RED (Physical Ground-Truth Failure Verification)
        # -------------------------------------------------------------
        self._emit_event(on_event, "RED", "Executing RED verification (asserting defect exists)...")
        active_reproducer = (reproducer_code or "").strip()
        red_exit = -1
        red_err = ""

        if test_command:
            cmd_passed, cmd_exit, cmd_out = self.execute_test_command(test_command)
            if cmd_passed:
                # Test command already passes on unmodified code -> Vacuous
                msg = f"Vacuous test: command {' '.join(test_command)} already passes (exit code 0) on unmodified code."
                self._emit_event(on_event, "RED", msg)
                return VDDResult(
                    success=False,
                    phase_reached="RED",
                    goal=goal,
                    target_file=resolved_target,
                    red_verified=False,
                    red_exit_code=cmd_exit,
                    red_error=cmd_out,
                    error=msg,
                    summary="Rejected in RED phase: Test command already passes without fixes (vacuous).",
                )
            red_exit = cmd_exit
            red_err = cmd_out
            if not active_reproducer:
                # Check if test_command cites an existing test script
                for part in test_command:
                    cand_test = self.root / part
                    if cand_test.is_file() and part.endswith(".py"):
                        try:
                            active_reproducer = cand_test.read_text(encoding="utf-8")
                            break
                        except OSError:
                            pass
                if not active_reproducer:
                    active_reproducer = self.synthesizer.generate_template_reproducer(
                        goal=goal,
                        target_file=resolved_target,
                    )

        if not test_command:
            if not active_reproducer:
                active_reproducer = self.synthesizer.generate_template_reproducer(
                    goal=goal,
                    target_file=resolved_target,
                )
            rep_res: ReproducerResult = self.synthesizer.evaluate_reproducer(
                active_reproducer,
                goal=goal,
                target_module=resolved_target,
            )
            if not rep_res.is_valid_reproducer:
                msg = f"Reproducer script failed RED check: {rep_res.summary}"
                self._emit_event(on_event, "RED", msg)
                return VDDResult(
                    success=False,
                    phase_reached="RED",
                    goal=goal,
                    target_file=resolved_target,
                    reproducer_script=active_reproducer,
                    red_verified=False,
                    red_exit_code=rep_res.pre_fix_exit_code,
                    red_error=rep_res.pre_fix_error,
                    error=msg,
                    summary="Rejected in RED phase: Reproducer does not fail on unmodified code.",
                )
            red_exit = rep_res.pre_fix_exit_code
            red_err = rep_res.pre_fix_error

        self._emit_event(
            on_event,
            "RED",
            f"RED phase verified: defect confirmed with non-zero exit ({red_exit}).",
            {"exit_code": red_exit, "error": red_err[:200]},
        )

        # -------------------------------------------------------------
        # Phase 2: SEARCH (Test-Time Compute Search via MCTS Engine)
        # -------------------------------------------------------------
        self._emit_event(
            on_event,
            "SEARCH",
            f"Deploying MCTS test-time search (budget: {max_mcts_simulations} sims)...",
        )

        search_prompt = (
            f"Fix bug in {resolved_target} for goal: {goal}\n"
            f"Failing error:\n{red_err}"
        )
        mcts_res: MCTSExecutionResult = self.mcts.search(
            task_prompt=search_prompt,
            test_suite=active_reproducer,
            num_branches=max_mcts_simulations,
            seed_code=original_code,
        )

        has_winner = bool(
            getattr(mcts_res, "verified_clean", False)
            or getattr(mcts_res, "success", False)
            or (getattr(mcts_res, "passed_branches_count", 0) > 0)
        )
        winner_code = getattr(mcts_res, "winner_code", "") or getattr(mcts_res, "best_code", "")
        branches_explored = getattr(mcts_res, "total_branches_explored", 0) or getattr(mcts_res, "simulations_run", 0)

        if not has_winner or not winner_code:
            msg = f"MCTS search exhausted without finding a passing candidate ({branches_explored} branches explored)."
            self._emit_event(on_event, "SEARCH", msg)
            return VDDResult(
                success=False,
                phase_reached="SEARCH",
                goal=goal,
                target_file=resolved_target,
                reproducer_script=active_reproducer,
                red_verified=True,
                red_exit_code=red_exit,
                red_error=red_err,
                error=msg,
                summary="Failed in SEARCH phase: No passing patch discovered.",
            )

        patched_code = winner_code
        diff_res = self.diff_engine.compute_diff(resolved_target, original_code, patched_code)
        self._emit_event(
            on_event,
            "SEARCH",
            f"Patch candidate discovered across {branches_explored} branches.",
            {"diff": diff_res.unified_diff[:300]},
        )

        # -------------------------------------------------------------
        # Phase 3: GREEN (Post-Fix Physical Verification)
        # -------------------------------------------------------------
        self._emit_event(on_event, "GREEN", "Applying candidate patch & executing GREEN verification...")
        backup_path = abs_target.with_suffix(abs_target.suffix + ".saleha.bak")
        try:
            backup_path.write_text(original_code, encoding="utf-8")
            abs_target.write_text(patched_code, encoding="utf-8")
        except OSError as exc:
            msg = f"Failed to write candidate patch to '{resolved_target}': {exc}"
            return VDDResult(
                success=False,
                phase_reached="GREEN",
                goal=goal,
                target_file=resolved_target,
                reproducer_script=active_reproducer,
                red_verified=True,
                error=msg,
                summary="Failed in GREEN phase: Unable to write patched file.",
            )

        green_passed = False
        green_exit = -1
        green_err = ""

        try:
            if test_command:
                t_passed, t_exit, t_out = self.execute_test_command(test_command)
                green_passed = t_passed
                green_exit = t_exit
                green_err = t_out
            else:
                p_passed, p_exit, p_out = self.synthesizer.verify_post_fix(active_reproducer)
                green_passed = p_passed
                green_exit = p_exit
                green_err = p_out

            if not green_passed:
                # Revert immediately
                abs_target.write_text(original_code, encoding="utf-8")
                msg = f"GREEN verification failed: reproducer exited with code {green_exit}: {green_err}"
                self._emit_event(on_event, "GREEN", msg)
                return VDDResult(
                    success=False,
                    phase_reached="GREEN",
                    goal=goal,
                    target_file=resolved_target,
                    reproducer_script=active_reproducer,
                    red_verified=True,
                    green_verified=False,
                    green_exit_code=green_exit,
                    error=msg,
                    summary="Failed in GREEN phase: Reproducer failed on patched code.",
                )

            self._emit_event(
                on_event,
                "GREEN",
                f"GREEN phase verified clean: physical exit code {green_exit}.",
            )

            # -------------------------------------------------------------
            # Phase 4: BLAST RADIUS (Zero-Regression & Downstream Guards)
            # -------------------------------------------------------------
            self._emit_event(on_event, "BLAST_RADIUS", "Evaluating downstream dependants and blast radius...")
            blast_rep: BlastRadiusReport = self.blast_guard.verify_blast_radius(
                resolved_target,
                original_symbols=original_symbols,
            )

            if not blast_rep.safe:
                # Revert patch due to broken dependants
                abs_target.write_text(original_code, encoding="utf-8")
                broken_summary = "; ".join(f"{f} ({err})" for f, err in blast_rep.broken_importers)
                msg = f"Blast radius violation detected ({blast_rep.broken_dependants_count} broken dependants): {broken_summary}"
                self._emit_event(on_event, "BLAST_RADIUS", msg)
                return VDDResult(
                    success=False,
                    phase_reached="BLAST_RADIUS",
                    goal=goal,
                    target_file=resolved_target,
                    reproducer_script=active_reproducer,
                    red_verified=True,
                    green_verified=True,
                    blast_radius_safe=False,
                    importers_checked=blast_rep.importers,
                    error=msg,
                    summary="Failed in BLAST_RADIUS phase: Downstream dependants broken by patch.",
                )

            self._emit_event(
                on_event,
                "BLAST_RADIUS",
                f"Blast radius verified clean: {blast_rep.total_dependants} dependants intact.",
            )

        finally:
            if backup_path.is_file():
                try:
                    backup_path.unlink()
                except OSError:
                    pass

        # -------------------------------------------------------------
        # Phase 5: AUDIT & ATOMIC COMMIT
        # -------------------------------------------------------------
        hasher = hashlib.sha256()
        hasher.update(original_code.encode("utf-8"))
        hasher.update(patched_code.encode("utf-8"))
        hasher.update(active_reproducer.encode("utf-8"))
        audit_digest = hasher.hexdigest()[:16]

        self.audit_log.record(
            code=patched_code,
            allowed=True,
            reason=f"VDD verified: RED(code {red_exit}) -> GREEN(code {green_exit}) -> BLAST_RADIUS(clean)",
            executed=True,
            success=True,
            exit_code=green_exit,
        )

        commit_hash = ""
        if auto_commit:
            self._emit_event(on_event, "COMMIT", "Creating atomic git commit for verified patch...")
            add_proc = subprocess.run(
                ["git", "add", resolved_target],
                cwd=str(self.root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
            if add_proc.returncode != 0:
                self._emit_event(
                    on_event,
                    "COMMIT_SKIPPED",
                    f"git add failed (exit {add_proc.returncode}): {(add_proc.stderr or add_proc.stdout).strip()[:200]}",
                )
            else:
                clean_title = re.sub(r"[^a-zA-Z0-9_\- ]+", "", goal).strip()[:50]
                commit_msg = f"fix(vdd): {clean_title}\n\nVerified by Saleha VDD: RED exit {red_exit} -> GREEN exit {green_exit}\nAudit hash: {audit_digest}"
                commit_proc = subprocess.run(
                    ["git", "commit", "-m", commit_msg],
                    cwd=str(self.root),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=60,
                )
                if commit_proc.returncode == 0:
                    rev_proc = subprocess.run(
                        ["git", "rev-parse", "--short", "HEAD"],
                        cwd=str(self.root),
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        timeout=15,
                    )
                    commit_hash = rev_proc.stdout.strip() if rev_proc.returncode == 0 else "committed"
                else:
                    self._emit_event(
                        on_event,
                        "COMMIT_SKIPPED",
                        f"git commit failed (exit {commit_proc.returncode}): {(commit_proc.stderr or commit_proc.stdout).strip()[:200]}",
                    )

        summary = (
            f"VDD resolution verified: Red (code {red_exit}) -> Green (code {green_exit}) -> "
            f"Blast Radius safe ({blast_rep.total_dependants} checked) -> Audit: {audit_digest}"
        )
        self._emit_event(on_event, "COMPLETE", summary)

        return VDDResult(
            success=True,
            phase_reached="COMMITTED" if commit_hash else "VERIFIED",
            goal=goal,
            target_file=resolved_target,
            reproducer_script=active_reproducer,
            red_verified=True,
            red_exit_code=red_exit,
            red_error=red_err,
            green_verified=True,
            green_exit_code=green_exit,
            blast_radius_safe=True,
            importers_checked=blast_rep.importers,
            diff_result=diff_res,
            audit_hash=audit_digest,
            commit_hash=commit_hash,
            summary=summary,
        )
