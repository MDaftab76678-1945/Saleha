"""Unit tests for Shadow Worktree & Execution Isolation Engine."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from saleha.core.platform.shadow_worktree import (
    ShadowPromotionResult,
    ShadowWorkspace,
    ShadowWorkspaceManager,
)


@pytest.fixture
def temp_workspace():
    """Create a temporary base workspace for testing shadow operations."""
    with tempfile.TemporaryDirectory() as tmpdir:
        base_path = Path(tmpdir)
        # Create dummy project structure
        src_dir = base_path / "src"
        src_dir.mkdir(parents=True)
        main_py = src_dir / "main.py"
        main_py.write_text("def hello():\n    return 'original'\n", encoding="utf-8")
        yield base_path


def test_shadow_workspace_creation_and_isolation(temp_workspace: Path):
    manager = ShadowWorkspaceManager(base_repo_path=temp_workspace)
    shadow = manager.create("task_isolate_1")

    assert shadow.shadow_path.exists()
    assert shadow.shadow_path != temp_workspace

    # File should exist in shadow workspace
    shadow_main = shadow.shadow_path / "src" / "main.py"
    assert shadow_main.exists()
    assert shadow_main.read_text(encoding="utf-8") == "def hello():\n    return 'original'\n"

    # Cleanup
    manager.cleanup(shadow)
    assert not shadow.shadow_path.exists()


def test_shadow_write_read_and_path_security(temp_workspace: Path):
    manager = ShadowWorkspaceManager(base_repo_path=temp_workspace)
    shadow = manager.create("task_sec_test")

    # Safe write
    manager.write_file(shadow, "src/main.py", "def hello():\n    return 'modified'\n")
    content = manager.read_file(shadow, "src/main.py")
    assert "return 'modified'" in content

    # Active workspace must remain completely untouched!
    active_main = temp_workspace / "src" / "main.py"
    assert active_main.read_text(encoding="utf-8") == "def hello():\n    return 'original'\n"

    # Directory escape attempt must be blocked
    with pytest.raises(ValueError, match="Path escape attempt"):
        manager.write_file(shadow, "../escaped.py", "malicious")

    manager.cleanup(shadow)


def test_shadow_diff_computation(temp_workspace: Path):
    manager = ShadowWorkspaceManager(base_repo_path=temp_workspace)
    shadow = manager.create("task_diff_test")

    manager.write_file(shadow, "src/main.py", "def hello():\n    return 'diff_version'\n")
    diff = manager.compute_diff(shadow)

    assert "a/src/main.py" in diff
    assert "b/src/main.py" in diff
    assert "-    return 'original'" in diff
    assert "+    return 'diff_version'" in diff

    manager.cleanup(shadow)


def test_shadow_promotion_gate_blocks_on_failed_test(temp_workspace: Path):
    manager = ShadowWorkspaceManager(base_repo_path=temp_workspace)
    shadow = manager.create("task_promo_fail")

    manager.write_file(shadow, "src/main.py", "syntax error broken python code")

    # Attempt promotion with a failing test command
    res = manager.promote(
        shadow,
        pre_validation_command=["python", "-c", "import sys; sys.exit(1)"],
    )

    assert not res.success
    assert res.test_exit_code == 1
    assert "Pre-validation verification failed" in res.error

    # Base workspace is untouched!
    active_main = temp_workspace / "src" / "main.py"
    assert active_main.read_text(encoding="utf-8") == "def hello():\n    return 'original'\n"

    manager.cleanup(shadow)


def test_shadow_promotion_gate_succeeds_on_passing_test(temp_workspace: Path):
    manager = ShadowWorkspaceManager(base_repo_path=temp_workspace)
    shadow = manager.create("task_promo_pass")

    manager.write_file(shadow, "src/main.py", "def hello():\n    return 'promoted_success'\n")

    # Promote with a passing verification command
    res = manager.promote(
        shadow,
        pre_validation_command=["python", "-c", "import sys; sys.exit(0)"],
    )

    assert res.success
    assert res.test_exit_code == 0
    assert "src/main.py" in res.promoted_files

    # Base workspace now receives verified changes
    active_main = temp_workspace / "src" / "main.py"
    assert "return 'promoted_success'" in active_main.read_text(encoding="utf-8")

    manager.cleanup(shadow)


def test_shadow_session_context_manager(temp_workspace: Path):
    manager = ShadowWorkspaceManager(base_repo_path=temp_workspace)
    shadow_path = None

    with manager.session("task_ctx_mgr") as shadow:
        shadow_path = shadow.shadow_path
        assert shadow_path.exists()
        manager.write_file(shadow, "src/test_file.py", "# ephemeral")
        assert (shadow_path / "src" / "test_file.py").exists()

    # Once context exits, shadow should be automatically cleaned up
    assert not shadow_path.exists()
