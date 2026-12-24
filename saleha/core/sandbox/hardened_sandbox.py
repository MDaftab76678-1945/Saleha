"""
Saleha Core: Hardened Isolated Sandbox Engine

Provides multi-tier code isolation for executing untrusted scripts safely:
1. Docker Container Sandbox (cgroups, memory limit, network disabled, read-only root)
2. Ephemeral Process Sandbox (timeout killing, resource governance, temp isolation)
3. VirtualEnv sandbox fallback with guaranteed auto-cleanup.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from typing import Optional

from saleha.core.sandbox.docker_sandbox import DockerSandboxRunner, is_docker_available
from saleha.core.sandbox.execution_policy import get_sandbox_mode


@dataclass
class SandboxResourceUsage:
    duration_seconds: float
    peak_memory_mb: float = 0.0
    timed_out: bool = False
    exit_code: int = 0


@dataclass
class HardenedExecutionResult:
    success: bool
    output: str
    error: str = ""
    sandbox_tier: str = "process"  # "docker" | "process" | "virtualenv"
    resource_usage: Optional[SandboxResourceUsage] = None


class HardenedSandboxEngine:
    """Multi-tier security sandbox for running arbitrary code safely."""

    def __init__(self, prefer_docker: bool = True) -> None:
        self.prefer_docker = prefer_docker
        self.docker_runner: Optional[DockerSandboxRunner] = (
            DockerSandboxRunner() if prefer_docker else None
        )

    def execute_code(
        self,
        code: str,
        language: str = "python",
        timeout: int = 15,
        memory_limit: str = "256m",
        allow_network: bool = False,
    ) -> HardenedExecutionResult:
        """Execute in Docker, or in trusted-local mode only; never downgrade silently."""
        mode = get_sandbox_mode()
        if self.prefer_docker and is_docker_available():
            if self.docker_runner is None:
                self.docker_runner = DockerSandboxRunner()
            net = "bridge" if allow_network else "none"
            start_t = time.time()
            res = self.docker_runner.run_code(
                code=code,
                language=language,
                timeout=timeout,
                memory_limit=memory_limit,
                network=net,
            )
            elapsed = time.time() - start_t
            if not res.success:
                return HardenedExecutionResult(
                    success=False,
                    output=res.output or "",
                    error=res.error or "Docker execution failed; host fallback is disabled.",
                    sandbox_tier="docker",
                    resource_usage=SandboxResourceUsage(
                        duration_seconds=round(elapsed, 3),
                        exit_code=res.exit_code,
                        timed_out=res.timed_out,
                    ),
                )
            return HardenedExecutionResult(
                success=True,
                output=res.output or "",
                error=res.error or "",
                sandbox_tier="docker",
                resource_usage=SandboxResourceUsage(
                    duration_seconds=round(elapsed, 3),
                    exit_code=res.exit_code,
                    timed_out=res.timed_out,
                ),
            )

        if mode != "local":
            return HardenedExecutionResult(
                success=False,
                output="",
                error="Docker isolation is unavailable; host fallback is disabled. Set SALEHA_SANDBOX=local only for trusted development code.",
                sandbox_tier="none",
            )
        return self._execute_process_sandbox(code, language=language, timeout=timeout)
    def _execute_process_sandbox(
        self,
        code: str,
        language: str = "python",
        timeout: int = 15,
    ) -> HardenedExecutionResult:
        """Executes code in an isolated subprocess with hardware limits and secret sanitization."""
        from saleha.core.sandbox.universal_sandbox import UniversalSandbox

        temp_dir = tempfile.mkdtemp(prefix="saleha_sandbox_")
        ext = ".py" if language == "python" else (".js" if language in ("js", "javascript") else ".txt")
        script_path = os.path.join(temp_dir, f"sandbox_script{ext}")

        start_t = time.time()
        try:
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)

            sandbox = UniversalSandbox(memory_limit_mb=128, timeout_sec=float(timeout))
            if language == "python":
                run_res = sandbox.run_isolated_python_snippet(
                    code=code,
                    timeout_sec=float(timeout),
                    cwd=temp_dir,
                )
            else:
                cmd = ["node", script_path]
                run_res = sandbox.run_isolated(
                    cmd=cmd,
                    timeout_sec=float(timeout),
                    cwd=temp_dir,
                )

            elapsed = round(time.time() - start_t, 3)
            peak_mb = round(run_res.peak_memory_bytes / (1024 * 1024), 2)

            return HardenedExecutionResult(
                success=run_res.passed,
                output=run_res.output,
                error=run_res.error,
                sandbox_tier="process",
                resource_usage=SandboxResourceUsage(
                    duration_seconds=elapsed,
                    peak_memory_mb=peak_mb,
                    exit_code=run_res.exit_code,
                    timed_out=run_res.timed_out,
                ),
            )

        except Exception as e:
            elapsed = round(time.time() - start_t, 3)
            return HardenedExecutionResult(
                success=False,
                output="",
                error=f"Sandbox process execution error: {e}",
                sandbox_tier="process",
                resource_usage=SandboxResourceUsage(
                    duration_seconds=elapsed,
                    exit_code=-1,
                    timed_out=False,
                ),
            )
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


# Global instance
hardened_sandbox = HardenedSandboxEngine()

