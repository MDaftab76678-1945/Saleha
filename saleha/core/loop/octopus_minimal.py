"""Parallel Octopus runner over MinimalCodingLoop with verified DPO harvesting.

Implements the three core pillars without scaffolding bloat:
1. Octopus: multiple diverse coding arms (different model, temperature, or
   strategy hint) run concurrently, each in its own isolated workspace copy.
2. Small beating large: strict real verification (exit code 0) selects the
   winning arm; ties favor the smallest real diff and fewest steps.
3. Self-building fuel: passing runs and (chosen, rejected) DPO pairs are
   written to deduplicated JSONL files keyed by SHA-256 of (goal, diff), so
   fake counter-cloned datasets cannot accumulate.

Nothing is written to ``root_dir`` unless an arm genuinely passes verification.
"""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from saleha.core.loop.minimal_coding_loop import (
    LoopModel,
    MinimalCodingLoop,
    MinimalLoopResult,
    _drop_pyc,
)
from saleha.core.sandbox.command_runner import CommandPolicy

_IGNORE_NAMES = frozenset({
    ".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".venv", ".venv_train", ".venv_laya", "venv", "node_modules",
    "target", "build", "dist", ".turbo", ".next",
})

_FILE_LOCK = threading.Lock()


@dataclass
class ArmSpec:
    """One independent Octopus worker arm."""

    name: str
    agent_factory: Callable[[], LoopModel]
    temperature: Optional[float] = None
    strategy_hint: str = ""
    max_steps: int = 16


@dataclass
class ArmOutcome:
    """Isolated execution outcome of one arm."""

    name: str
    loop_result: MinimalLoopResult
    diff_lines: int = 0
    unified_diff: str = ""
    changed_contents: Dict[str, str] = field(default_factory=dict)
    error: str = ""


@dataclass
class OctopusMinimalResult:
    """Combined result across all Octopus arms."""

    solved: bool = False
    winner_name: str = ""
    winner_diff: str = ""
    winner_diff_lines: int = 0
    arms: List[ArmOutcome] = field(default_factory=list)
    applied_files: List[str] = field(default_factory=list)
    trajectory_written: bool = False
    dpo_pair_written: bool = False
    seconds: float = 0.0


def _copy_workspace(src: Path, dst: Path) -> None:
    def _ignore(_dir: str, names: List[str]) -> Set[str]:
        return {n for n in names if n in _IGNORE_NAMES}

    shutil.copytree(src, dst, ignore=_ignore, dirs_exist_ok=True)


def _compute_diff(
    origin_root: Path,
    arm_root: Path,
    changed_files: Sequence[str],
) -> Tuple[str, int, Dict[str, str]]:
    """Build real unified diff, changed line count, and new file contents."""
    chunks: List[str] = []
    changed_contents: Dict[str, str] = {}
    diff_lines = 0

    for rel in sorted(set(changed_files)):
        arm_file = arm_root / rel
        if not arm_file.is_file():
            continue
        new_text = arm_file.read_text(encoding="utf-8", errors="replace")
        changed_contents[rel] = new_text

        orig_file = origin_root / rel
        old_lines = (
            orig_file.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            if orig_file.is_file()
            else []
        )
        new_lines = new_text.splitlines(keepends=True)
        diff = list(
            difflib.unified_diff(old_lines, new_lines, fromfile=f"a/{rel}", tofile=f"b/{rel}")
        )
        if diff:
            chunks.append("".join(diff))
            diff_lines += sum(
                1 for ln in diff if (ln.startswith("+") or ln.startswith("-"))
                and not ln.startswith("+++") and not ln.startswith("---")
            )

    return "\n".join(chunks), diff_lines, changed_contents


def _sha256_short(*parts: str) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8", errors="replace"))
        h.update(b"\x00")
    return h.hexdigest()[:24]


def _append_dedup_jsonl(path: Path, dedup_key: str, record: Dict[str, Any]) -> bool:
    """Append JSONL record iff dedup_key is not already present in path."""
    with _FILE_LOCK:
        existing_keys: Set[str] = set()
        if path.is_file():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                with contextlib.suppress(json.JSONDecodeError):
                    obj = json.loads(line)
                    key = obj.get("dedup_key")
                    if isinstance(key, str):
                        existing_keys.add(key)
        if dedup_key in existing_keys:
            return False

        payload = dict(record)
        payload["dedup_key"] = dedup_key
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, ensure_ascii=True) + "\n")
        return True


def default_diverse_arms(
    agent_factory: Callable[[], LoopModel],
    max_steps: int = 16,
) -> List[ArmSpec]:
    """Three diverse local-first arms sharing one model factory."""
    return [
        ArmSpec(
            name="surgical_greedy",
            agent_factory=agent_factory,
            temperature=0.0,
            strategy_hint="Read the exact failing code and apply the smallest possible fix.",
            max_steps=max_steps,
        ),
        ArmSpec(
            name="reproduce_first",
            agent_factory=agent_factory,
            temperature=0.2,
            strategy_hint="First run the test command to inspect the traceback, then patch the root cause.",
            max_steps=max_steps,
        ),
        ArmSpec(
            name="alternative_explore",
            agent_factory=agent_factory,
            temperature=0.5,
            strategy_hint="Check edge cases and callers before editing; prefer clean explicit logic.",
            max_steps=max_steps,
        ),
    ]


class OctopusMinimalRunner:
    """Coordinates parallel isolated MinimalCodingLoop arms with real test judging."""

    def __init__(
        self,
        root_dir: str | Path,
        *,
        max_workers: Optional[int] = None,
        command_policy: Optional[CommandPolicy] = None,
        timeout_sec: float = 300.0,
        verify_timeout_sec: float = 120.0,
    ) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.max_workers = max_workers
        self.command_policy = command_policy
        self.timeout_sec = timeout_sec
        self.verify_timeout_sec = verify_timeout_sec

    def _run_arm(
        self,
        spec: ArmSpec,
        goal: str,
        verify_command: str,
        arm_dir: Path,
    ) -> ArmOutcome:
        try:
            _copy_workspace(self.root_dir, arm_dir)
            agent = spec.agent_factory()
            loop = MinimalCodingLoop(
                agent,
                arm_dir,
                max_steps=spec.max_steps,
                verify_command=verify_command,
                allow_write=True,
                allow_shell=True,
                command_policy=self.command_policy,
                timeout_sec=self.timeout_sec,
                verify_timeout_sec=self.verify_timeout_sec,
                temperature=spec.temperature,
                strategy_hint=spec.strategy_hint,
            )
            res = loop.run(goal)
            unified_diff, diff_lines, changed_contents = _compute_diff(
                self.root_dir, arm_dir, res.files_changed
            )
            return ArmOutcome(
                name=spec.name,
                loop_result=res,
                diff_lines=diff_lines,
                unified_diff=unified_diff,
                changed_contents=changed_contents,
            )
        except Exception as exc:
            return ArmOutcome(
                name=spec.name,
                loop_result=MinimalLoopResult(stop_reason="arm_error"),
                error=f"{type(exc).__name__}: {exc}",
            )

    def _apply_winner(self, outcome: ArmOutcome) -> List[str]:
        applied: List[str] = []
        for rel, content in sorted(outcome.changed_contents.items()):
            target = (self.root_dir / rel).resolve()
            try:
                target.relative_to(self.root_dir)
            except ValueError:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            _drop_pyc(target)
            applied.append(rel)
        return applied

    def run(
        self,
        goal: str,
        verify_command: str,
        arms: Sequence[ArmSpec],
        *,
        apply_winner: bool = True,
        trajectory_path: Optional[str | Path] = None,
        dpo_path: Optional[str | Path] = None,
    ) -> OctopusMinimalResult:
        if not verify_command or not verify_command.strip():
            raise ValueError("verify_command is required for grounded Octopus judging")
        if not arms:
            raise ValueError("at least one ArmSpec is required")

        started = time.monotonic()
        result = OctopusMinimalResult()
        workers = min(len(arms), self.max_workers or len(arms))

        with tempfile.TemporaryDirectory(prefix="saleha_octopus_") as tmp_base:
            base = Path(tmp_base)
            outcomes_by_idx: Dict[int, ArmOutcome] = {}
            with ThreadPoolExecutor(max_workers=workers) as pool:
                future_map = {
                    pool.submit(
                        self._run_arm,
                        spec,
                        goal,
                        verify_command,
                        base / f"arm_{idx}_{spec.name}",
                    ): idx
                    for idx, spec in enumerate(arms)
                }
                for fut in as_completed(future_map):
                    idx = future_map[fut]
                    outcomes_by_idx[idx] = fut.result()

            result.arms = [outcomes_by_idx[i] for i in range(len(arms))]

            passing = [
                a for a in result.arms
                if a.loop_result.verified and a.loop_result.verify_exit_code == 0
            ]
            if passing:
                winner = min(
                    passing,
                    key=lambda a: (
                        a.diff_lines,
                        len(a.loop_result.steps),
                        a.loop_result.seconds,
                    ),
                )
                result.solved = True
                result.winner_name = winner.name
                result.winner_diff = winner.unified_diff
                result.winner_diff_lines = winner.diff_lines
                if apply_winner:
                    result.applied_files = self._apply_winner(winner)

                if trajectory_path is not None:
                    key = _sha256_short(goal.strip(), winner.unified_diff)
                    result.trajectory_written = _append_dedup_jsonl(
                        Path(trajectory_path),
                        key,
                        {
                            "goal": goal,
                            "verify_command": verify_command,
                            "winner_arm": winner.name,
                            "diff": winner.unified_diff,
                            "diff_lines": winner.diff_lines,
                            "steps": len(winner.loop_result.steps),
                            "verify_exit_code": winner.loop_result.verify_exit_code,
                        },
                    )

                failing = [
                    a for a in result.arms
                    if not a.loop_result.verified
                    and (a.unified_diff or a.loop_result.verify_output)
                    and (a.unified_diff or a.loop_result.verify_output).strip()
                    != winner.unified_diff.strip()
                ]
                if dpo_path is not None and failing:
                    loser = failing[0]
                    rejected_payload = loser.unified_diff or loser.loop_result.verify_output
                    dpo_key = _sha256_short(goal.strip(), winner.unified_diff, rejected_payload)
                    result.dpo_pair_written = _append_dedup_jsonl(
                        Path(dpo_path),
                        dpo_key,
                        {
                            "prompt": goal,
                            "chosen": winner.unified_diff,
                            "rejected": rejected_payload,
                            "chosen_arm": winner.name,
                            "rejected_arm": loser.name,
                            "verify_command": verify_command,
                            "chosen_exit_code": winner.loop_result.verify_exit_code,
                            "rejected_exit_code": loser.loop_result.verify_exit_code,
                        },
                    )

        result.seconds = round(time.monotonic() - started, 3)
        return result
