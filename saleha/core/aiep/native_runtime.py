"""End-to-end client for the native AIEP Rust runtime (`aiep/`).

`AIEPNativeRuntimeRunner` talks HTTP to a running `aiep-server` or launches the
compiled binary on a free localhost port, then drives one full AIEP task
lifecycle: register workspace agent -> create task -> formalize -> plan ->
authorize -> schedule -> execute -> verify -> inspect events/audit. Every step
is physical HTTP; a missing binary, unreachable server, or rejected request is
reported as an explicit failure with its stage and error body.
"""

from __future__ import annotations

import http.client
import json
import os
import secrets
import socket
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

SERVER_PERMISSIONS: tuple[str, ...] = ("write_workspace", "read_artifact")
SERVER_BUILD_HINT = "cd aiep && cargo build -p aiep-server"


@dataclass
class NativeHttpResponse:
    ok: bool
    status: int
    data: Any
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": self.ok, "status": self.status, "data": self.data, "error": self.error}


@dataclass
class NativeLifecycleResult:
    available: bool
    ok: bool
    task_id: str = ""
    agent_id: str = ""
    status: str = ""
    verified: bool = False
    artifact_sha256: str = ""
    stages: List[Dict[str, Any]] = field(default_factory=list)
    events: List[Dict[str, Any]] = field(default_factory=list)
    audit_count: int = 0
    error: str = ""
    server_mode: str = ""
    server_detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "available": self.available,
            "ok": self.ok,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "status": self.status,
            "verified": self.verified,
            "artifact_sha256": self.artifact_sha256,
            "stages": self.stages,
            "events": self.events,
            "audit_count": self.audit_count,
            "error": self.error,
            "server_mode": self.server_mode,
            "server_detail": self.server_detail,
        }


class AIEPNativeRuntimeClient:
    """Small stdlib HTTP client for the aiep-server JSON API."""

    def __init__(self, base_url: str, timeout_s: float = 15.0, api_token: Optional[str] = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = float(timeout_s)
        self.api_token = api_token or os.environ.get("AIEP_API_TOKEN")

    def request(
        self, method: str, path: str, payload: Optional[Dict[str, Any]] = None
    ) -> NativeHttpResponse:
        parts = urlsplit(self.base_url)
        if parts.scheme != "http" or not parts.hostname:
            return NativeHttpResponse(False, 0, None, f"unsupported base URL: {self.base_url}")
        body = None
        headers: Dict[str, str] = {}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn: Optional[http.client.HTTPConnection] = None
        try:
            conn = http.client.HTTPConnection(
                parts.hostname, parts.port or 80, timeout=self.timeout_s
            )
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read()
        except (OSError, http.client.HTTPException, ValueError) as exc:
            return NativeHttpResponse(False, 0, None, f"{method} {path} failed: {exc}")
        finally:
            if conn is not None:
                conn.close()
        try:
            data: Any = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, ValueError) as exc:
            return NativeHttpResponse(
                False, response.status, None, f"invalid JSON response: {exc}"
            )
        if 200 <= response.status < 300:
            return NativeHttpResponse(True, response.status, data)
        error = ""
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            error = str(data["error"].get("message") or data["error"].get("code") or "")
        if not error:
            error = f"HTTP {response.status}"
        return NativeHttpResponse(False, response.status, data, error)

    def health(self) -> NativeHttpResponse:
        return self.request("GET", "/health")

    def register_agent(
        self,
        name: str,
        capabilities: List[str],
        permissions: Optional[List[str]] = None,
    ) -> NativeHttpResponse:
        return self.request(
            "POST",
            "/agents",
            {
                "name": name,
                "version": "1.0.0",
                "description": "Saleha local workspace echo agent",
                "capabilities": capabilities,
                "permissions": list(permissions if permissions is not None else SERVER_PERMISSIONS),
            },
        )


def _find_server_binary(repo_root: Path) -> Optional[Path]:
    override = os.environ.get("AIEP_SERVER_BIN")
    if override:
        candidate = Path(override)
        return candidate if candidate.is_file() else None
    exe = "aiep-server.exe" if os.name == "nt" else "aiep-server"
    for profile in ("release", "debug"):
        candidate = repo_root / "aiep" / "target" / profile / exe
        if candidate.is_file():
            return candidate
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class AIEPNativeRuntimeRunner:
    """Runs a full AIEP native task lifecycle against `aiep-server`."""

    def __init__(
        self,
        repo_root: Optional[Path] = None,
        base_url: Optional[str] = None,
        server_bin: Optional[Path] = None,
    ) -> None:
        self.repo_root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[3]
        self.base_url = base_url or os.environ.get("AIEP_NATIVE_URL") or ""
        self.server_bin = Path(server_bin) if server_bin is not None else None

    def _start_server(self, timeout_s: float, api_token: str) -> tuple[Optional[subprocess.Popen[str]], str, str]:
        binary = self.server_bin or _find_server_binary(self.repo_root)
        if binary is None or not binary.is_file():
            return None, "127.0.0.1", (
                f"aiep-server binary not found ({SERVER_BUILD_HINT})"
            )
        port = _free_port()
        env = os.environ.copy()
        env["AIEP_BIND"] = f"127.0.0.1:{port}"
        env["AIEP_API_TOKEN"] = api_token
        env["AIEP_DEV_EPHEMERAL"] = "1"
        env.pop("AIEP_DATABASE_URL", None)
        env.pop("AIEP_ARTIFACT_DIR", None)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            proc = subprocess.Popen(
                [str(binary)],
                cwd=str(binary.parent),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )
        except OSError as exc:
            return None, "127.0.0.1", f"could not launch {binary}: {exc}"
        url = f"http://127.0.0.1:{port}"
        client = AIEPNativeRuntimeClient(url, timeout_s=2.0, api_token=api_token)
        deadline = time.monotonic() + timeout_s
        last_error = "server did not answer /health"
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                try:
                    _, stderr = proc.communicate(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    stderr = ""
                detail = (stderr or f"exited with code {proc.returncode}").strip()
                return None, url, f"aiep-server exited before health: {detail[-400:]}"
            health = client.health()
            if health.ok and isinstance(health.data, dict) and health.data.get("status") == "ok":
                return proc, url, "launched aiep-server"
            last_error = health.error or last_error
            time.sleep(0.05)
        self._stop_server(proc)
        return None, url, f"aiep-server health timeout after {timeout_s:g}s: {last_error}"

    @staticmethod
    def _stop_server(proc: Optional[subprocess.Popen[str]]) -> None:
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass

    def run_task(
        self,
        objective: str,
        title: Optional[str] = None,
        timeout_s: float = 60.0,
        authorized_by: str = "saleha-agent",
    ) -> NativeLifecycleResult:
        result = NativeLifecycleResult(available=True, ok=False)
        if not isinstance(objective, str) or not objective.strip():
            result.available = False
            result.error = "objective must be a non-empty string"
            return result
        task_title = title.strip() if isinstance(title, str) and title.strip() else objective[:80]
        proc: Optional[subprocess.Popen[str]] = None
        api_token = os.environ.get("AIEP_API_TOKEN") or secrets.token_hex(32)
        if self.base_url:
            if not os.environ.get("AIEP_API_TOKEN"):
                result.available = False
                result.error = "AIEP_API_TOKEN is required when connecting to an external AIEP server"
                return result
            url = self.base_url
            result.server_mode = "external"
            result.server_detail = url
        else:
            proc, url, detail = self._start_server(
                min(10.0, max(1.0, float(timeout_s))),
                api_token,
            )
            result.server_mode = "launched"
            result.server_detail = detail
            if proc is None:
                result.available = False
                result.error = detail
                return result
        client = AIEPNativeRuntimeClient(
            url,
            timeout_s=min(30.0, max(1.0, float(timeout_s))),
            api_token=api_token,
        )
        if result.server_mode == "external":
            health = client.health()
            if not health.ok:
                result.available = False
                result.error = f"aiep-server health failed: {health.error}"
                return result

        def stage(
            name: str,
            method: str,
            path: str,
            payload: Optional[Dict[str, Any]] = None,
        ) -> NativeHttpResponse:
            response = client.request(method, path, payload)
            result.stages.append(
                {
                    "stage": name,
                    "ok": response.ok,
                    "status": response.status,
                    "error": response.error,
                }
            )
            return response

        try:
            capability = str(uuid.uuid4())
            agent = stage(
                "register_agent",
                "POST",
                "/agents",
                {
                    "name": "saleha-python-agent",
                    "version": "1.0.0",
                    "description": "Agent registered by the Saleha Python native runtime bridge",
                    "capabilities": [capability],
                    "permissions": list(SERVER_PERMISSIONS),
                },
            )
            if not agent.ok:
                result.error = f"register_agent: {agent.error}"
                return result
            result.agent_id = str((agent.data or {}).get("descriptor", {}).get("id", ""))

            task_id = str(uuid.uuid4())
            result.task_id = task_id
            created = stage(
                "create_task",
                "POST",
                "/tasks",
                {
                    "id": task_id,
                    "title": task_title,
                    "objective": objective.strip(),
                    "required_capabilities": [capability],
                },
            )
            if not created.ok:
                result.error = f"create_task: {created.error}"
                return result
            result.status = str((created.data or {}).get("status", ""))

            for action in ("formalize", "plan"):
                moved = stage(action, "POST", f"/tasks/{task_id}/{action}")
                if not moved.ok:
                    result.error = f"{action}: {moved.error}"
                    return result
                result.status = str((moved.data or {}).get("status", result.status))

            authorized = stage(
                "authorize",
                "POST",
                f"/tasks/{task_id}/authorize",
                {"authorized_by": authorized_by, "reason": "Saleha native runtime end-to-end run"},
            )
            if not authorized.ok:
                result.error = f"authorize: {authorized.error}"
                return result
            result.status = str((authorized.data or {}).get("status", result.status))

            scheduled = stage("schedule", "POST", f"/tasks/{task_id}/schedule")
            if not scheduled.ok:
                result.error = f"schedule: {scheduled.error}"
                return result

            executed = stage("execute", "POST", f"/tasks/{task_id}/execute")
            if not executed.ok:
                result.error = f"execute: {executed.error}"
                return result
            execution = executed.data or {}
            artifact = execution.get("artifact") if isinstance(execution, dict) else None
            if isinstance(artifact, dict):
                result.artifact_sha256 = str(artifact.get("sha256", ""))

            verified = stage("verify", "POST", f"/tasks/{task_id}/verify")
            if not verified.ok:
                result.error = f"verify: {verified.error}"
                return result
            report = verified.data or {}
            result.verified = bool(report.get("passed")) if isinstance(report, dict) else False
            if not result.verified:
                result.error = "verification report did not pass"
                return result

            final = stage("get_task", "GET", f"/tasks/{task_id}")
            if not final.ok:
                result.error = f"get_task: {final.error}"
                return result
            result.status = str((final.data or {}).get("status", ""))

            events = stage("events", "GET", f"/tasks/{task_id}/events")
            if events.ok and isinstance(events.data, list):
                result.events = events.data
            audit = stage("audit", "GET", "/audit")
            if audit.ok and isinstance(audit.data, list):
                result.audit_count = len(audit.data)

            if result.status != "COMPLETED":
                result.error = f"task ended in status {result.status!r}, expected COMPLETED"
                return result
            result.ok = True
            return result
        finally:
            self._stop_server(proc)


def run_native_task(
    objective: str,
    title: Optional[str] = None,
    timeout_s: float = 60.0,
    repo_root: Optional[Path] = None,
    base_url: Optional[str] = None,
    server_bin: Optional[Path] = None,
) -> Dict[str, Any]:
    """Convenience wrapper returning a JSON-serialisable lifecycle report."""
    runner = AIEPNativeRuntimeRunner(
        repo_root=repo_root, base_url=base_url, server_bin=server_bin
    )
    return runner.run_task(objective=objective, title=title, timeout_s=timeout_s).to_dict()
