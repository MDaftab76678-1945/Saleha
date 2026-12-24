"""Saleha Core: Subagent Runtime (Agent Runtime v2).

Runs bounded child agents in parallel, each with its own step budget, tool
allowlist and timeout, and returns structured outcomes to the parent agent.
This is the coordination primitive for the "octopus" architecture: one
parent agent delegates independent investigations to isolated children.

Honesty rules:
- a child crash is recorded in its outcome and logged, never reported as a
  success;
- outcomes keep the input order of the requested tasks;
- persistence failures are logged, never silently swallowed.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

DEFAULT_MAX_WORKERS = 4
DEFAULT_MAX_SUBAGENTS = 8
DEFAULT_MAX_STEPS = 8
DEFAULT_TIMEOUT_SEC = 120.0

# Tools a read-only child may use. Deliberately excludes run_code (it can
# write files through executed Python) and every mutating tool.
READ_ONLY_TOOLS: Tuple[str, ...] = (
    "list_dir",
    "read_file",
    "get_file_outline",
    "find_symbols",
    "find_callees",
    "goto_definition",
    "find_references",
    "inspect_symbol",
    "get_document_symbols",
    "search_repo",
    "scout_symbols",
)

# Tools added to a child's allowlist when it is explicitly allowed to write.
WRITE_TOOLS: Tuple[str, ...] = (
    "patch_file",
    "write_file",
    "run_code",
    "run_tests",
)

# Never available to a child: recursion, self-modifying the tool registry, and
# rolling the parent's workspace back.
BLOCKED_CHILD_TOOLS = frozenset({
    "spawn_subagents",
    "spawn_background",
    "check_task",
    "cancel_task",
    "list_tasks",
    "forge_tool",
    "rollback_to_checkpoint",
})

_SAFE_TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_GRACE_SEC = 5.0


def _positive_int(value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _sanitize_task_id(raw: str) -> str:
    """Turn a model-supplied id into a safe filename stem, or generate one."""
    candidate = (raw or "").strip()
    if _SAFE_TASK_ID_RE.match(candidate):
        return candidate
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", candidate).strip(".-")
    if cleaned and _SAFE_TASK_ID_RE.match(cleaned):
        return cleaned
    return f"task-{uuid.uuid4().hex[:8]}"


@dataclass
class SubagentSpec:
    """One bounded child-agent task."""

    goal: str
    task_id: str = ""
    root_dir: str = ""
    allowed_tools: Optional[List[str]] = None
    allow_write: bool = False
    max_steps: int = DEFAULT_MAX_STEPS
    timeout_sec: float = DEFAULT_TIMEOUT_SEC
    # Set by the background task manager; never serialized. The child loop
    # checks it between steps so cancellation actually stops the work.
    cancel_event: Optional[Any] = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.task_id = _sanitize_task_id(self.task_id)
        if self.allowed_tools is not None:
            self.allowed_tools = [
                t.strip() for t in self.allowed_tools
                if isinstance(t, str) and t.strip()
            ]


@dataclass
class SubagentOutcome:
    """What actually happened when a child agent ran."""

    task_id: str
    goal: str
    success: bool = False
    summary: str = ""
    error: str = ""
    steps: int = 0
    tool_counts: Dict[str, int] = field(default_factory=dict)
    duration_sec: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_specs(
    raw_tasks: Any,
    *,
    root_dir: str,
    parent_allow_write: bool = False,
    parent_allowed_tools: Optional[Sequence[str]] = None,
    default_max_steps: int = DEFAULT_MAX_STEPS,
    default_timeout_sec: float = DEFAULT_TIMEOUT_SEC,
) -> Tuple[List[Tuple[int, SubagentSpec]], List[Tuple[int, str]]]:
    """Validate the model's ``tasks`` argument into child specs.

    Returns ``(indexed_specs, errors)`` where ``indexed_specs`` pairs each
    valid spec with its original position in ``raw_tasks`` and ``errors``
    lists ``(index, message)`` for rejected entries. Invalid entries never
    block valid ones.
    """
    if not isinstance(raw_tasks, list):
        return [], [(0, "tasks must be a JSON list of objects")]

    indexed_specs: List[Tuple[int, SubagentSpec]] = []
    errors: List[Tuple[int, str]] = []
    seen_ids: set = set()
    parent_tools = set(parent_allowed_tools) if parent_allowed_tools else None

    for index, raw in enumerate(raw_tasks):
        if not isinstance(raw, dict):
            errors.append((index, "task must be a JSON object"))
            continue
        goal_raw = raw.get("goal")
        if not isinstance(goal_raw, str) or not goal_raw.strip():
            errors.append((index, "task is missing a non-empty string 'goal'"))
            continue

        requested_write = raw.get("allow_write", False)
        if not isinstance(requested_write, bool):
            errors.append((index, "'allow_write' must be true or false"))
            continue
        if requested_write and not parent_allow_write:
            errors.append(
                (index, "task requested allow_write but the parent agent is read-only"))
            continue
        child_allow_write = bool(requested_write)

        permitted: List[str] = list(READ_ONLY_TOOLS)
        if child_allow_write:
            permitted.extend(WRITE_TOOLS)
        permitted = [t for t in permitted if t not in BLOCKED_CHILD_TOOLS]
        if parent_tools:
            narrowed = [t for t in permitted if t in parent_tools]
            if narrowed:
                permitted = narrowed

        raw_tools = raw.get("allowed_tools")
        if raw_tools is not None:
            if (not isinstance(raw_tools, list) or not raw_tools
                    or not all(isinstance(t, str) and t.strip() for t in raw_tools)):
                errors.append(
                    (index, "'allowed_tools' must be a non-empty list of tool names"))
                continue
            requested = [t.strip() for t in raw_tools]
            denied = sorted({t for t in requested if t not in permitted})
            if denied:
                errors.append(
                    (index, "tools not permitted for this subagent: "
                     + ", ".join(denied)))
                continue
            effective_tools = list(dict.fromkeys(requested))
        else:
            effective_tools = list(permitted)

        task_id_raw = raw.get("task_id", "")
        if not isinstance(task_id_raw, str):
            task_id_raw = ""

        max_steps = default_max_steps
        max_steps_raw = raw.get("max_steps")
        if max_steps_raw is not None:
            if isinstance(max_steps_raw, bool):
                errors.append((index, "'max_steps' must be a positive integer"))
                continue
            try:
                max_steps = max(1, min(int(max_steps_raw), default_max_steps))
            except (TypeError, ValueError):
                errors.append((index, "'max_steps' must be a positive integer"))
                continue

        timeout_sec = default_timeout_sec
        timeout_raw = raw.get("timeout_sec")
        if timeout_raw is not None:
            if isinstance(timeout_raw, bool):
                errors.append((index, "'timeout_sec' must be a positive number"))
                continue
            try:
                timeout_sec = max(1.0, min(float(timeout_raw), default_timeout_sec))
            except (TypeError, ValueError):
                errors.append((index, "'timeout_sec' must be a positive number"))
                continue

        spec = SubagentSpec(
            goal=goal_raw.strip(),
            task_id=task_id_raw.strip(),
            root_dir=root_dir,
            allowed_tools=effective_tools,
            allow_write=child_allow_write,
            max_steps=max_steps,
            timeout_sec=timeout_sec,
        )
        if spec.task_id in seen_ids:
            errors.append((index, f"duplicate task_id '{spec.task_id}'"))
            continue
        seen_ids.add(spec.task_id)
        indexed_specs.append((index, spec))

    return indexed_specs, errors


class SubagentRuntime:
    """Runs bounded child-agent tasks, optionally in parallel."""

    def __init__(
        self,
        loop_factory: Callable[[SubagentSpec], Any],
        *,
        max_workers: int = DEFAULT_MAX_WORKERS,
        max_subagents: int = DEFAULT_MAX_SUBAGENTS,
        persistence_dir: Optional[Path | str] = None,
    ) -> None:
        if not callable(loop_factory):
            raise TypeError("loop_factory must be callable")
        self.loop_factory = loop_factory
        self.max_workers = _positive_int(max_workers, DEFAULT_MAX_WORKERS)
        self.max_subagents = _positive_int(max_subagents, DEFAULT_MAX_SUBAGENTS)
        self.persistence_dir = Path(persistence_dir) if persistence_dir else None
        self._persist_lock = threading.Lock()

    def _persist(self, outcome: SubagentOutcome) -> None:
        if self.persistence_dir is None:
            return
        target = self.persistence_dir / f"{outcome.task_id}.json"
        tmp_path = self.persistence_dir / f".{outcome.task_id}.{uuid.uuid4().hex[:8]}.tmp"
        try:
            with self._persist_lock:
                self.persistence_dir.mkdir(parents=True, exist_ok=True)
                with open(tmp_path, "w", encoding="utf-8") as fh:
                    json.dump(outcome.to_dict(), fh, indent=2, ensure_ascii=False)
                os.replace(tmp_path, target)
        except OSError:
            logger.warning(
                "could not persist subagent outcome for %s", outcome.task_id,
                exc_info=True)
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                logger.warning("could not remove temp subagent file %s", tmp_path,
                               exc_info=True)

    def run_one(self, spec: SubagentSpec) -> SubagentOutcome:
        """Run one child task; a child exception becomes a failed outcome."""
        start = time.monotonic()
        try:
            runner = self.loop_factory(spec)
            result = runner.run(spec.goal)
        except Exception as exc:
            logger.exception("subagent '%s' failed with %s",
                             spec.task_id, type(exc).__name__)
            outcome = SubagentOutcome(
                task_id=spec.task_id,
                goal=spec.goal,
                success=False,
                error=f"{type(exc).__name__}: {exc}",
                duration_sec=time.monotonic() - start,
            )
            self._persist(outcome)
            return outcome

        steps_obj = getattr(result, "steps", None)
        try:
            step_count = len(steps_obj) if steps_obj is not None else 0
        except TypeError:
            step_count = 0
        counts = getattr(result, "tool_counts", None)
        tool_counts = dict(counts) if isinstance(counts, dict) else {}
        success = bool(getattr(result, "success", False))
        summary = str(getattr(result, "final_message", "") or "")
        error = str(getattr(result, "error", "") or "")
        if not success and not error:
            error = "subagent loop returned without success and without an error message"
        outcome = SubagentOutcome(
            task_id=spec.task_id,
            goal=spec.goal,
            success=success,
            summary=summary,
            error="" if success else error,
            steps=step_count,
            tool_counts=tool_counts,
            duration_sec=time.monotonic() - start,
        )
        self._persist(outcome)
        return outcome

    def run_parallel(self, specs: Sequence[SubagentSpec]) -> List[SubagentOutcome]:
        """Run up to ``max_subagents`` tasks concurrently; order matches input."""
        spec_list = list(specs)
        if not spec_list:
            return []

        outcomes: List[Optional[SubagentOutcome]] = [None] * len(spec_list)
        seen_ids: set = set()
        runnable: List[Tuple[int, SubagentSpec]] = []

        for index, spec in enumerate(spec_list):
            if index >= self.max_subagents:
                outcomes[index] = SubagentOutcome(
                    task_id=spec.task_id,
                    goal=spec.goal,
                    success=False,
                    error=(f"subagent limit exceeded ({self.max_subagents} per call); "
                           f"task was not started"),
                )
                continue
            if spec.task_id in seen_ids:
                outcomes[index] = SubagentOutcome(
                    task_id=spec.task_id,
                    goal=spec.goal,
                    success=False,
                    error=f"duplicate task_id '{spec.task_id}'; task was not started",
                )
                continue
            seen_ids.add(spec.task_id)
            runnable.append((index, spec))

        if runnable:
            started = time.monotonic()
            executor = ThreadPoolExecutor(
                max_workers=min(self.max_workers, len(runnable)),
                thread_name_prefix="saleha-subagent",
            )
            futures: Dict[int, Tuple[SubagentSpec, Any, float]] = {}
            for index, spec in runnable:
                deadline = started + spec.timeout_sec + _GRACE_SEC
                futures[index] = (spec, executor.submit(self.run_one, spec), deadline)
            try:
                for index in sorted(futures):
                    spec, future, deadline = futures[index]
                    remaining = max(0.0, deadline - time.monotonic())
                    try:
                        outcomes[index] = future.result(timeout=remaining)
                    except FutureTimeoutError:
                        future.cancel()
                        logger.error(
                            "subagent '%s' exceeded its %.1fs timeout (plus %.0fs grace)",
                            spec.task_id, spec.timeout_sec, _GRACE_SEC)
                        outcome = SubagentOutcome(
                            task_id=spec.task_id,
                            goal=spec.goal,
                            success=False,
                            error=(f"subagent timed out after {spec.timeout_sec:.1f}s "
                                   f"(child loop did not honour its timeout)"),
                            duration_sec=time.monotonic() - started,
                        )
                        outcomes[index] = outcome
                        self._persist(outcome)
                    except Exception as exc:
                        # run_one turns child failures into outcomes; reaching
                        # here is a runtime-level fault and must be reported.
                        logger.exception("subagent '%s' runtime failure", spec.task_id)
                        outcomes[index] = SubagentOutcome(
                            task_id=spec.task_id,
                            goal=spec.goal,
                            success=False,
                            error=f"{type(exc).__name__}: {exc}",
                            duration_sec=time.monotonic() - started,
                        )
            finally:
                executor.shutdown(wait=False, cancel_futures=True)

        result: List[SubagentOutcome] = []
        for index, outcome in enumerate(outcomes):
            if outcome is None:
                outcome = SubagentOutcome(
                    task_id=spec_list[index].task_id,
                    goal=spec_list[index].goal,
                    success=False,
                    error="internal error: outcome was not recorded",
                )
            result.append(outcome)
        return result


def format_outcomes(
    outcomes: Sequence[SubagentOutcome],
    max_chars: int = 2500,
) -> str:
    """Render outcomes as a compact observation for the parent model."""
    if not outcomes:
        return "no subagent outcomes"
    lines: List[str] = []
    for outcome in outcomes:
        status = "OK" if outcome.success else "FAILED"
        head = (f"[{outcome.task_id}] {status} "
                f"({outcome.steps} step(s), {outcome.duration_sec:.1f}s)")
        detail = outcome.summary if outcome.success else (outcome.error or outcome.summary)
        detail = " ".join(str(detail or "no details").split())
        if len(detail) > 600:
            detail = detail[:597] + "..."
        lines.append(f"{head}: {detail}")
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[:max(0, max_chars - 20)].rstrip() + "\n... (truncated)"
    return text
