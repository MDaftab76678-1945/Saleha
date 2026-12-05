"""Saleha Core: Digital Twin -- an isolated replica of a workspace under a DNA.

The twin answers one measured question: does a candidate genome keep a green
check green? It copies the workspace into a temp sandbox, writes the candidate
DNA there, runs the caller's check under a bounded timeout, and compares the
exit code with the baseline DNA's run.

Honesty rules:
- No command means no run; that is a refusal, never a pass.
- A timeout is `did_run=True, exit_code=None, passed=False`.
- The original workspace is only read; the twin executes in a deleted copy.
- Cloud credential environment variables are removed and `SALEHA_LOCAL_ONLY=1`
  is set by default, so a twin run cannot silently spend a cloud key.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

from saleha.core.identity.digital_dna import DigitalDNA, DNAError
from saleha.core.sandbox.bounded_run import run_bounded

DEFAULT_IGNORE = (
    ".git",
    "node_modules",
    ".venv",
    ".venv_train",
    ".venv_laya",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".turbo",
    "dist",
    "build",
    "target",
)
_SECRET_ENV_MARKERS = ("API_KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIALS")
_MAX_TAIL = 4000


def _tail(value: Any, limit: int = _MAX_TAIL) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        text = value.decode("utf-8", errors="replace")
    else:
        text = str(value)
    return text[-limit:]


@dataclass(frozen=True)
class TwinCheck:
    """One real command to run in the twin. `command` is an argv list."""

    workspace: Path
    command: Tuple[str, ...]
    timeout_s: float = 120.0
    env: Mapping[str, str] = field(default_factory=dict)
    local_only: bool = True
    keep_sandbox: bool = False
    ignore: Tuple[str, ...] = DEFAULT_IGNORE

    def __post_init__(self) -> None:
        object.__setattr__(self, "workspace", Path(self.workspace))
        object.__setattr__(self, "command", tuple(self.command))
        object.__setattr__(self, "ignore", tuple(self.ignore))

    def validate(self) -> str:
        """Return a refusal reason, or an empty string when the check is runnable."""
        if not self.command:
            return "no command supplied; the twin refuses to invent a check"
        if any(not isinstance(part, str) or not part for part in self.command):
            return "command contains an empty or non-string argument"
        if isinstance(self.timeout_s, bool) or self.timeout_s <= 0:
            return "timeout_s must be greater than zero"
        if not self.workspace.is_dir():
            return f"workspace is not a directory: {self.workspace}"
        executable = self.command[0]
        if os.path.sep in executable or (os.path.altsep and os.path.altsep in executable):
            if not Path(executable).is_file():
                return f"executable does not exist: {executable}"
        elif shutil.which(executable) is None:
            return f"executable is not on PATH: {executable}"
        return ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "workspace": str(self.workspace),
            "command": list(self.command),
            "timeout_s": self.timeout_s,
            "local_only": self.local_only,
            "keep_sandbox": self.keep_sandbox,
        }


@dataclass(frozen=True)
class TwinObservation:
    dna_id: str
    did_run: bool
    passed: bool
    exit_code: Optional[int]
    timed_out: bool
    duration_s: float
    stdout_tail: str
    stderr_tail: str
    sandbox_path: str
    refusal_reason: str

    def as_dict(self) -> Dict[str, Any]:
        return {
            "dna_id": self.dna_id,
            "did_run": self.did_run,
            "passed": self.passed,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "duration_s": self.duration_s,
            "stdout_tail": self.stdout_tail,
            "stderr_tail": self.stderr_tail,
            "sandbox_path": self.sandbox_path,
            "refusal_reason": self.refusal_reason,
        }


@dataclass(frozen=True)
class TwinComparison:
    did_run: bool
    promoted: bool
    regression: bool
    reason: str
    baseline_dna_id: str
    candidate_dna_id: str
    baseline: Optional[TwinObservation]
    candidate: Optional[TwinObservation]

    def as_dict(self) -> Dict[str, Any]:
        return {
            "did_run": self.did_run,
            "promoted": self.promoted,
            "regression": self.regression,
            "reason": self.reason,
            "baseline_dna_id": self.baseline_dna_id,
            "candidate_dna_id": self.candidate_dna_id,
            "baseline": self.baseline.as_dict() if self.baseline else None,
            "candidate": self.candidate.as_dict() if self.candidate else None,
        }


class DigitalTwinRunner:
    """Run one check under a DNA in a disposable workspace copy."""

    def run(self, dna: DigitalDNA, check: TwinCheck) -> TwinObservation:
        try:
            dna.validate()
        except DNAError as exc:
            return self._refused(dna.genome_id, f"invalid DNA: {exc}")

        refusal = check.validate()
        if refusal:
            return self._refused(dna.genome_id, refusal)

        sandbox_root = Path(tempfile.mkdtemp(prefix="saleha-twin-"))
        sandbox = sandbox_root / "workspace"
        keep = check.keep_sandbox
        started = time.time()
        try:
            try:
                shutil.copytree(
                    check.workspace,
                    sandbox,
                    ignore=shutil.ignore_patterns(*check.ignore),
                )
            except OSError as exc:
                return self._refused(dna.genome_id, f"workspace copy failed: {exc}")

            dna_dir = sandbox / ".saleha"
            dna_dir.mkdir(parents=True, exist_ok=True)
            dna_path = dna_dir / "dna.json"
            dna_path.write_text(
                json.dumps(dna.to_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            env = self._build_env(check, dna, dna_path)

            try:
                completed = run_bounded(
                    list(check.command),
                    cwd=str(sandbox),
                    timeout=check.timeout_s,
                    env=env,
                )
            except subprocess.TimeoutExpired as exc:
                return TwinObservation(
                    dna_id=dna.genome_id,
                    did_run=True,
                    passed=False,
                    exit_code=None,
                    timed_out=True,
                    duration_s=round(time.time() - started, 3),
                    stdout_tail=_tail(exc.output),
                    stderr_tail=_tail(exc.stderr),
                    sandbox_path=str(sandbox) if keep else "",
                    refusal_reason=f"timed out after {check.timeout_s}s",
                )
            except OSError as exc:
                return self._refused(dna.genome_id, f"command could not start: {exc}")

            exit_code = completed.returncode
            return TwinObservation(
                dna_id=dna.genome_id,
                did_run=True,
                passed=exit_code == 0,
                exit_code=exit_code,
                timed_out=False,
                duration_s=round(time.time() - started, 3),
                stdout_tail=_tail(completed.stdout),
                stderr_tail=_tail(completed.stderr),
                sandbox_path=str(sandbox) if keep else "",
                refusal_reason="",
            )
        finally:
            if not keep:
                shutil.rmtree(sandbox_root, ignore_errors=True)

    def compare(
        self,
        baseline_dna: DigitalDNA,
        candidate_dna: DigitalDNA,
        check: TwinCheck,
    ) -> TwinComparison:
        if baseline_dna.genome_id == candidate_dna.genome_id:
            return TwinComparison(
                did_run=False,
                promoted=False,
                regression=False,
                reason="candidate is identical to the baseline; no new behavior was exercised",
                baseline_dna_id=baseline_dna.genome_id,
                candidate_dna_id=candidate_dna.genome_id,
                baseline=None,
                candidate=None,
            )

        baseline = self.run(baseline_dna, check)
        candidate = self.run(candidate_dna, check)
        regression = baseline.passed and not candidate.passed
        promoted = (
            baseline.did_run
            and candidate.did_run
            and baseline.passed
            and candidate.passed
            and not regression
        )

        if not baseline.did_run:
            reason = f"baseline did not run: {baseline.refusal_reason}"
        elif not candidate.did_run:
            reason = f"candidate did not run: {candidate.refusal_reason}"
        elif not baseline.passed:
            if baseline.timed_out:
                reason = "baseline timed out; there is no green baseline to compare against"
            else:
                reason = (
                    "baseline check exited with code "
                    f"{baseline.exit_code}; there is no green baseline to compare against"
                )
        elif not candidate.passed:
            detail = "timed out" if candidate.timed_out else f"exit code {candidate.exit_code}"
            reason = f"candidate regressed: the check passed for the baseline but {detail} for the candidate"
        else:
            reason = "candidate kept the check green; no regression measured"

        return TwinComparison(
            did_run=baseline.did_run and candidate.did_run,
            promoted=promoted,
            regression=regression,
            reason=reason,
            baseline_dna_id=baseline_dna.genome_id,
            candidate_dna_id=candidate_dna.genome_id,
            baseline=baseline,
            candidate=candidate,
        )

    @staticmethod
    def _build_env(
        check: TwinCheck,
        dna: DigitalDNA,
        dna_path: Path,
    ) -> Dict[str, str]:
        env = {
            key: value
            for key, value in os.environ.items()
            if not (
                check.local_only
                and any(marker in key.upper() for marker in _SECRET_ENV_MARKERS)
            )
        }
        env.update({str(key): str(value) for key, value in check.env.items()})
        if check.local_only:
            env["SALEHA_LOCAL_ONLY"] = "1"
        env["SALEHA_TWIN"] = "1"
        env["SALEHA_DNA_ID"] = dna.genome_id
        env["SALEHA_DNA_PATH"] = str(dna_path)
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    @staticmethod
    def _refused(dna_id: str, reason: str) -> TwinObservation:
        return TwinObservation(
            dna_id=dna_id,
            did_run=False,
            passed=False,
            exit_code=None,
            timed_out=False,
            duration_s=0.0,
            stdout_tail="",
            stderr_tail="",
            sandbox_path="",
            refusal_reason=reason,
        )


def compare_dna(
    baseline_dna: DigitalDNA,
    candidate_dna: DigitalDNA,
    check: TwinCheck,
) -> TwinComparison:
    return DigitalTwinRunner().compare(baseline_dna, candidate_dna, check)
