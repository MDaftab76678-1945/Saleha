"""Saleha Services: SQLite Write-Ahead Log (WAL) Storage Layer.

Provides thread-safe, crash-resilient persistence for broker tasks
with indexed priority dequeuing and atomic state transitions.
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from saleha.services.task_broker.protocol import TaskMessage, TaskPriority, TaskState


class WALStorageEngine:
    """Thread-safe SQLite storage with Write-Ahead Logging (WAL) enabled."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self.db_path = str(db_path)
        self._lock = threading.Lock()
        self._init_db()

    @contextlib.contextmanager
    def _connection(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
        conn.row_factory = sqlite3.Row
        if self.db_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._lock, self._connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS broker_tasks (
                    task_id TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    priority INTEGER NOT NULL,
                    max_retries INTEGER NOT NULL,
                    retry_count INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    worker_id TEXT
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_dequeue ON broker_tasks(state, priority, created_at);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_topic ON broker_tasks(topic);")
            conn.commit()

    def insert_task(self, task: TaskMessage) -> None:
        with self._lock, self._connection() as conn:
            conn.execute(
                """
                INSERT INTO broker_tasks (
                    task_id, topic, payload_json, priority, max_retries,
                    retry_count, state, result_json, error, created_at,
                    updated_at, worker_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.task_id,
                    task.topic,
                    json.dumps(task.payload),
                    task.priority,
                    task.max_retries,
                    task.retry_count,
                    task.state,
                    json.dumps(task.result) if task.result else None,
                    task.error,
                    task.created_at,
                    task.updated_at,
                    task.worker_id,
                ),
            )
            conn.commit()

    def dequeue_next_task(self, worker_id: str, topic: Optional[str] = None) -> Optional[TaskMessage]:
        """Atomically selects and transitions the highest-priority pending task to RUNNING."""
        now = time.time()
        with self._lock, self._connection() as conn:
            query = """
                SELECT * FROM broker_tasks
                WHERE state = ?
            """
            params: List[Any] = [TaskState.PENDING.value]
            if topic:
                query += " AND topic = ?"
                params.append(topic)
            query += " ORDER BY priority ASC, created_at ASC LIMIT 1;"

            cur = conn.cursor()
            cur.execute(query, params)
            row = cur.fetchone()
            if not row:
                return None

            task_id = row["task_id"]
            conn.execute(
                """
                UPDATE broker_tasks
                SET state = ?, worker_id = ?, updated_at = ?
                WHERE task_id = ? AND state = ?;
                """,
                (TaskState.RUNNING.value, worker_id, now, task_id, TaskState.PENDING.value),
            )
            conn.commit()

            return self._row_to_task(row, override_state=TaskState.RUNNING.value, worker_id=worker_id, updated_at=now)

    def acknowledge_task(self, task_id: str, result: Dict[str, Any]) -> bool:
        """Mark task as successfully COMPLETED."""
        now = time.time()
        with self._lock, self._connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                UPDATE broker_tasks
                SET state = ?, result_json = ?, updated_at = ?, error = NULL
                WHERE task_id = ?;
                """,
                (TaskState.COMPLETED.value, json.dumps(result), now, task_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def fail_task(self, task_id: str, error_message: str) -> bool:
        """Increments retry count; transitions to DEAD_LETTER if retries exhausted."""
        now = time.time()
        with self._lock, self._connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT retry_count, max_retries FROM broker_tasks WHERE task_id = ?;", (task_id,))
            row = cur.fetchone()
            if not row:
                return False

            new_retry_count = row["retry_count"] + 1
            if new_retry_count >= row["max_retries"]:
                new_state = TaskState.DEAD_LETTER.value
            else:
                new_state = TaskState.PENDING.value  # Re-enqueue for retry

            cur.execute(
                """
                UPDATE broker_tasks
                SET state = ?, retry_count = ?, error = ?, updated_at = ?, worker_id = NULL
                WHERE task_id = ?;
                """,
                (new_state, new_retry_count, error_message, now, task_id),
            )
            conn.commit()
            return True

    def get_task(self, task_id: str) -> Optional[TaskMessage]:
        with self._lock, self._connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM broker_tasks WHERE task_id = ?;", (task_id,))
            row = cur.fetchone()
            return self._row_to_task(row) if row else None

    def get_stats(self) -> Dict[str, int]:
        with self._lock, self._connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT state, count(*) as count FROM broker_tasks GROUP BY state;")
            rows = cur.fetchall()
            counts = {r["state"]: r["count"] for r in rows}
            return {
                "pending": counts.get(TaskState.PENDING.value, 0),
                "running": counts.get(TaskState.RUNNING.value, 0),
                "completed": counts.get(TaskState.COMPLETED.value, 0),
                "failed": counts.get(TaskState.FAILED.value, 0),
                "dead_letter": counts.get(TaskState.DEAD_LETTER.value, 0),
                "total": sum(counts.values()),
            }

    @staticmethod
    def _row_to_task(
        row: sqlite3.Row,
        override_state: Optional[str] = None,
        worker_id: Optional[str] = None,
        updated_at: Optional[float] = None,
    ) -> TaskMessage:
        return TaskMessage(
            task_id=row["task_id"],
            topic=row["topic"],
            payload=json.loads(row["payload_json"]),
            priority=row["priority"],
            max_retries=row["max_retries"],
            retry_count=row["retry_count"],
            state=override_state or row["state"],
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            error=row["error"],
            created_at=row["created_at"],
            updated_at=updated_at or row["updated_at"],
            worker_id=worker_id if worker_id is not None else row["worker_id"],
        )
