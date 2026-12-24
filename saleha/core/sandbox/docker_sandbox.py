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

from saleha.core.harness.sandbox_runner import SandboxResult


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

    def __init__(self, fallback_to_venv: bool = False) -> None:
        # Compatibility argument retained; unsafe host fallback is removed.
        self.fallback_runner = None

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
        if network != "none" and os.getenv("SALEHA_ALLOW_SANDBOX_NETWORK") != "1":
            return -1, "", "network access is not granted by sandbox policy"
        if not is_docker_available():
            return -1, "", "Docker daemon is not running"

        image = self._resolve_image("python")
        with tempfile.TemporaryDirectory() as tmpdir:
            script_path = os.path.join(tmpdir, "candidate.py")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(script)
            # The container runs as UID 65534. TemporaryDirectory defaults to
            # mode 0700, which prevents that UID from traversing the bind mount.
            os.chmod(tmpdir, 0o755)

            cid_file = os.path.join(tmpdir, "container.cid")
            cmd = [
                "docker", "run", "--rm",
                "--cidfile", cid_file,
                "--read-only",
                "--user", "65534:65534",
                "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges",
                "--pids-limit", "128",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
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
                # Killing the Docker CLI alone does not stop the daemon-side
                # container. Request explicit termination before returning.
                try:
                    with open(cid_file, "r", encoding="utf-8") as handle:
                        container_id = handle.read().strip()
                    if container_id:
                        try:
                            subprocess.run(
                                ["docker", "kill", container_id],
                                capture_output=True,
                                timeout=10,
                            )
                        except (subprocess.SubprocessError, OSError):
                            subprocess.run(
                                ["docker", "rm", "-f", container_id],
                                capture_output=True,
                                timeout=10,
                            )
                except (OSError, subprocess.SubprocessError):
                    pass
                return -1, "", f"timed out after {timeout}s; container termination was requested"
            except (subprocess.SubprocessError, OSError) as e:
                return -1, "", str(e)

    def run_code(
        self,
        code: str,
        language: str = "python",
        timeout: int = 30,
        memory_limit: str = "512m",
        cpus: float = 1.0,
        network: str = "none",
    ) -> SandboxResult:
        """Execute in Docker only; never downgrade to a host process."""
        if network != "none" and os.getenv("SALEHA_ALLOW_SANDBOX_NETWORK") != "1":
            return SandboxResult(
                success=False, exit_code=-1,
                error="network access is not granted by sandbox policy",
                blocked=True, block_reason="network capability not granted",
            )
        if not is_docker_available():
            return SandboxResult(
                success=False,
                exit_code=-1,
                error="Docker daemon is unavailable; host fallback is disabled.",
                blocked=True,
                block_reason="isolated Docker backend unavailable",
            )

        image = self._resolve_image(language)
        with tempfile.TemporaryDirectory() as tmpdir:
            file_ext = ".py" if language == "python" else (".js" if language in ("javascript", "typescript") else ".go")
            script_path = os.path.join(tmpdir, f"main{file_ext}")
            with open(script_path, "w", encoding="utf-8") as script_file:
                script_file.write(code)
            # Permit the configured non-root container UID to traverse the
            # read-only bind mount; the host temp directory otherwise defaults
            # to 0700 and makes every mounted source unreadable.
            os.chmod(tmpdir, 0o755)

            cmd = [
                "docker", "run", "--rm",
                f"--network={network}",
                "--read-only",
                "--user", "65534:65534",
                "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges",
                "--pids-limit", "128",
                f"--memory={memory_limit}",
                f"--cpus={cpus}",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
                "--cidfile", os.path.join(tmpdir, "container.cid"),
                "-e", "HOME=/tmp",
                "-e", "TMPDIR=/tmp",
                "-e", "PYTHONDONTWRITEBYTECODE=1",
                "-e", "GOCACHE=/tmp/gocache",
                "--mount", f"type=bind,src={tmpdir},dst=/app,readonly",
                "-w", "/tmp",
                image,
            ]
            if language == "python":
                cmd.extend(["python", f"/app/main{file_ext}"])
            elif language in ("javascript", "typescript"):
                cmd.extend(["node", f"/app/main{file_ext}"])
            elif language == "go":
                cmd.extend(["go", "run", f"/app/main{file_ext}"])
            else:
                return SandboxResult(success=False, exit_code=-1, error=f"Unsupported language: {language}")

            try:
                proc = subprocess.run(
                    cmd, capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=timeout,
                )
                return SandboxResult(
                    success=proc.returncode == 0,
                    exit_code=proc.returncode,
                    output=proc.stdout,
                    error=proc.stderr,
                    execution_time=0.0,
                )
            except subprocess.TimeoutExpired:
                cid_file = os.path.join(tmpdir, "container.cid")
                try:
                    with open(cid_file, "r", encoding="utf-8") as handle:
                        container_id = handle.read().strip()
                    if container_id:
                        try:
                            subprocess.run(["docker", "kill", container_id], capture_output=True, timeout=10)
                        except (subprocess.SubprocessError, OSError):
                            subprocess.run(["docker", "rm", "-f", container_id], capture_output=True, timeout=10)
                except (OSError, subprocess.SubprocessError):
                    pass
                return SandboxResult(
                    success=False, exit_code=-1,
                    error=f"Docker sandbox execution timed out after {timeout} seconds; container termination was requested.",
                    timed_out=True,
                )
            except (subprocess.SubprocessError, OSError) as error:
                return SandboxResult(
                    success=False, exit_code=-1,
                    error=f"Docker container execution error: {error}",
                )
