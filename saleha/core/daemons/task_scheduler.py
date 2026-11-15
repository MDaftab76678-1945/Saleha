"""TaskSchedulerEngine: JSON-persisted 5-field cron task registry.

Previously this claimed "WAL-Persisted" in its own docstring but was a plain
in-memory dict (lost on restart), never parsed the cron_expression it stored,
and trigger_task_now() faked success with a hardcoded duration_ms=16.4
without running anything. Now: tasks persist to disk, next_run is computed
from a real 5-field cron parser, and trigger_task_now() actually executes the
goal via TeamOrchestrator and records a real TaskHistory entry.

There is still no autonomous background loop firing tasks on their own --
that needs a long-lived process. run_due_tasks() executes whatever is
currently due; call it periodically (e.g. from a cron job or `saleha
scheduler run-due`) rather than expecting tasks to fire themselves.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from saleha.core.platform.path_utils import get_saleha_home

DEFAULT_SCHEDULE_PATH = str(get_saleha_home() / "scheduled_tasks.json")


@dataclass
class ScheduledTask:
    task_id: str
    cron_expression: str
    goal: str
    agent_target: str = "Swarm"
    enabled: bool = True
    created_at: float = field(default_factory=time.time)
    last_run_timestamp: Optional[float] = None
    next_run_timestamp: Optional[float] = None
    total_executions: int = 0
    last_status: str = "PENDING"
    # Why the last run failed, in plain words. Empty means the last run
    # worked (or nothing ran yet). A FAILED with an empty reason is a lie
    # by omission -- that is exactly what hid these failures before.
    last_error: str = ""


def _field_matches(value: int, field_expr: str, max_value: int) -> bool:
    if field_expr == "*":
        return True
    for part in field_expr.split(","):
        try:
            if part.startswith("*/"):
                step = int(part[2:])
                if step > 0 and value % step == 0:
                    return True
            elif "-" in part:
                lo, hi = part.split("-")
                if int(lo) <= value <= int(hi):
                    return True
            elif part.isdigit():
                num = int(part)
                if num == value:
                    return True
                # Standard cron spells Sunday as either 0 or 7.
                if max_value == 6 and num == 7 and value == 0:
                    return True
        except ValueError:
            # A malformed stored expression matches nothing instead of
            # crashing the scheduler loop that evaluates it.
            continue
    return False


def _validate_cron_expression(cron_expression: str) -> None:
    """Rejects malformed cron expressions with a clear reason instead of
    letting them crash deep inside the scheduler with a bare ValueError."""
    parts = cron_expression.strip().split()
    if len(parts) != 5:
        raise ValueError(
            "Invalid cron expression %r: expected 5 fields "
            "(minute hour day month weekday)." % cron_expression)
    for part in parts:
        if part == "*":
            continue
        for atom in part.split(","):
            body = atom[2:] if atom.startswith("*/") else atom
            for bound in body.split("-"):
                if bound == "*" or bound == "":
                    continue
                if not bound.isdigit():
                    raise ValueError(
                        "Invalid cron expression %r: field %r is not a "
                        "number, range, or step." % (cron_expression, part))


def cron_matches(cron_expression: str, when: datetime) -> bool:
    """Real 5-field (min hour day month weekday) cron matching -- no library
    dependency, but genuinely parses and evaluates the expression rather than
    ignoring it."""
    parts = cron_expression.strip().split()
    if len(parts) != 5:
        return False
    minute, hour, day, month, weekday = parts
    # Standard cron numbers weekdays Sunday=0 .. Saturday=6. Python's
    # datetime.weekday() numbers them Monday=0 .. Sunday=6 -- a genuine
    # off-by-one-day bug if used directly: a task scheduled for "every
    # Monday" (`1` in cron) would fire on Tuesday instead, confirmed by
    # direct probe (cron_matches("0 9 * * 1", <a real Monday>) returned
    # False before this fix). isoweekday() % 7 converts Python's
    # Monday=1..Sunday=7 into cron's Sunday=0..Saturday=6.
    cron_weekday = when.isoweekday() % 7
    return (
        _field_matches(when.minute, minute, 59)
        and _field_matches(when.hour, hour, 23)
        and _field_matches(when.day, day, 31)
        and _field_matches(when.month, month, 12)
        and _field_matches(cron_weekday, weekday, 6)
    )


def _next_run_after(cron_expression: str, after: float, horizon_minutes: int = 60 * 24 * 8) -> Optional[float]:
    """Scans forward minute-by-minute (bounded to horizon_minutes, default 8
    days) for the next timestamp the cron expression matches. Simple and
    correct rather than clever; a scheduler with thousands of tasks would
    need a smarter approach, this one doesn't have that scale."""
    start = datetime.fromtimestamp(after).replace(second=0, microsecond=0)
    for i in range(1, horizon_minutes + 1):
        candidate = datetime.fromtimestamp(start.timestamp() + i * 60)
        if cron_matches(cron_expression, candidate):
            return candidate.timestamp()
    return None


class TaskSchedulerEngine:
    def __init__(self, path: str = DEFAULT_SCHEDULE_PATH):
        self.path = path
        self._tasks: Dict[str, ScheduledTask] = {}
        self._load()
        if not self._tasks:
            self._init_default_schedules()

    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, json.JSONDecodeError):
            self._tasks = {}
            return
        if not isinstance(raw, dict):
            self._tasks = {}
            return
        # Each stored task loads independently: one malformed entry must
        # not wipe every other valid task (measured: a single bad entry
        # discarded the whole file and the engine silently reseeded
        # defaults over the user's real tasks).
        tasks: Dict[str, ScheduledTask] = {}
        for tid, data in raw.items():
            try:
                tasks[tid] = ScheduledTask(**data)
            except TypeError:
                continue
        self._tasks = tasks

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = f"{self.path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({tid: asdict(t) for tid, t in self._tasks.items()}, f, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def _init_default_schedules(self):
        # Seeded OFF. A team run costs minutes of local LLM each; firing
        # audits by default burned every fresh install for nothing (they
        # failed: a builder team cannot do ops checks). Daily health runs
        # in the self-loop instead. Enable these by hand if wanted.
        self.register_task(
            cron_expression="0 * * * *",
            goal="Run the Saleha AST security scanner on the saleha/core folder and report vulnerability counts by severity. Do not write any new files. Report numbers only.",
            agent_target="SecurityGuardAgent",
            enabled=False,
        )
        self.register_task(
            cron_expression="*/30 * * * *",
            goal="Run pip list --outdated in the Saleha venv and report the top 5 outdated packages with versions. Do not write any new files. Report only.",
            agent_target="DevOpsAgent",
            enabled=False,
        )

    def register_task(self, cron_expression: str, goal: str, agent_target: str = "Swarm",
                      enabled: bool = True) -> ScheduledTask:
        clean_cron = cron_expression.strip()
        _validate_cron_expression(clean_cron)
        clean_goal = goal.strip()
        if not clean_goal:
            raise ValueError("A scheduled task needs a goal; empty text would run forever doing nothing.")
        # The 280 junk tasks were identical goal+cron registered hundreds of
        # times. Same goal on the same schedule is the same task: return it
        # instead of cloning it.
        for existing in self._tasks.values():
            if existing.goal.strip() == clean_goal and existing.cron_expression.strip() == clean_cron:
                return existing
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        task = ScheduledTask(
            task_id=task_id,
            cron_expression=clean_cron,
            goal=clean_goal,
            agent_target=agent_target,
            enabled=enabled,
            next_run_timestamp=_next_run_after(clean_cron, time.time()),
        )
        self._tasks[task_id] = task
        self._save()
        return task

    def list_tasks(self) -> List[ScheduledTask]:
        return list(self._tasks.values())

    def get_task(self, task_id: str) -> Optional[ScheduledTask]:
        return self._tasks.get(task_id)

    def cancel_task(self, task_id: str) -> bool:
        if task_id in self._tasks:
            del self._tasks[task_id]
            self._save()
            return True
        return False

    def trigger_task_now(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Actually runs the task's goal through the orchestrator, rather
        than fabricating a SUCCESS result with a fixed duration."""
        task = self._tasks.get(task_id)
        if not task:
            return None

        from saleha.core.memory.task_history import TaskHistory
        from saleha.core.swarm.team_orchestrator import TeamOrchestrator

        start = time.perf_counter()
        try:
            result = TeamOrchestrator().run_team_workflow(task.goal)
            success = result.success
            code = result.code
            err = "" if success else (getattr(result, "execution_error", "") or "workflow reported failure")
        except Exception as exc:
            success = False
            code = ""
            err = f"{type(exc).__name__}: {exc}"
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        task.total_executions += 1
        task.last_run_timestamp = time.time()
        task.last_status = "SUCCESS" if success else "FAILED"
        task.last_error = err[:500]
        task.next_run_timestamp = _next_run_after(task.cron_expression, task.last_run_timestamp)
        self._save()

        with contextlib.suppress(Exception):
            TaskHistory().log(goal=task.goal, model="scheduler", success=success, code=code, task_id=task.task_id)

        return {
            "task_id": task.task_id,
            "goal": task.goal,
            "status": task.last_status,
            "error": err[:500],
            "executed_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(task.last_run_timestamp)),
            "duration_ms": duration_ms,
        }

    def run_due_tasks(self) -> List[Dict[str, Any]]:
        """Executes every enabled task whose next_run_timestamp has passed.
        No process runs this automatically -- call it periodically (CLI/cron)."""
        now = time.time()
        results = []
        for task in list(self._tasks.values()):
            if task.enabled and task.next_run_timestamp and task.next_run_timestamp <= now:
                outcome = self.trigger_task_now(task.task_id)
                if outcome:
                    results.append(outcome)
        return results


task_scheduler = TaskSchedulerEngine()
