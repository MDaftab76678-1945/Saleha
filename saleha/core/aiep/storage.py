"""SQLite-backed DurableTaskRuntime and 5-tier AIEPKnowledgeStore.

Provides restart-safe task execution state, checkpoints, durable event logging,
and provenance-preserving memory with explicit contradiction detection (never
silently overwriting conflicting claims).
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.aiep.contracts import (
    ALLOWED_TASK_TRANSITIONS,
    EventEnvelope,
    ResourceBudget,
    TaskRecord,
    TaskState,
)

MEMORY_TIERS = frozenset({"episodic", "semantic", "procedural", "project", "evidence"})


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


class DurableTaskRuntime:
    """SQLite-persistent task state machine supporting checkpoints and crash recovery."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self._conn = _connect(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                project_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at_ms INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                parent_id TEXT,
                objective TEXT NOT NULL,
                state TEXT NOT NULL,
                priority INTEGER NOT NULL,
                dependencies_json TEXT NOT NULL,
                assigned_engine TEXT,
                budget_json TEXT NOT NULL,
                checkpoint_id TEXT,
                result_artifact_id TEXT,
                error_message TEXT NOT NULL,
                updated_at_ms INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS checkpoints (
                checkpoint_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                step_label TEXT NOT NULL,
                state_json TEXT NOT NULL,
                created_at_ms INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                producer TEXT NOT NULL,
                correlation_id TEXT NOT NULL,
                task_id TEXT,
                payload_json TEXT NOT NULL,
                timestamp_ms INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS artifacts (
                artifact_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                content_text TEXT NOT NULL,
                created_at_ms INTEGER NOT NULL
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def create_project(self, project_id: str, name: str) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO projects(project_id, name, created_at_ms) VALUES (?, ?, ?)",
            (project_id, name, int(time.time() * 1000)),
        )
        self._conn.commit()

    def create_task(self, task: TaskRecord) -> TaskRecord:
        self._conn.execute(
            """
            INSERT INTO tasks(
                task_id, project_id, parent_id, objective, state, priority,
                dependencies_json, assigned_engine, budget_json, checkpoint_id,
                result_artifact_id, error_message, updated_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task.task_id,
                task.project_id,
                task.parent_id,
                task.objective,
                task.state.value,
                task.priority,
                json.dumps(task.dependencies),
                task.assigned_engine,
                json.dumps(
                    {
                        "max_ms": task.budget.max_ms,
                        "max_memory_mb": task.budget.max_memory_mb,
                        "max_tokens": task.budget.max_tokens,
                        "max_cost_units": task.budget.max_cost_units,
                    }
                ),
                task.checkpoint_id,
                task.result_artifact_id,
                task.error_message,
                task.updated_at_ms,
            ),
        )
        self._conn.commit()
        return task

    def get_task(self, task_id: str) -> TaskRecord:
        row = self._conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(f"Task '{task_id}' not found")
        b = json.loads(row["budget_json"])
        return TaskRecord(
            task_id=row["task_id"],
            project_id=row["project_id"],
            parent_id=row["parent_id"],
            objective=row["objective"],
            state=TaskState(row["state"]),
            priority=row["priority"],
            dependencies=json.loads(row["dependencies_json"]),
            assigned_engine=row["assigned_engine"],
            budget=ResourceBudget(**b),
            checkpoint_id=row["checkpoint_id"],
            result_artifact_id=row["result_artifact_id"],
            error_message=row["error_message"],
            updated_at_ms=row["updated_at_ms"],
        )

    def transition(
        self,
        task_id: str,
        target: TaskState,
        assigned_engine: Optional[str] = None,
        result_artifact_id: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> TaskRecord:
        cur = self.get_task(task_id)
        allowed = ALLOWED_TASK_TRANSITIONS[cur.state]
        if target not in allowed:
            raise ValueError(f"Invalid task transition: {cur.state.value} -> {target.value}")
        if target == TaskState.RUNNING:
            for dep_id in cur.dependencies:
                dep = self.get_task(dep_id)
                if dep.state != TaskState.COMPLETED:
                    raise RuntimeError(f"Dependency '{dep_id}' is {dep.state.value}, not Completed")

        now_ms = int(time.time() * 1000)
        new_engine = assigned_engine if assigned_engine is not None else cur.assigned_engine
        new_art = result_artifact_id if result_artifact_id is not None else cur.result_artifact_id
        new_err = error_message if error_message is not None else cur.error_message
        self._conn.execute(
            """
            UPDATE tasks
            SET state = ?, assigned_engine = ?, result_artifact_id = ?, error_message = ?, updated_at_ms = ?
            WHERE task_id = ?
            """,
            (target.value, new_engine, new_art, new_err, now_ms, task_id),
        )
        self._conn.commit()
        return self.get_task(task_id)

    def save_checkpoint(self, task_id: str, step_label: str, state: Dict[str, Any]) -> str:
        ckpt_id = f"ckpt_{uuid.uuid4().hex[:12]}"
        now_ms = int(time.time() * 1000)
        self._conn.execute(
            "INSERT INTO checkpoints(checkpoint_id, task_id, step_label, state_json, created_at_ms) VALUES (?, ?, ?, ?, ?)",
            (ckpt_id, task_id, step_label, json.dumps(state, sort_keys=True), now_ms),
        )
        self._conn.execute(
            "UPDATE tasks SET checkpoint_id = ?, updated_at_ms = ? WHERE task_id = ?",
            (ckpt_id, now_ms, task_id),
        )
        self._conn.commit()
        return ckpt_id

    def load_latest_checkpoint(self, task_id: str) -> Optional[Tuple[str, str, Dict[str, Any]]]:
        row = self._conn.execute(
            """
            SELECT checkpoint_id, step_label, state_json
            FROM checkpoints
            WHERE task_id = ?
            ORDER BY created_at_ms DESC, rowid DESC
            LIMIT 1
            """,
            (task_id,),
        ).fetchone()
        if row is None:
            return None
        return row["checkpoint_id"], row["step_label"], json.loads(row["state_json"])

    def recover_incomplete_tasks(self) -> List[str]:
        """Moves interrupted Running/Verifying tasks into Recovery state after restart."""
        rows = self._conn.execute(
            "SELECT task_id FROM tasks WHERE state IN (?, ?)",
            (TaskState.RUNNING.value, TaskState.VERIFYING.value),
        ).fetchall()
        recovered: List[str] = []
        for row in rows:
            tid = str(row["task_id"])
            self.transition(tid, TaskState.RECOVERY, error_message="Recovered after restart")
            recovered.append(tid)
        return recovered

    def save_artifact(self, task_id: str, kind: str, content_text: str) -> str:
        art_id = f"art_{uuid.uuid4().hex[:12]}"
        self._conn.execute(
            "INSERT INTO artifacts(artifact_id, task_id, kind, content_text, created_at_ms) VALUES (?, ?, ?, ?, ?)",
            (art_id, task_id, kind, content_text, int(time.time() * 1000)),
        )
        self._conn.commit()
        return art_id

    def persist_event(self, event: EventEnvelope) -> None:
        self._conn.execute(
            """
            INSERT INTO events(event_id, event_type, producer, correlation_id, task_id, payload_json, timestamp_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.event_id,
                event.event_type,
                event.producer,
                event.correlation_id,
                event.task_id,
                json.dumps(event.payload, sort_keys=True),
                event.timestamp_ms,
            ),
        )
        self._conn.commit()

    def load_events(self, task_id: Optional[str] = None) -> List[EventEnvelope]:
        if task_id is None:
            rows = self._conn.execute("SELECT * FROM events ORDER BY timestamp_ms ASC, rowid ASC").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM events WHERE task_id = ? ORDER BY timestamp_ms ASC, rowid ASC",
                (task_id,),
            ).fetchall()
        return [
            EventEnvelope(
                event_id=r["event_id"],
                event_type=r["event_type"],
                producer=r["producer"],
                correlation_id=r["correlation_id"],
                task_id=r["task_id"],
                payload=json.loads(r["payload_json"]),
                timestamp_ms=r["timestamp_ms"],
            )
            for r in rows
        ]


# ============================================================================
# 5-Tier Knowledge Store with Provenance & Contradiction Detection
# ============================================================================


@dataclass
class KnowledgeRecord:
    record_id: str
    tier: str  # episodic, semantic, procedural, project, evidence
    subject: str
    claim: str
    polarity: bool  # True = asserts claim holds, False = asserts claim does not hold
    source: str
    status: str  # "observed", "verified", "contested", "superseded"
    confidence: float
    scope: Dict[str, Any] = field(default_factory=dict)
    relations: List[str] = field(default_factory=list)
    created_at_ms: int = field(default_factory=lambda: int(time.time() * 1000))


@dataclass
class ContradictionRecord:
    subject: str
    record_a_id: str
    record_b_id: str
    same_scope: bool
    classification: str  # "direct_conflict" or "scope_dependent"


class AIEPKnowledgeStore:
    """SQLite-backed 5-tier knowledge graph that flags contradictions without silent overwrite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self._conn = _connect(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS knowledge (
                record_id TEXT PRIMARY KEY,
                tier TEXT NOT NULL,
                subject TEXT NOT NULL,
                claim TEXT NOT NULL,
                polarity INTEGER NOT NULL,
                source TEXT NOT NULL,
                status TEXT NOT NULL,
                confidence REAL NOT NULL,
                scope_json TEXT NOT NULL,
                relations_json TEXT NOT NULL,
                created_at_ms INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS contradictions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                record_a_id TEXT NOT NULL,
                record_b_id TEXT NOT NULL,
                same_scope INTEGER NOT NULL,
                classification TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def store(self, record: KnowledgeRecord) -> List[ContradictionRecord]:
        """Stores record with full provenance and checks for opposing-polarity claims."""
        if record.tier not in MEMORY_TIERS:
            raise ValueError(f"Invalid tier '{record.tier}'; expected one of {sorted(MEMORY_TIERS)}")
        if not record.source.strip():
            raise ValueError("KnowledgeRecord.source must be non-empty")
        if not (0.0 <= record.confidence <= 1.0):
            raise ValueError("KnowledgeRecord.confidence must be in [0.0, 1.0]")

        existing = self._conn.execute(
            "SELECT * FROM knowledge WHERE subject = ?",
            (record.subject,),
        ).fetchall()

        found: List[ContradictionRecord] = []
        for row in existing:
            if bool(row["polarity"]) != record.polarity:
                other_scope = json.loads(row["scope_json"])
                same_scope = other_scope == record.scope
                classification = "direct_conflict" if same_scope else "scope_dependent"
                c = ContradictionRecord(
                    subject=record.subject,
                    record_a_id=row["record_id"],
                    record_b_id=record.record_id,
                    same_scope=same_scope,
                    classification=classification,
                )
                found.append(c)
                self._conn.execute(
                    """
                    INSERT INTO contradictions(subject, record_a_id, record_b_id, same_scope, classification)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (c.subject, c.record_a_id, c.record_b_id, int(same_scope), classification),
                )
                if same_scope:
                    record.status = "contested"
                    self._conn.execute(
                        "UPDATE knowledge SET status = 'contested' WHERE record_id = ?",
                        (row["record_id"],),
                    )

        self._conn.execute(
            """
            INSERT INTO knowledge(
                record_id, tier, subject, claim, polarity, source, status,
                confidence, scope_json, relations_json, created_at_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.record_id,
                record.tier,
                record.subject,
                record.claim,
                int(record.polarity),
                record.source,
                record.status,
                record.confidence,
                json.dumps(record.scope, sort_keys=True),
                json.dumps(record.relations),
                record.created_at_ms,
            ),
        )
        self._conn.commit()
        return found

    def query(self, tier: Optional[str] = None, subject: Optional[str] = None) -> List[KnowledgeRecord]:
        sql = "SELECT * FROM knowledge WHERE 1=1"
        params: List[Any] = []
        if tier is not None:
            sql += " AND tier = ?"
            params.append(tier)
        if subject is not None:
            sql += " AND subject = ?"
            params.append(subject)
        sql += " ORDER BY created_at_ms ASC, rowid ASC"
        rows = self._conn.execute(sql, params).fetchall()
        return [
            KnowledgeRecord(
                record_id=r["record_id"],
                tier=r["tier"],
                subject=r["subject"],
                claim=r["claim"],
                polarity=bool(r["polarity"]),
                source=r["source"],
                status=r["status"],
                confidence=r["confidence"],
                scope=json.loads(r["scope_json"]),
                relations=json.loads(r["relations_json"]),
                created_at_ms=r["created_at_ms"],
            )
            for r in rows
        ]

    def contradictions(self, subject: Optional[str] = None) -> List[ContradictionRecord]:
        if subject is None:
            rows = self._conn.execute("SELECT * FROM contradictions ORDER BY id ASC").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM contradictions WHERE subject = ? ORDER BY id ASC", (subject,)
            ).fetchall()
        return [
            ContradictionRecord(
                subject=r["subject"],
                record_a_id=r["record_a_id"],
                record_b_id=r["record_b_id"],
                same_scope=bool(r["same_scope"]),
                classification=r["classification"],
            )
            for r in rows
        ]
