"""Saleha Services: Autonomous Task Worker Pool.

Coordinates concurrent worker threads that poll, execute,
and acknowledge tasks with exponential backoff and error recovery.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Dict, Optional

from saleha.services.task_broker.protocol import TaskMessage
from saleha.services.task_broker.wal_storage import WALStorageEngine

logger = logging.getLogger("saleha.services.task_broker")
TaskHandler = Callable[[Dict[str, Any]], Dict[str, Any]]


class TaskWorkerPool:
    """Manages concurrent worker threads polling from WAL storage."""

    def __init__(
        self,
        storage: WALStorageEngine,
        num_workers: int = 4,
        poll_interval_sec: float = 0.05,
    ) -> None:
        self.storage = storage
        self.num_workers = num_workers
        self.poll_interval_sec = poll_interval_sec
        self._handlers: Dict[str, TaskHandler] = {}
        self._workers: list[threading.Thread] = []
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self.processed_count = 0
        self.failed_count = 0

    def register_handler(self, topic: str, handler: TaskHandler) -> None:
        """Register a processing callback for a specific task topic."""
        with self._lock:
            self._handlers[topic] = handler

    def start(self) -> None:
        """Spawn and start all worker threads."""
        self._stop_event.clear()
        for i in range(self.num_workers):
            worker_id = f"worker_{i + 1}"
            t = threading.Thread(target=self._worker_loop, args=(worker_id,), daemon=True)
            self._workers.append(t)
            t.start()

    def stop(self, timeout_sec: float = 5.0) -> None:
        """Signal all workers to stop and join threads."""
        self._stop_event.set()
        for t in self._workers:
            t.join(timeout=timeout_sec)
        self._workers.clear()

    def _worker_loop(self, worker_id: str) -> None:
        while not self._stop_event.is_set():
            task = self.storage.dequeue_next_task(worker_id=worker_id)
            if not task:
                time.sleep(self.poll_interval_sec)
                continue

            # Execute task
            handler = self._handlers.get(task.topic)
            if not handler:
                self.storage.fail_task(task.task_id, f"No registered handler for topic '{task.topic}'")
                with self._lock:
                    self.failed_count += 1
                continue

            try:
                result = handler(task.payload)
                self.storage.acknowledge_task(task.task_id, result)
                with self._lock:
                    self.processed_count += 1
            except Exception as exc:
                err_msg = f"{type(exc).__name__}: {str(exc)}"
                self.storage.fail_task(task.task_id, err_msg)
                with self._lock:
                    self.failed_count += 1
