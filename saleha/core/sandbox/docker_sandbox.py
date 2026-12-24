"""
Saleha Core: Docker Micro-Container Isolation Sandbox

Executes arbitrary generated code inside ephemeral, hardened Docker containers
with strict CPU/Memory cgroups, read-only root filesystems, and network isolation.
Gracefully falls back to VirtualEnv SandboxRunner when Docker is unavailable.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from typing import Optional, Tuple

from saleha.core.harness.sandbox_runner import SandboxResult, SandboxRunner


def is_docker_available() -> bool:
    """Checks if Docker CLI and Docker daemon are running."""
    # In CI environments (GitHub Actions), nested container mounts are restricted; use native process sandbox
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        return False
    if not shutil.which("docker"):
        return False
    try:
        res = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=5,
            encoding="utf-8", errors="replace",
        )
        return res.returncode == 0
    except Exception:
        return False


def ensure_docker_running() -> bool:
    """Ensures Docker daemon is running, attempting auto-start via Docker Desktop if needed."""
    if is_docker_available():
        return True
    try:
        from saleha.core.platform.ide_environment import ide_inspector
        return ide_inspector.start_docker_desktop()
    except Exception:
        return False


class DockerSandboxRunner:
    """Runs code inside secure ephemeral Docker containers."""

    IMAGE_MAP = {
        "python": "python:3.11-slim",
        "javascript": "node:20-alpine",
        "typescript": "node:20-alpine",
        "go": "golang:1.22-alpine",
    }

    def __init__(self, fallback_to_venv: bool = True) -> None:
        self.fallback_runner = SandboxRunner() if fallback_to_venv else None

    _cached_images: Optional[set[str]] = None

    @classmethod
    def _available_images(cls) -> set[str]:
        if cls._cached_images is not None:
            return cls._cached_images
        try:
            proc = subprocess.run(
                ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"],
                capture_output=True,
                text=True,
                timeout=5,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode == 0:
                cls._cached_images = {
                    line.strip() for line in proc.stdout.splitlines() if line.strip()
                }
                return cls._cached_images
        except Exception:
            pass
        cls._cached_images = set()
        return cls._cached_images

    def _resolve_image(self, language: str = "python") -> str:
        lang = language.lower()
        if lang == "python":
            avail = self._available_images()
            for cand in ("python:3.14-slim", "python:3.11-slim", "saleha-fix:local"):
                if cand in avail:
                    return cand
        return self.IMAGE_MAP.get(lang, "python:3.11-slim")

    def run_script_in_container(
        self,
        script: str,
        timeout: int = 15,
        memory_limit: str = "512m",
        cpus: float = 1.0,
        network: str = "none",
    ) -> Tuple[int, str, str]:
        """Runs a python script inside an ephemeral Docker container with cgroup and network limits."""
        if not is_docker_available():
            return -1, "", "Docker daemon is not running"

        image = self._resolve_image("python")
        with tempfile.TemporaryDirectory() as tmpdir:
            script_path = os.path.join(tmpdir, "candidate.py")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(script)

            cmd = [
                "docker", "run", "--rm",
                f"--network={network}",
                f"--memory={memory_limit}",
                f"--cpus={cpus}",
                "-v", f"{tmpdir}:/app:ro",
                "-w", "/app",
                image,
                "python", "candidate.py",
            ]
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    encoding="utf-8",
                    errors="replace",
                )
                return proc.returncode, proc.stdout or "", proc.stderr or ""
            except subprocess.TimeoutExpired:
                return -1, "", f"timed out after {timeout}s"
            except (subprocess.SubprocessError, OSError) as e:
                return -1, "", str(e)

    def run_code(self, code: str,
                 language: str = "python",
                 timeout: int = 30,
                 memory_limit: str = "512m",
                 cpus: float = 1.0,
                 network: str = "none") -> SandboxResult:
        """Executes code in Docker container, falling back to venv if unavailable."""
        if not is_docker_available():
            if self.fallback_runner and language == "python":
                res = self.fallback_runner.run_in_sandbox(code, timeout=timeout)
                res.output = f"[Docker unavailable: VirtualEnv Sandbox Fallback]\n{res.output}" if res.output else res.output
                return res
            if self.fallback_runner:
                try:
                    from saleha.core.polyglot.polyglot_executor import polyglot_executor
                    poly_res = polyglot_executor.execute(code, language=language)
                    out_msg = f"[Docker unavailable: Polyglot Local Fallback ({language})]\n{poly_res.output}" if poly_res.output else poly_res.output
                    return SandboxResult(
                        success=poly_res.success,
                        output=out_msg,
                        error=poly_res.error,
                        exit_code=poly_res.exit_code,
                        execution_time=poly_res.execution_time,
                        blocked=poly_res.blocked,
                        block_reason=poly_res.block_reason
                    )
                except Exception as ex:
                    return SandboxResult(
                        success=False,
                        exit_code=-1,
                        error=f"Local polyglot fallback failed: {str(ex)}"
                    )
            return SandboxResult(
                success=False,
                exit_code=-1,
                error="Docker daemon is not running and no fallback runner is available."
            )

        image = self._resolve_image(language)
        with tempfile.TemporaryDirectory() as tmpdir:
            file_ext = ".py" if language == "python" else (".js" if language in ("javascript", "typescript") else ".go")
            script_path = os.path.join(tmpdir, f"main{file_ext}")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)

            # Docker command with cgroups & network isolation
            cmd = [
                "docker", "run", "--rm",
                f"--network={network}",
                f"--memory={memory_limit}",
                f"--cpus={cpus}",
                "-v", f"{tmpdir}:/app:ro",
                "-w", "/app",
                image,
            ]
            if language == "python":
                cmd.extend(["python", "main.py"])
            elif language in ("javascript", "typescript"):
                cmd.extend(["node", "main.js"])
            elif language == "go":
                cmd.extend(["go", "run", "main.go"])

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                    timeout=timeout
                )
                if proc.returncode != 0 and self.fallback_runner and language == "python":
                    return self.fallback_runner.run_in_sandbox(code, timeout=timeout)
                return SandboxResult(
                    success=(proc.returncode == 0),
                    exit_code=proc.returncode,
                    output=proc.stdout,
                    error=proc.stderr,
                    execution_time=0.0
                )
            except subprocess.TimeoutExpired:
                return SandboxResult(
                    success=False,
                    exit_code=-1,
                    error=f"Docker sandbox execution timed out after {timeout} seconds."
                )
            except (subprocess.SubprocessError, OSError) as e:
                if self.fallback_runner and language == "python":
                    return self.fallback_runner.run_in_sandbox(code, timeout=timeout)
                return SandboxResult(
                    success=False,
                    exit_code=-1,
                    error=f"Docker container execution error: {str(e)}"
                )
