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
    3. Source repo directory (REPO_ROOT / '.saleha') if pyproject.toml exists
    4. User home directory (Path.home() / '.saleha')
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
    if (REPO_ROOT / "pyproject.toml").is_file():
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
