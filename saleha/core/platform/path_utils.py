"""
Saleha Core: Cross-platform Path Helpers

On Windows, os.path.relpath() raises ValueError for cross-drive paths
(C: vs D:) -- CI runners with a checkout on a different drive hit this
silently and it broke test suites. safe_relpath() falls back to an
absolute path in that case.
"""

from pathlib import Path
from typing import Optional
import os


REPO_ROOT = Path(__file__).resolve().parents[3]


def safe_relpath(path: str, start: str) -> str:
    """os.path.relpath, falling back to an absolute path on a cross-drive ValueError."""
    try:
        return os.path.relpath(path, start)
    except ValueError:
        # Different drive/mount -- a relative path is impossible; absolute is correct.
        return os.path.abspath(path)


def posix_basename(path: str) -> str:
    """basename that handles both backslash and forward-slash separators."""
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def get_saleha_home(custom_path: Optional[str] = None) -> Path:
    """
    Returns the root directory for Saleha runtime data, logs, memory, and vault.
    Priority:
    1. custom_path argument (if provided)
    2. SALEHA_HOME environment variable
    3. Source repo directory (REPO_ROOT / '.saleha') -- only when
       SALEHA_HOME_REPO_LOCAL is set
    4. User home directory (Path.home() / '.saleha')

    Rule 3 used to apply automatically whenever a pyproject.toml was found, and
    that is what put runtime state inside the git working tree. A source
    checkout is not a data directory: the directory showed up as untracked in
    `git status`, and -- worse -- state written by one test run was still there
    for the next one. Measured on this machine: `.saleha/scheduled_tasks.json`
    held four tasks left over from earlier runs, and a test that registers a task
    expecting it to be new then failed because the engine already had an
    identical (cron, goal) pair. Three `core_loop` tests failed the same way,
    reporting `?? .saleha/` as an unexpected change to a temp git repo.

    The suite already points HOME and USERPROFILE at a throwaway directory, so
    rule 4 reaches that and the repository stays clean. Repo-local layout is
    still available for anyone who wants it, behind an explicit opt-in rather
    than an accident of checkout location.
    """
    if custom_path:
        p = Path(custom_path).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    env_home = os.environ.get("SALEHA_HOME")
    if env_home:
        p = Path(env_home).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    repo_local = os.environ.get("SALEHA_HOME_REPO_LOCAL", "").strip().lower()
    if repo_local in ("1", "true", "yes", "on") and (REPO_ROOT / "pyproject.toml").is_file():
        p = (REPO_ROOT / ".saleha").resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    p = (Path.home() / ".saleha").resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_saleha_projects_dir(custom_path: Optional[str] = None) -> Path:
    """
    Returns the directory for generated / scaffolding projects.
    Priority:
    1. custom_path argument (if provided)
    2. SALEHA_PROJECTS_DIR environment variable
    3. Source repo directory (REPO_ROOT / 'saleha_projects') if pyproject.toml exists
    4. User home directory (Path.home() / 'saleha_projects')
    """
    if custom_path:
        p = Path(custom_path).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    env_dir = os.environ.get("SALEHA_PROJECTS_DIR")
    if env_dir:
        p = Path(env_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    if (REPO_ROOT / "pyproject.toml").is_file():
        p = (REPO_ROOT / "saleha_projects").resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p
    p = (Path.home() / "saleha_projects").resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p
