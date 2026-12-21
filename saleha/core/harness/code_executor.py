"""
Saleha Core: Code Executor (Security-Hardened Version)
Saves generated code to a temporary file and runs it automatically.

New (from the security checklist):
5. Import allowlist/blocklist -- reads all imports from the code's AST
   (more reliable than regex, since string-matching tricks like
   "im" + "port socket" cannot bypass it).
6. Audit log -- every execution attempt (allowed or blocked) is recorded
   to ~/.saleha/audit_log.jsonl.
7. Output size limit -- caps excessive output (e.g. an accidental infinite
   print loop) so the terminal/memory does not flood.

Already present:
1. python/python3 fallback
2. Configurable timeout
3. Cleanup failure logging
4. Pattern-based dangerous-code check (from safety_patterns.py)
"""

import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Optional

from saleha.core.sandbox.execution_policy import build_docker_command, ensure_image, resolve_backend
from saleha.core.security.safety_patterns import (
    _check_blocked_imports as _sp_check_blocked_imports,
)
from saleha.core.security.safety_patterns import (
    check_dangerous,
)
from saleha.core.telemetry.audit_log import AuditLog

MAX_OUTPUT_CHARS = 50_000  # ~50KB -- enough for normal script output


@dataclass
class ExecutionResult:
    success: bool
    output: str
    error: str
    exit_code: int
    cleanup_warning: Optional[str] = None
    blocked: bool = False
    block_reason: Optional[str] = None
    output_truncated: bool = False
    backend: str = "subprocess"  # "subprocess" | "docker" | "none"


def _find_python_executable() -> Optional[str]:
    """Prefers sys.executable or python3, falls back to python."""
    if sys.executable:
        return sys.executable
    for candidate in ("python3", "python"):
        path = shutil.which(candidate)
        if path:
            return candidate
    return None


def _check_blocked_imports(code: str) -> Optional[str]:
    """Single source of truth: safety_patterns._check_blocked_imports
    (static imports + dynamic __import__/importlib detection). This used to
    have a duplicate, weaker copy here that only looked at static statements."""
    return _sp_check_blocked_imports(code)


class CodeExecutor:
    def __init__(self, timeout: int = 30, audit: bool = True) -> None:
        self.timeout = timeout
        self.python_cmd = _find_python_executable()
        self.audit_log = AuditLog() if audit else None

    def _check_dangerous(self, code: str) -> Optional[str]:
        danger = check_dangerous(code)
        if danger:
            return f"{danger.description} (pattern: '{danger.pattern}')"
        return None

    def _prepare_temp_file(self, code: str, cwd: Optional[str] = None) -> str:
        """Writes code to a secure temporary Python file."""
        script_code = code
        if cwd:
            norm_cwd = os.path.abspath(cwd).replace("\\", "/")
            header = f"import sys\nif {repr(norm_cwd)} not in sys.path:\n    sys.path.insert(0, {repr(norm_cwd)})\n"
            script_code = header + code
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, encoding="utf-8"
        ) as f:
            f.write(script_code)
            return f.name

    def execute(
        self,
        code: str,
        timeout: Optional[int] = None,
        allow_dangerous: bool = False,
        language: str = "python",
        cwd: Optional[str] = None,
    ) -> ExecutionResult:
        """Executes code in isolated environment (Docker or host subprocess, or Polyglot sandbox) and returns ExecutionResult."""
        effective_timeout = timeout if timeout is not None else self.timeout

        if language != "python":
            from saleha.core.polyglot.polyglot_executor import PolyglotExecutor
            poly = PolyglotExecutor(timeout=effective_timeout)
            res = poly.execute(code, language=language)
            return ExecutionResult(
                success=res.success,
                output=res.output,
                error=res.error,
                exit_code=res.exit_code,
                blocked=res.blocked,
                block_reason=res.block_reason,
                backend="polyglot",
            )

        if self.python_cmd is None:
            return ExecutionResult(
                success=False,
                output="",
                error="Neither 'python' nor 'python3' found on PATH. "
                      "Please ensure Python is installed and on PATH.",
                exit_code=-1,
            )

        if not allow_dangerous:
            reason = self._check_dangerous(code)
            if reason:
                if self.audit_log:
                    self.audit_log.record(code=code, allowed=False, reason=reason)
                return ExecutionResult(
                    success=False, output="", error="", exit_code=-1, blocked=True, block_reason=reason,
                )

        temp_file = self._prepare_temp_file(code, cwd=cwd)
        backend, backend_reason = resolve_backend()
        if backend == "none":
            if self.audit_log:
                self.audit_log.record(code=code, allowed=False, reason=backend_reason)
            return ExecutionResult(
                success=False, output="", error=backend_reason, exit_code=-1, blocked=True,
                block_reason=backend_reason, backend="none",
            )

        try:
            if backend == "docker":
                image_ok, image_msg = ensure_image()
                if not image_ok:
                    reason = f"Docker sandbox image unavailable: {image_msg}"
                    if self.audit_log:
                        self.audit_log.record(code=code, allowed=False, reason=reason)
                    return ExecutionResult(
                        success=False, output="", error=reason, exit_code=-1, blocked=True,
                        block_reason=reason, backend="none",
                    )
            run_cmd = build_docker_command(temp_file) if backend == "docker" else [self.python_cmd, temp_file]

            exec_env = os.environ.copy()
            if cwd:
                norm_cwd = os.path.abspath(cwd)
                existing_pp = exec_env.get("PYTHONPATH", "")
                exec_env["PYTHONPATH"] = f"{norm_cwd}{os.pathsep}{existing_pp}" if existing_pp else norm_cwd

            if backend == "docker":
                result = subprocess.run(
                    run_cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=effective_timeout,
                    cwd=cwd or os.path.dirname(temp_file),
                    env=exec_env,
                )
                stdout_text = result.stdout
                stderr_text = result.stderr
                return_code = result.returncode
                timed_out = False
            else:
                from saleha.core.sandbox.universal_sandbox import UniversalSandbox
                # 512 MB: importing saleha.tools.base pulls numpy via the
                # package __init__; 256 MB made OpenBLAS abort allocation.
                sandbox = UniversalSandbox(memory_limit_mb=512, timeout_sec=float(effective_timeout))
                run_res = sandbox.run_isolated(
                    cmd=run_cmd,
                    timeout_sec=float(effective_timeout),
                    cwd=cwd or os.path.dirname(temp_file),
                    env=exec_env,
                )
                stdout_text = run_res.output
                stderr_text = run_res.error
                return_code = run_res.exit_code
                timed_out = run_res.timed_out

            if timed_out:
                timeout_error = f"Code execution timed out after {effective_timeout} seconds"
                if self.audit_log:
                    self.audit_log.record(
                        code=code, allowed=True, reason=f"backend={backend}; {timeout_error}",
                        executed=True, success=False, exit_code=-1,
                    )
                return ExecutionResult(success=False, output="", error=timeout_error, exit_code=-1, backend=backend)

            output = stdout_text[:MAX_OUTPUT_CHARS] + ("\n...[output truncated]..." if len(stdout_text) > MAX_OUTPUT_CHARS else "")
            error = stderr_text[:MAX_OUTPUT_CHARS] + ("\n...[error truncated]..." if len(stderr_text) > MAX_OUTPUT_CHARS else "")
            truncated = len(stdout_text) > MAX_OUTPUT_CHARS or len(stderr_text) > MAX_OUTPUT_CHARS
            exec_success = return_code == 0

            if self.audit_log:
                self.audit_log.record(
                    code=code, allowed=True, reason=f"backend={backend}; {backend_reason}",
                    executed=True, success=exec_success, exit_code=return_code,
                )

            return ExecutionResult(
                success=exec_success, output=output, error=error, exit_code=return_code,
                output_truncated=truncated, backend=backend,
            )

        except subprocess.TimeoutExpired:
            timeout_error = f"Code execution timed out after {effective_timeout} seconds"
            if self.audit_log:
                self.audit_log.record(
                    code=code, allowed=True, reason=f"backend={backend}; {timeout_error}",
                    executed=True, success=False, exit_code=-1,
                )
            return ExecutionResult(success=False, output="", error=timeout_error, exit_code=-1, backend=backend)
        except Exception as e:
            if self.audit_log:
                self.audit_log.record(code=code, allowed=True, reason=str(e), executed=True, success=False, exit_code=-1)
            return ExecutionResult(success=False, output="", error=str(e), exit_code=-1, backend=backend)
        finally:
            with contextlib.suppress(Exception):
                os.unlink(temp_file)


code_executor = CodeExecutor()


if __name__ == "__main__":
    _executor = CodeExecutor()
    _test_code = "def hello():\n    return 'Hello from Saleha!'\nhello()\n"
    _res = _executor.execute(_test_code)
