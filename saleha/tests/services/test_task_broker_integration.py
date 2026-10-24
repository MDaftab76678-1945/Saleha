"""Integration tests for Distributed Task Broker Service.

Tests end-to-end HTTP submission, prioritized WAL dequeuing,
concurrent worker execution, failure recovery, and dead-letter routing.
"""

from __future__ import annotations

import json
import tempfile
import threading
import time
import urllib.request
from http import HTTPStatus
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

from saleha.services.task_broker import (
    TaskBrokerHTTPServer,
    TaskPriority,
    TaskState,
    WALStorageEngine,
    TaskWorkerPool,
)


class TestTaskBrokerIntegration:
    @pytest.fixture(autouse=True)
    def setup_broker_environment(self):
        # Ephemeral temp directory for SQLite WAL database
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            self.db_path = Path(tmp_dir) / "broker_wal.db"
            self.storage = WALStorageEngine(db_path=self.db_path)
            self.worker_pool = TaskWorkerPool(storage=self.storage, num_workers=4, poll_interval_sec=0.01)

            # Register topic handlers
            self.worker_pool.register_handler("math.square", lambda p: {"result": p["number"] ** 2})
            
            # Flaky handler: fails twice, then succeeds
            flaky_attempts = {"count": 0}
            def flaky_handler(p: Dict[str, Any]) -> Dict[str, Any]:
                flaky_attempts["count"] += 1
                if flaky_attempts["count"] < 3:
                    raise ValueError(f"Transient network glitch attempt {flaky_attempts['count']}")
                return {"recovered": True}

            self.worker_pool.register_handler("network.flaky", flaky_handler)
            
            # Fatal handler: always fails to test dead-letter queue
            def fatal_handler(p: Dict[str, Any]) -> Dict[str, Any]:
                raise RuntimeError("Simulated fatal execution failure")

            self.worker_pool.register_handler("fatal.error", fatal_handler)

            # Start worker pool
            self.worker_pool.start()

            # Start HTTP server on dynamic port (port 0 selects available OS port)
            self.server = TaskBrokerHTTPServer(("127.0.0.1", 0), self.storage, self.worker_pool)
            self.server_port = self.server.server_address[1]
            self.base_url = f"http://127.0.0.1:{self.server_port}"

            self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
            self.server_thread.start()

            yield

            # Clean teardown
            self.server.shutdown()
            self.server.server_close()
            self.worker_pool.stop()
            time.sleep(0.05)

    def _http_get(self, path: str) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            assert resp.status == HTTPStatus.OK
            return json.loads(resp.read().decode("utf-8"))

    def _http_post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        data_bytes = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            assert resp.status == HTTPStatus.CREATED
            return json.loads(resp.read().decode("utf-8"))

    def test_health_endpoint(self):
        """Verifies GET /api/v1/health returns HTTP 200 and healthy status."""
        data = self._http_get("/api/v1/health")
        assert data["status"] == "healthy"
        assert data["service"] == "saleha-task-broker"

    def test_end_to_end_task_execution(self):
        """Verifies submitting a task, background execution, and polling result."""
        submit_res = self._http_post(
            "/api/v1/tasks/submit",
            {"topic": "math.square", "payload": {"number": 12}},
        )
        task_id = submit_res["task"]["task_id"]

        # Poll until COMPLETED
        completed = False
        final_task: Optional[Dict[str, Any]] = None
        for _ in range(50):
            time.sleep(0.05)
            final_task = self._http_get(f"/api/v1/tasks/{task_id}")
            if final_task["state"] == TaskState.COMPLETED.value:
                completed = True
                break

        assert completed is True, f"Task did not complete in time: {final_task}"
        assert final_task is not None
        assert isinstance(final_task["result"], dict)
        assert final_task["result"]["result"] == 144
        assert final_task["worker_id"] is not None

    def test_retry_recovery_and_dead_letter_routing(self):
        """Verifies automatic retry recovery on transient errors and dead-letter on fatal errors."""
        # 1. Transient error task with max_retries=4 (succeeds on attempt 3)
        flaky_res = self._http_post(
            "/api/v1/tasks/submit",
            {"topic": "network.flaky", "payload": {"attempt": 1}, "max_retries": 4},
        )
        flaky_id = flaky_res["task"]["task_id"]

        t: Optional[Dict[str, Any]] = None
        for _ in range(50):
            time.sleep(0.05)
            t = self._http_get(f"/api/v1/tasks/{flaky_id}")
            if t["state"] == TaskState.COMPLETED.value:
                break
        assert t is not None
        assert t["state"] == TaskState.COMPLETED.value
        assert t["retry_count"] == 2  # Failed twice, succeeded on 3rd attempt

        # 2. Fatal error task with max_retries=2
        fatal_res = self._http_post(
            "/api/v1/tasks/submit",
            {"topic": "fatal.error", "payload": {}, "max_retries": 2},
        )
        fatal_id = fatal_res["task"]["task_id"]

        t_fatal: Optional[Dict[str, Any]] = None
        for _ in range(50):
            time.sleep(0.05)
            t_fatal = self._http_get(f"/api/v1/tasks/{fatal_id}")
            if t_fatal["state"] == TaskState.DEAD_LETTER.value:
                break

        assert t_fatal is not None
        assert t_fatal["state"] == TaskState.DEAD_LETTER.value
        assert t_fatal["retry_count"] >= 2
        assert "Simulated fatal execution failure" in str(t_fatal["error"])

    def test_high_concurrency_load(self):
        """Bombards the broker with 50 concurrent task submissions across threads."""
        submitted_ids = []
        lock = threading.Lock()

        def producer_worker(batch_id: int):
            for i in range(10):
                res = self._http_post(
                    "/api/v1/tasks/submit",
                    {"topic": "math.square", "payload": {"number": i}, "priority": TaskPriority.NORMAL.value},
                )
                with lock:
                    submitted_ids.append(res["task"]["task_id"])

        threads = [threading.Thread(target=producer_worker, args=(t,)) for t in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(submitted_ids) == 50

        # Wait for all 50 tasks to complete
        start_wait = time.time()
        while time.time() - start_wait < 10.0:
            stats = self._http_get("/api/v1/broker/stats")
            if stats.get("pending", 0) == 0 and stats.get("running", 0) == 0:
                break
            time.sleep(0.1)

        final_stats = self._http_get("/api/v1/broker/stats")
        assert final_stats["completed"] >= 50
        assert final_stats["pending"] == 0
