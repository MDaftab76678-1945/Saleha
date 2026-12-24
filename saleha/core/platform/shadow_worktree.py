"""
Saleha Core: Shadow Worktree & Execution Isolation Engine (2026 Frontier Standard)

Inspired by Cursor Shadow Workspace and Devin containerized worktrees:
Provides complete execution isolation for autonomous coding agents by spawning
ephemeral shadow Git worktrees or isolated sandboxes. Exploratory edits, builds,
and test runs happen completely isolated from the user's active working copy.
Only verified changes (exit_code == 0, zero residual delta) are promoted back.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple


@dataclass
class ShadowWorkspace:
    """Represents an isolated shadow workspace environment."""
    shadow_id: str
    shadow_path: Path
    base_repo_path: Path
    branch_name: str = ""
    is_git_worktree: bool = False
    created_at: float = field(default_factory=time.time)
    modified_files: List[str] = field(default_factory=list)


@dataclass
class ShadowPromotionResult:
    """Result of promoting shadow changes back to the active repository."""
    success: bool
    promoted_files: List[str] = field(default_factory=list)
    diff_text: str = ""
    test_exit_code: Optional[int] = None
    error: str = ""


class ShadowWorkspaceManager:
    """
    Manages isolated execution environments for autonomous agent tasks.
    
    Prevents background agent processes from polluting or corrupting
    the human developer's active workspace, locking files, or breaking
    active compilation states.
    """

    def __init__(self, base_repo_path: Optional[Path | str] = None):
        self.base_repo_path = Path(base_repo_path or os.getcwd()).resolve()
        self.shadow_root = self.base_repo_path / ".saleha" / "shadow_worktrees"
        self._active_shadows: Dict[str, ShadowWorkspace] = {}
        self.git_bin = shutil.which("git") or "git"

    def _is_git_repo(self) -> bool:
        """Check if base path is inside a working git repository."""
        try:
            res = subprocess.run(
                [self.git_bin, "rev-parse", "--is-inside-work-tree"],
                cwd=str(self.base_repo_path),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=10,
            )
            return res.returncode == 0 and res.stdout.strip() == "true"
        except (subprocess.SubprocessError, OSError):
            return False

    def create(self, task_id: str, base_ref: str = "HEAD") -> ShadowWorkspace:
        """
        Create a new ephemeral shadow execution workspace for a task.
        
        Attempts to use `git worktree` for fast, lightweight O(1) disk linkage.
        Falls back to isolated directory copy if not in a git repo.
        """
        clean_task_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in task_id)
        shadow_dir = self.shadow_root / clean_task_id
        branch_name = f"saleha/shadow/{clean_task_id}"

        # If previous dirty shadow exists for this task, clean it up first
        if shadow_dir.exists():
            self._force_remove_directory(shadow_dir)

        self.shadow_root.mkdir(parents=True, exist_ok=True)

        is_git = self._is_git_repo()
        is_worktree = False

        if is_git:
            # Try creating git worktree
            try:
                # First delete branch if it already exists from a dead session
                subprocess.run(
                    [self.git_bin, "branch", "-D", branch_name],
                    cwd=str(self.base_repo_path),
                    capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                    check=False,
                    timeout=15,
                )
                cmd = [self.git_bin, "worktree", "add", "-B", branch_name, str(shadow_dir), base_ref]
                res = subprocess.run(
                    cmd,
                    cwd=str(self.base_repo_path),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                    timeout=30,
                )
                if res.returncode == 0 and shadow_dir.is_dir():
                    is_worktree = True
            except (subprocess.SubprocessError, OSError):
                is_worktree = False

        if not is_worktree:
            # Fallback to copy sandbox
            shadow_dir.mkdir(parents=True, exist_ok=True)
            self._populate_shadow_copy(self.base_repo_path, shadow_dir)

        workspace = ShadowWorkspace(
            shadow_id=clean_task_id,
            shadow_path=shadow_dir,
            base_repo_path=self.base_repo_path,
            branch_name=branch_name if is_worktree else "",
            is_git_worktree=is_worktree,
        )
        self._active_shadows[clean_task_id] = workspace
        return workspace

    def _populate_shadow_copy(self, src: Path, dst: Path) -> None:
        """Populate isolated shadow directory without copying large caches."""
        ignore_names = {
            ".git", ".saleha", ".venv", ".venv_train", "node_modules",
            "__pycache__", ".pytest_cache", ".turbo", "dist", "build",
            ".next", ".astro"
        }
        for item in src.iterdir():
            if item.name in ignore_names:
                continue
            dest_item = dst / item.name
            try:
                if item.is_dir():
                    shutil.copytree(
                        str(item),
                        str(dest_item),
                        ignore=shutil.ignore_patterns(
                            "__pycache__", "*.pyc", "*.pyo", ".pytest_cache",
                            "node_modules", ".git"
                        ),
                        dirs_exist_ok=True,
                    )
                elif item.is_file():
                    shutil.copy2(str(item), str(dest_item))
            except OSError:
                pass

    def run_command(
        self,
        shadow: ShadowWorkspace,
        command: List[str] | str,
        env: Optional[Dict[str, str]] = None,
        timeout_seconds: int = 120,
    ) -> Tuple[int, str, str]:
        """Execute a shell command within the shadow workspace root."""
        exec_env = os.environ.copy()
        if env:
            exec_env.update(env)
        exec_env["PYTHONIOENCODING"] = "utf-8"

        shell_mode = isinstance(command, str)
        try:
            res = subprocess.run(
                command,
                cwd=str(shadow.shadow_path),
                env=exec_env,
                shell=shell_mode,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=timeout_seconds,
            )
            return res.returncode, res.stdout, res.stderr
        except subprocess.TimeoutExpired:
            return 124, "", f"Command timed out after {timeout_seconds} seconds"
        except (subprocess.SubprocessError, OSError) as e:
            return 1, "", str(e)

    def write_file(self, shadow: ShadowWorkspace, relative_path: str, content: str) -> Path:
        """Write a code modification into the shadow workspace without affecting active files."""
        target = (shadow.shadow_path / relative_path).resolve()
        # Prevent escaping shadow root
        if not target.is_relative_to(shadow.shadow_path):
            raise ValueError(f"Path escape attempt: {relative_path} outside {shadow.shadow_path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        rel_str = Path(relative_path).as_posix()
        if rel_str not in shadow.modified_files:
            shadow.modified_files.append(rel_str)
        return target

    def read_file(self, shadow: ShadowWorkspace, relative_path: str) -> str:
        """Read a file from the shadow workspace."""
        target = (shadow.shadow_path / relative_path).resolve()
        if not target.is_relative_to(shadow.shadow_path):
            raise ValueError(f"Path escape attempt: {relative_path} outside {shadow.shadow_path}")
        if not target.exists():
            raise FileNotFoundError(f"File not found in shadow workspace: {relative_path}")
        return target.read_text(encoding="utf-8", errors="replace")

    def compute_diff(self, shadow: ShadowWorkspace) -> str:
        """Compute the unified diff between the shadow workspace and base repository."""
        if shadow.is_git_worktree:
            try:
                res = subprocess.run(
                    [self.git_bin, "diff", "HEAD"],
                    cwd=str(shadow.shadow_path),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                    timeout=30,
                )
                if res.returncode == 0 and res.stdout.strip():
                    return res.stdout
            except (subprocess.SubprocessError, OSError):
                pass

        # Fallback diff calculation for modified files
        import difflib
        diff_lines = []
        for rel_file in shadow.modified_files:
            shadow_file = shadow.shadow_path / rel_file
            base_file = shadow.base_repo_path / rel_file
            base_content = base_file.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True) if base_file.exists() else []
            shadow_content = shadow_file.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True) if shadow_file.exists() else []
            d = difflib.unified_diff(
                base_content, shadow_content,
                fromfile=f"a/{rel_file}",
                tofile=f"b/{rel_file}"
            )
            diff_lines.extend(d)
        return "".join(diff_lines)

    def promote(
        self,
        shadow: ShadowWorkspace,
        files: Optional[List[str]] = None,
        pre_validation_command: Optional[List[str] | str] = None,
    ) -> ShadowPromotionResult:
        """
        Promote verified modifications from the shadow workspace to the active workspace.
        
        Mandatory Verification Gate: If pre_validation_command is supplied, it MUST exit 0
        inside the shadow sandbox before any file is copied to the active workspace.
        """
        # Execute physical verification gate inside the shadow workspace
        if pre_validation_command:
            exit_code, stdout, stderr = self.run_command(shadow, pre_validation_command)
            if exit_code != 0:
                return ShadowPromotionResult(
                    success=False,
                    test_exit_code=exit_code,
                    error=f"Promotion aborted: Pre-validation verification failed with exit code {exit_code}.\nStderr: {stderr}\nStdout: {stdout}",
                )

        target_files = files or shadow.modified_files
        if not target_files:
            return ShadowPromotionResult(success=True, promoted_files=[], diff_text="")

        promoted: List[str] = []
        diff_text = self.compute_diff(shadow)

        for rel_file in target_files:
            src = shadow.shadow_path / rel_file
            dst = shadow.base_repo_path / rel_file
            if src.exists() and src.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(src), str(dst))
                promoted.append(rel_file)

        return ShadowPromotionResult(
            success=True,
            promoted_files=promoted,
            diff_text=diff_text,
            test_exit_code=0 if pre_validation_command else None,
        )

    def cleanup(self, shadow: ShadowWorkspace) -> bool:
        """Clean up the shadow worktree or directory and delete ephemeral branches."""
        success = True
        if shadow.is_git_worktree:
            try:
                subprocess.run(
                    [self.git_bin, "worktree", "remove", "--force", str(shadow.shadow_path)],
                    cwd=str(self.base_repo_path),
                    capture_output=True,
                    text=True, encoding="utf-8", errors="replace",
                    check=False,
                    timeout=30,
                )
                if shadow.branch_name:
                    subprocess.run(
                        [self.git_bin, "branch", "-D", shadow.branch_name],
                        cwd=str(self.base_repo_path),
                        capture_output=True,
                        text=True, encoding="utf-8", errors="replace",
                        check=False,
                        timeout=15,
                    )
            except (subprocess.SubprocessError, OSError):
                success = False

        if shadow.shadow_path.exists():
            self._force_remove_directory(shadow.shadow_path)

        self._active_shadows.pop(shadow.shadow_id, None)
        return success

    def _force_remove_directory(self, path: Path) -> None:
        """Force delete directory on Windows handling read-only git lock attributes."""
        def handle_remove_readonly(func, target_path, *args):
            import stat
            with contextlib.suppress(Exception):
                os.chmod(target_path, stat.S_IWRITE)
                func(target_path)

        for _ in range(3):
            try:
                if path.exists():
                    if sys.version_info >= (3, 12):
                        shutil.rmtree(str(path), onexc=handle_remove_readonly)
                    else:
                        shutil.rmtree(str(path), onerror=handle_remove_readonly)
                break
            except OSError:
                time.sleep(0.1)

    @contextlib.contextmanager
    def session(
        self,
        task_id: str,
        base_ref: str = "HEAD",
        auto_cleanup: bool = True,
    ) -> Generator[ShadowWorkspace, None, None]:
        """Context manager guaranteeing safe lifecycle isolation and cleanup."""
        shadow = self.create(task_id, base_ref=base_ref)
        try:
            yield shadow
        finally:
            if auto_cleanup:
                self.cleanup(shadow)


# Global singleton
shadow_manager = ShadowWorkspaceManager()
