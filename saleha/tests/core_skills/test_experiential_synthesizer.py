"""Tests for Saleha Experiential Skill Synthesizer & Verification Engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from saleha.core.skills.experiential_synthesizer import (
    ExecutionTrajectory,
    ExperientialSkillSynthesizer,
    SkillValidationError,
)
from saleha.core.skills.skill_registry import registry


def test_synthesizer_rejects_failed_trajectory() -> None:
    trajectory = ExecutionTrajectory(
        task_goal="Fix failing test",
        actions=[{"tool": "file_edit", "summary": "Edited line 10"}],
        success=False,
    )
    synthesizer = ExperientialSkillSynthesizer()
    with pytest.raises(SkillValidationError, match="Cannot distill failed trajectory"):
        synthesizer.distill(trajectory)


def test_synthesizer_rejects_zero_step_trajectory() -> None:
    trajectory = ExecutionTrajectory(
        task_goal="Fix failing test",
        actions=[],
        success=True,
    )
    synthesizer = ExperientialSkillSynthesizer()
    with pytest.raises(SkillValidationError, match="Zero-step trajectory rejected"):
        synthesizer.distill(trajectory)


def test_synthesizer_rejects_non_zero_exit_code() -> None:
    trajectory = ExecutionTrajectory(
        task_goal="Compile binary",
        actions=[{"tool": "shell_exec", "summary": "cargo build"}],
        success=True,
        exit_code=1,
    )
    synthesizer = ExperientialSkillSynthesizer()
    with pytest.raises(SkillValidationError, match="Non-zero exit code"):
        synthesizer.distill(trajectory)


def test_synthesizer_rejects_broken_ast_code() -> None:
    trajectory = ExecutionTrajectory(
        task_goal="Write helper",
        actions=[{"tool": "write", "summary": "Wrote script", "code": "def broken(x: return"}],
        success=True,
        exit_code=0,
    )
    synthesizer = ExperientialSkillSynthesizer()
    with pytest.raises(SkillValidationError, match="AST validation failed"):
        synthesizer.distill(trajectory)


def test_synthesizer_distills_and_registers_valid_skill(tmp_path: Path) -> None:
    trajectory = ExecutionTrajectory(
        task_goal="Parse AST for imports",
        actions=[
            {"tool": "file_search", "summary": "Found target files"},
            {
                "tool": "file_edit",
                "summary": "Added import analyzer",
                "code": "import ast\ndef get_imports(s):\n    return [n.names[0].name for n in ast.walk(ast.parse(s)) if isinstance(n, ast.Import)]\n",
            },
        ],
        success=True,
        exit_code=0,
        residual_delta=0,
    )

    synthesizer = ExperientialSkillSynthesizer(skills_dir=tmp_path)
    skill = synthesizer.distill(trajectory, skill_name="ast_import_parser")

    assert skill.name == "ast_import_parser"
    assert "ast_import_parser" in skill.markdown_content
    assert len(skill.steps) == 2

    # Save and register into live registry
    saved_path = synthesizer.save_and_register(skill)
    assert saved_path.is_file()
    assert saved_path.exists()

    # Verify live retrieval in registry
    registered_skill = registry.find_skill("Parse AST for imports")
    assert registered_skill is not None
    res = registered_skill.execute("Parse AST for imports")
    assert res.success is True
    assert "[ExperientialSkill: ast_import_parser]" in res.output
