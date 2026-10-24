"""Saleha Services: Distributed Task Broker HTTP REST Server.

Zero-dependency HTTP REST API engine powered by standard library
ThreadingHTTPServer for maximum cross-platform reliability on Python 3.14.
"""

from __future__ import annotations

import json
import logging
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple

from saleha.services.task_broker.protocol import TaskMessage, TaskPriority
from saleha.services.task_broker.wal_storage import WALStorageEngine
from saleha.services.task_broker.worker_pool import TaskWorkerPool

logger = logging.getLogger("saleha.services.task_broker")


class TaskBrokerRequestHandler(BaseHTTPRequestHandler):
    """Handles incoming REST API requests for task broker."""

    # Handlers injected by the server
    server: "TaskBrokerHTTPServer"  # type: ignore

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/v1/health":
            self._send_json({"status": "healthy", "service": "saleha-task-broker"}, HTTPStatus.OK)
            return

        if path == "/api/v1/broker/stats":
            stats = self.server.storage.get_stats()
            stats["active_workers"] = self.server.worker_pool.num_workers
            stats["processed_total"] = self.server.worker_pool.processed_count
            self._send_json(stats, HTTPStatus.OK)
            return

        if path.startswith("/api/v1/tasks/"):
            task_id = path.split("/")[-1]
            task = self.server.storage.get_task(task_id)
            if not task:
                self._send_json({"error": "Task not found", "task_id": task_id}, HTTPStatus.NOT_FOUND)
                return
            self._send_json(task.to_dict(), HTTPStatus.OK)
            return

        self._send_json({"error": "Endpoint not found", "path": path}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/v1/tasks/submit":
            body = self._read_json_body()
            if body is None:
                return

            topic = body.get("topic")
            payload = body.get("payload")
            priority = body.get("priority", TaskPriority.NORMAL.value)
            max_retries = body.get("max_retries", 3)
            task_id = body.get("task_id")

            if not topic or payload is None:
                self._send_json({"error": "Fields 'topic' and 'payload' are required."}, HTTPStatus.BAD_REQUEST)
                return

            task = TaskMessage.create(
                topic=topic,
                payload=payload,
                priority=priority,
                max_retries=max_retries,
                task_id=task_id,
            )
            self.server.storage.insert_task(task)
            self._send_json({"status": "submitted", "task": task.to_dict()}, HTTPStatus.CREATED)
            return

        self._send_json({"error": "Endpoint not found", "path": path}, HTTPStatus.NOT_FOUND)

    def _read_json_body(self) -> Optional[Dict[str, Any]]:
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length == 0:
            self._send_json({"error": "Empty request body"}, HTTPStatus.BAD_REQUEST)
            return None
        try:
            raw_data = self.rfile.read(content_length).decode("utf-8")
            return json.loads(raw_data)
        except Exception as exc:
            self._send_json({"error": f"Invalid JSON payload: {str(exc)}"}, HTTPStatus.BAD_REQUEST)
            return None

    def _send_json(self, data: Dict[str, Any], status: HTTPStatus) -> None:
        response_bytes = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(response_bytes)

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress default stdout access logging during tests."""
        pass


class TaskBrokerHTTPServer(ThreadingHTTPServer):
    """Custom ThreadingHTTPServer holding storage and worker pool references."""

    def __init__(
        self,
        server_address: Tuple[str, int],
        storage: WALStorageEngine,
        worker_pool: TaskWorkerPool,
    ) -> None:
        super().__init__(server_address, TaskBrokerRequestHandler)
        self.storage = storage
        self.worker_pool = worker_pool
        self.daemon_threads = True
