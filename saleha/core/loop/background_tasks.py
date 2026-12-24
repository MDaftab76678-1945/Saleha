"""Background subagent tasks (Agent Runtime v2).

``SubagentRuntime`` runs children that the parent waits for. This module adds
the asynchronous half: ``spawn_background`` starts a bounded child in a daemon
thread, the parent keeps working, and ``check_task`` / ``cancel_task`` /
``list_tasks`` report what actually happened.

Honesty rules:
- a queued or running task recovered from disk after a crash is marked
  ``interrupted``, never assumed to have succeeded;
- cancelling a running task requests cancellation and reports ``cancelled``
  only after the child loop has actually stopped (its step loop checks the
  cancel event);
- persistence failures are logged, never silently swallowed.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from saleha.core.loop.subagent_runtime import (
    SubagentOutcome,
    SubagentRuntime,
    SubagentSpec,
)
from saleha.core.platform.atomic_io import atomic_write_json, read_json

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = ("queued", "running")
TERMINAL_STATUSES = ("succeeded", "failed", "cancelled", "interrupted")


@dataclass
class BackgroundTask:
    task_id: str
    goal: str
    status: str = "queued"
    created_at: float = field(default_factory=time.time)
    started_at: float = 0.0
    finished_at: float = 0.0
    summary: str = ""
    error: str = ""
    steps: int = 0
    tool_counts: Dict[str, int] = field(default_factory=dict)
    timeout_sec: float = 0.0
    allow_write: bool = False
    cancel_requested: bool = False

    @property
    def terminal(self) -> bool:
        return self.status in TERMINAL_STATUSES

    def snapshot(self) -> "BackgroundTask":
        return replace(self, tool_counts=dict(self.tool_counts))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BackgroundTask":
        tool_counts = data.get("tool_counts")
        return cls(
            task_id=str(data.get("task_id", "")),
            goal=str(data.get("goal", "")),
            status=str(data.get("status", "queued")),
            created_at=float(data.get("created_at", 0.0) or 0.0),
            started_at=float(data.get("started_at", 0.0) or 0.0),
            finished_at=float(data.get("finished_at", 0.0) or 0.0),
            summary=str(data.get("summary", "") or ""),
            error=str(data.get("error", "") or ""),
            steps=int(data.get("steps", 0) or 0),
            tool_counts=dict(tool_counts) if isinstance(tool_counts, dict) else {},
            timeout_sec=float(data.get("timeout_sec", 0.0) or 0.0),
            allow_write=bool(data.get("allow_write", False)),
            cancel_requested=bool(data.get("cancel_requested", False)),
        )


class BackgroundTaskManager:
    """Runs SubagentSpec tasks asynchronously with bounded concurrency."""

    def __init__(
        self,
        loop_factory: Callable[[SubagentSpec], Any],
        *,
        max_workers: int = 4,
        persistence_dir: Optional[Union[str, Path]] = None,
    ) -> None:
        if not callable(loop_factory):
            raise TypeError("loop_factory must be callable")
        self.loop_factory = loop_factory
        self.max_workers = max(1, int(max_workers))
        self.persistence_dir = Path(persistence_dir) if persistence_dir else None
        self._runtime = SubagentRuntime(loop_factory, max_workers=self.max_workers,
                                        max_subagents=self.max_workers)
        self._lock = threading.RLock()
        self._tasks: Dict[str, BackgroundTask] = {}
        self._cancel_events: Dict[str, threading.Event] = {}
        self._threads: Dict[str, threading.Thread] = {}
        self._slots = threading.BoundedSemaphore(self.max_workers)
        if self.persistence_dir is not None:
            self._recover_from_disk()

    # ------------------------------------------------------------------
    # Persistence / recovery
    # ------------------------------------------------------------------
    def _task_path(self, task_id: str) -> Optional[Path]:
        if self.persistence_dir is None:
            return None
        if "/" in task_id or "\\" in task_id or ".." in task_id:
            return None
        return self.persistence_dir / f"{task_id}.json"

    def _persist(self, task: BackgroundTask) -> None:
        path = self._task_path(task.task_id)
        if path is None:
            return
        atomic_write_json(path, task.to_dict(), log=logger)

    def _recover_from_disk(self) -> None:
        assert self.persistence_dir is not None
        if not self.persistence_dir.is_dir():
            return
        for path in sorted(self.persistence_dir.glob("*.json")):
            data = read_json(path, log=logger)
            if not isinstance(data, dict):
                continue
            try:
                task = BackgroundTask.from_dict(data)
            except (TypeError, ValueError):
                logger.warning("skipping corrupt background task %s", path)
                continue
            if not task.task_id:
                logger.warning("skipping background task without task_id: %s", path)
                continue
            if task.status in ACTIVE_STATUSES:
                task.status = "interrupted"
                task.finished_at = task.finished_at or time.time()
                task.error = (
                    "process ended before this background task finished; "
                    "the child's outcome is unknown (it may or may not have "
                    "completed its work)")
                logger.warning("background task %s was %s at restart; marked interrupted",
                               task.task_id, data.get("status"))
                self._persist(task)
            self._tasks[task.task_id] = task

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def submit(self, spec: SubagentSpec) -> BackgroundTask:
        """Queue a child task on a daemon worker thread and return its snapshot."""
        with self._lock:
            if spec.task_id in self._tasks:
                raise ValueError(f"duplicate background task_id '{spec.task_id}'")
            event = threading.Event()
            spec.cancel_event = event
            task = BackgroundTask(
                task_id=spec.task_id,
                goal=spec.goal,
                timeout_sec=spec.timeout_sec,
                allow_write=spec.allow_write,
            )
            self._tasks[task.task_id] = task
            self._cancel_events[task.task_id] = event
            self._persist(task)
            thread = threading.Thread(
                target=self._run_task,
                args=(spec, event),
                name=f"saleha-bg-{spec.task_id}",
                daemon=True,
            )
            self._threads[task.task_id] = thread
            snapshot = task.snapshot()
            thread.start()
            return snapshot

    def _run_task(self, spec: SubagentSpec, event: threading.Event) -> None:
        task_id = spec.task_id
        slot_acquired = False
        try:
            while not self._slots.acquire(timeout=0.05):
                if event.is_set():
                    self._finish_cancelled(task_id, "cancelled while queued")
                    return
            slot_acquired = True
            with self._lock:
                task = self._tasks.get(task_id)
                if task is None:
                    return
                if event.is_set():
                    self._mark_cancelled_locked(task, "cancelled before start")
                    return
                task.status = "running"
                task.started_at = time.time()
                self._persist(task)

            outcome = self._runtime.run_one(spec)
            self._record_outcome(task_id, outcome, event)
        except Exception as exc:  # runtime-level fault, never hide it
            logger.exception("background task '%s' crashed", task_id)
            with self._lock:
                task = self._tasks.get(task_id)
                if task is not None and not task.terminal:
                    task.status = "failed"
                    task.error = f"{type(exc).__name__}: {exc}"
                    task.finished_at = time.time()
                    self._persist(task)
        finally:
            if slot_acquired:
                self._slots.release()
            with self._lock:
                self._threads.pop(task_id, None)

    def _mark_cancelled_locked(self, task: BackgroundTask, reason: str) -> None:
        task.status = "cancelled"
        task.cancel_requested = True
        task.error = reason
        task.finished_at = time.time()
        self._persist(task)

    def _finish_cancelled(self, task_id: str, reason: str) -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is not None and not task.terminal:
                self._mark_cancelled_locked(task, reason)

    def _record_outcome(
        self,
        task_id: str,
        outcome: SubagentOutcome,
        event: threading.Event,
    ) -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return
            task.steps = outcome.steps
            task.tool_counts = dict(outcome.tool_counts)
            task.summary = outcome.summary
            task.finished_at = time.time()
            if outcome.success:
                task.status = "succeeded"
                task.error = ""
            elif event.is_set() or "cancel" in outcome.error.lower():
                task.status = "cancelled"
                task.error = outcome.error or "cancelled by caller"
            else:
                task.status = "failed"
                task.error = outcome.error or "child did not report success"
            self._persist(task)

    # ------------------------------------------------------------------
    # Inspection / control
    # ------------------------------------------------------------------
    def get(self, task_id: str) -> Optional[BackgroundTask]:
        with self._lock:
            task = self._tasks.get(task_id)
            return task.snapshot() if task is not None else None

    def list_tasks(self) -> List[BackgroundTask]:
        with self._lock:
            tasks = [t.snapshot() for t in self._tasks.values()]
        tasks.sort(key=lambda t: t.created_at)
        return tasks

    def cancel(self, task_id: str) -> bool:
        """Request cancellation; returns False for unknown/terminal tasks."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.terminal:
                return False
            event = self._cancel_events.get(task_id)
            if event is not None:
                event.set()
            task.cancel_requested = True
            if task.status == "queued":
                self._mark_cancelled_locked(task, "cancelled before start")
            else:
                # The task is genuinely still running until its loop exits;
                # record the request instead of faking a terminal status.
                self._persist(task)
            return True

    def wait(self, task_id: str, timeout: Optional[float] = None) -> Optional[BackgroundTask]:
        with self._lock:
            thread = self._threads.get(task_id)
        if thread is not None:
            thread.join(timeout)
        return self.get(task_id)


def format_task(task: BackgroundTask) -> str:
    """One compact status line for a background task."""
    detail = task.summary if task.status == "succeeded" else (task.error or task.summary)
    detail = " ".join(str(detail or "").split())
    if len(detail) > 400:
        detail = detail[:397] + "..."
    head = f"[{task.task_id}] {task.status.upper()}"
    if task.cancel_requested and task.status == "running":
        head += " (cancel requested)"
    if task.steps:
        head += f" ({task.steps} step(s))"
    return f"{head}: {detail}" if detail else head
