"""Unit and integration tests for Saleha Speculative Multi-File Composer Engine."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from typing import Generator

import pytest
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.composer.speculative_composer import (
    SpeculativeComposerEngine,
    VirtualShadowWorkspace,
)


@pytest.fixture
def temp_workspace() -> Generator[str, None, None]:
    temp_dir = tempfile.mkdtemp(prefix="saleha_composer_test_")
    # Create sample files
    main_py = os.path.join(temp_dir, "service.py")
    with open(main_py, "w", encoding="utf-8") as f:
        f.write("def calculate_tax(amount: float) -> float:\n    return amount * 0.18\n")

    caller_py = os.path.join(temp_dir, "controller.py")
    with open(caller_py, "w", encoding="utf-8") as f:
        f.write("from service import calculate_tax\n\ndef checkout(price: float) -> float:\n    return calculate_tax(price)\n")

    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_shadow_workspace_staging_and_diff(temp_workspace: str) -> None:
    ws = VirtualShadowWorkspace(temp_workspace)
    # Stage an edit
    ws.stage_file_content("service.py", "def calculate_tax(amount: float, rate: float = 0.18) -> float:\n    return amount * rate\n")
    # Stage a new file
    ws.stage_file_content("models.py", "class Order:\n    price: float\n")

    diffs = ws.generate_diffs()
    assert len(diffs) == 2

    service_diff = next(d for d in diffs if d.rel_path == "service.py")
    assert service_diff.action == "edit"
    assert service_diff.syntax_valid is True
    assert "rate: float = 0.18" in service_diff.unified_diff

    models_diff = next(d for d in diffs if d.rel_path == "models.py")
    assert models_diff.action == "create"
    assert models_diff.syntax_valid is True


def test_shadow_workspace_block_patch(temp_workspace: str) -> None:
    ws = VirtualShadowWorkspace(temp_workspace)
    ok = ws.stage_block_patch("service.py", "amount * 0.18", "amount * 0.20")
    assert ok is True
    assert "amount * 0.20" in ws.shadow_files["service.py"]

    # Invalid block patch
    bad = ws.stage_block_patch("service.py", "non_existent_code", "replacement")
    assert bad is False


def test_shadow_workspace_catches_ast_syntax_error(temp_workspace: str) -> None:
    ws = VirtualShadowWorkspace(temp_workspace)
    ws.stage_file_content("bad_syntax.py", "def broken_func(:\n    pass\n")

    diffs = ws.generate_diffs()
    assert len(diffs) == 1
    assert diffs[0].syntax_valid is False
    assert diffs[0].syntax_error is not None

    ok, errors = ws.validate_ast_all()
    assert ok is False
    assert len(errors) == 1


def test_shadow_workspace_atomic_commit_and_rollback(temp_workspace: str) -> None:
    ws = VirtualShadowWorkspace(temp_workspace)
    ws.stage_file_content("service.py", "# Modified content\n")
    ws.stage_file_content("new_module.py", "# New file content\n")

    success, backup_id = ws.commit_to_disk()
    assert success is True
    assert os.path.exists(os.path.join(temp_workspace, "new_module.py"))

    # Test rollback
    rollback_ok = ws.rollback_from_backup()
    assert rollback_ok is True
    # new_module.py should be deleted
    assert not os.path.exists(os.path.join(temp_workspace, "new_module.py"))
    # service.py should be restored
    with open(os.path.join(temp_workspace, "service.py"), "r", encoding="utf-8") as f:
        restored = f.read()
    assert "calculate_tax" in restored


def test_speculative_composer_blast_radius(temp_workspace: str) -> None:
    engine = SpeculativeComposerEngine(temp_workspace)
    blast = engine.analyze_blast_radius(
        target_files=["service.py"],
        target_symbols=["calculate_tax"],
    )
    assert blast.risk_score >= 0.0
    assert blast.scan_duration_ms >= 0.0
    assert "service.py" in blast.target_files


def test_speculative_composer_failing_verification_triggers_rollback(temp_workspace: str) -> None:
    engine = SpeculativeComposerEngine(temp_workspace)
    res = engine.execute_speculative_transaction(
        staged_patches={"service.py": "# modified\n"},
        verification_cmd="python -c \"import sys; sys.exit(1)\"",
        apply=True,
    )
    assert res.success is False
    assert res.rolled_back is True
    assert "Verification command failed" in res.error_message
    # File must be restored
    with open(os.path.join(temp_workspace, "service.py"), "r", encoding="utf-8") as f:
        content = f.read()
    assert "calculate_tax" in content


def test_dry_run_and_unverified_apply_do_not_claim_verification(temp_workspace: str) -> None:
    engine = SpeculativeComposerEngine(temp_workspace)
    dry = engine.execute_speculative_transaction(
        staged_patches={"service.py": "x = 1\n"},
        verification_cmd="python -c \"import sys; sys.exit(1)\"",
        apply=False,
    )
    assert dry.success is True
    assert dry.applied_to_disk is False
    assert dry.verification_passed is None
    assert dry.verification_ran is False

    applied = engine.execute_speculative_transaction(
        staged_patches={
            "service.py": "def calculate_tax(amount: float) -> float:\n    return amount * 0.2\n"
        },
        apply=True,
    )
    assert applied.applied_to_disk is True
    assert applied.verification_passed is None
    assert applied.verification_ran is False
    assert "not run" in applied.verification_output.lower() or "No verification" in applied.verification_output


def test_cli_compose_json(temp_workspace: str) -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["compose", "-s", "calculate_tax", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "target_symbols" in data
    assert "blast_radius" in data
    assert data["target_symbols"] == ["calculate_tax"]
