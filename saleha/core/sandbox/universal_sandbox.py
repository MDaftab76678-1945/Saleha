"""
Saleha Core: Universal Multi-Platform Hardware Sandbox & Process Isolation.

Provides an OS-agnostic, hardware-enforced process jail:
- On Windows: Uses Win32 Job Objects (ctypes) with hard RAM limits, process
  tree containment (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE), and kill_tree fallback.
- On POSIX: Uses Linux/macOS resource limits (rlimits) for virtual memory (RLIMIT_AS),
  CPU time, process count, file sizes, and session process group termination.
- Ambient secret sanitization: Strips API keys, cloud tokens, passwords, and private
  keys before child processes spawn.
- Guaranteed timeout termination: Zero surviving zombie/orphan processes.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Set

from saleha.core.sandbox.bounded_run import kill_tree
from saleha.core.sandbox.execution_policy import get_sandbox_mode
from saleha.core.sandbox.environment_sanitizer import sanitize_environment
from saleha.core.sandbox.windows_job_sandbox import (
    IS_WINDOWS,
    SandboxRunResult,
    WindowsJobSandbox,
)

try:
    # Typed as Any so a type checker running on Windows (where typeshed has no
    # RLIMIT_* attributes for the POSIX resource module) does not report static errors.
    import resource as _imported_resource

    posix_resource: Any = _imported_resource
    _HAS_POSIX_RESOURCE: bool = True
except ImportError:  # pragma: no cover - platform dependent
    posix_resource = None
    _HAS_POSIX_RESOURCE = False


class UniversalSandbox:
    """
    Universal multi-platform sandbox engine providing hardware-enforced
    resource ceilings, tree-wide timeout termination, and credential sanitization.
    """

    def __init__(
        self,
        memory_limit_mb: int = 128,
        timeout_sec: float = 5.0,
        allow_env_vars: Optional[Set[str]] = None,
    ) -> None:
        self.memory_limit_mb = memory_limit_mb
        self.timeout_sec = timeout_sec
        self.allow_env_vars = allow_env_vars
        self._windows_sandbox = (
            WindowsJobSandbox(
                memory_limit_mb=memory_limit_mb,
                timeout_ms=int(timeout_sec * 1000.0),
            )
            if IS_WINDOWS
            else None
        )

    @staticmethod
    def _host_execution_denied() -> SandboxRunResult:
        return SandboxRunResult(
            passed=False, output="",
            error="host process execution is disabled; set SALEHA_SANDBOX=local only for trusted development code",
            exit_code=-1, execution_time_ms=0.0,
            memory_limit_hit=False, timed_out=False, peak_memory_bytes=0,
        )

    @property
    def platform_backend(self) -> str:
        """Identifies the active isolation backend."""
        if IS_WINDOWS:
            return "win32_job"
        if _HAS_POSIX_RESOURCE and hasattr(os, "fork"):
            return "posix_rlimits"
        return "posix_bounded"

    def run_isolated_python_snippet(
        self,
        code: str,
        timeout_sec: Optional[float] = None,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        memory_limit_mb: Optional[int] = None,
    ) -> SandboxRunResult:
        """Executes a Python code string in an isolated ephemeral sandbox."""
        effective_timeout = timeout_sec or self.timeout_sec
        if get_sandbox_mode() != "local":
            return self._host_execution_denied()

        if IS_WINDOWS and self._windows_sandbox:
            if memory_limit_mb and memory_limit_mb != self.memory_limit_mb:
                sb = WindowsJobSandbox(
                    memory_limit_mb=memory_limit_mb,
                    timeout_ms=int(effective_timeout * 1000.0),
                )
                return sb.run_isolated_python_snippet(
                    code=code,
                    timeout_sec=effective_timeout,
                    cwd=cwd,
                    env=env,
                )
            return self._windows_sandbox.run_isolated_python_snippet(
                code=code,
                timeout_sec=effective_timeout,
                cwd=cwd,
                env=env,
            )

        # POSIX path
        with tempfile.TemporaryDirectory(prefix="saleha_jail_") as temp_dir:
            work_dir = cwd or temp_dir
            script_path = os.path.join(temp_dir, "jailed_snippet.py")
            with open(script_path, "w", encoding="utf-8") as f:
                f.write(code)

            return self.run_isolated(
                cmd=[sys.executable, "-I", "-B", script_path],
                timeout_sec=effective_timeout,
                cwd=work_dir,
                env=env,
                memory_limit_mb=memory_limit_mb or self.memory_limit_mb,
            )

    def run_isolated(
        self,
        cmd: List[str],
        timeout_sec: Optional[float] = None,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        memory_limit_mb: Optional[int] = None,
    ) -> SandboxRunResult:
        """Executes an arbitrary command in the platform-hardened sandbox."""
        effective_timeout = timeout_sec or self.timeout_sec
        effective_mem = memory_limit_mb or self.memory_limit_mb
        if get_sandbox_mode() != "local":
            return self._host_execution_denied()

        if IS_WINDOWS:
            sb = (
                WindowsJobSandbox(
                    memory_limit_mb=effective_mem,
                    timeout_ms=int(effective_timeout * 1000.0),
                )
                if (effective_mem != self.memory_limit_mb or not self._windows_sandbox)
                else self._windows_sandbox
            )
            return sb.run_isolated(
                cmd=cmd,
                timeout_sec=effective_timeout,
                cwd=cwd,
                env=env,
            )

        # POSIX execution
        start_time = time.perf_counter()
        child_env = sanitize_environment(
            base_env=env,
            allow_vars=self.allow_env_vars,
        )

        max_mem_bytes = effective_mem * 1024 * 1024
        max_cpu_sec = max(1, int(effective_timeout))

        def _set_posix_rlimits() -> None:
            if _HAS_POSIX_RESOURCE and posix_resource is not None:
                with contextlib.suppress(Exception):
                    posix_resource.setrlimit(
                        posix_resource.RLIMIT_AS, (max_mem_bytes, max_mem_bytes)
                    )
                with contextlib.suppress(Exception):
                    posix_resource.setrlimit(
                        posix_resource.RLIMIT_CPU, (max_cpu_sec, max_cpu_sec)
                    )
                with contextlib.suppress(Exception):
                    posix_resource.setrlimit(
                        posix_resource.RLIMIT_NPROC, (32, 32)
                    )
                with contextlib.suppress(Exception):
                    posix_resource.setrlimit(
                        posix_resource.RLIMIT_CORE, (0, 0)
                    )
                with contextlib.suppress(Exception):
                    posix_resource.setrlimit(
                        posix_resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024)
                    )

        try:
            extra_kwargs: Dict[str, Any] = {"start_new_session": True}
            if _HAS_POSIX_RESOURCE and hasattr(os, "fork"):
                extra_kwargs["preexec_fn"] = _set_posix_rlimits

            proc = subprocess.Popen(
                cmd,
                cwd=cwd,
                env=child_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                **extra_kwargs,
            )

            try:
                stdout, stderr = proc.communicate(timeout=effective_timeout)
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0

                memory_limit_hit = (
                    "MemoryError" in stderr
                    or "out of memory" in stderr.lower()
                    or proc.returncode in (-9, 137)  # SIGKILL by kernel OOM
                )

                passed = (proc.returncode == 0) and not memory_limit_hit

                return SandboxRunResult(
                    passed=passed,
                    output=stdout.strip(),
                    error=stderr.strip(),
                    exit_code=proc.returncode,
                    execution_time_ms=elapsed_ms,
                    memory_limit_hit=memory_limit_hit,
                    timed_out=False,
                    peak_memory_bytes=0,
                )
            except subprocess.TimeoutExpired:
                kill_tree(proc)
                with contextlib.suppress(Exception):
                    proc.communicate(timeout=1.0)
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0
                return SandboxRunResult(
                    passed=False,
                    output="",
                    error="[CRITICAL_TIMEOUT] Execution timed out: exceeded hardware time limit (Infinite Loop Killed).",
                    exit_code=-1,
                    execution_time_ms=elapsed_ms,
                    memory_limit_hit=False,
                    timed_out=True,
                    peak_memory_bytes=0,
                )

        except Exception as e:
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            return SandboxRunResult(
                passed=False,
                output="",
                error=f"Process launch error: {e}",
                exit_code=-1,
                execution_time_ms=elapsed_ms,
            )


# Global singleton helper
universal_sandbox = UniversalSandbox()
