"""Real-repository ground-truth tests for the 6 production engineering tools."""

from __future__ import annotations

import json
from pathlib import Path

from saleha.core.skills.engineering_tools import register_engineering_tools
from saleha.core.skills.tool_calling import ToolRegistry

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_repo_impact_and_dependency_audit_on_real_saleha_packages() -> None:
    reg = ToolRegistry()
    names = register_engineering_tools(reg)
    assert len(names) == 6

    impact = json.loads(
        reg.execute(
            "repo_impact_analysis",
            target_file="saleha/core/aiep/contracts.py",
            repo_root=str(REPO_ROOT),
        ).output
    )
    assert impact["ok"] is True
    assert impact["importers_count"] >= 2
    assert any("saleha/core/aiep/platform.py" in p for p in impact["importers"])

    dep = json.loads(
        reg.execute(
            "dependency_audit",
            package_dir="saleha/core/aiep",
            repo_root=str(REPO_ROOT),
        ).output
    )
    assert dep["ok"] is True
    assert dep["posix_only_imports"] == []
    assert dep["import_cycles"] == []

    diag = json.loads(
        reg.execute("codebase_diagnostics", path="saleha/core/aiep").output
    )
    assert diag["ok"] is True
    assert diag["issue_count"] == 0

    blame = json.loads(
        reg.execute("git_blame_range", file_path="saleha/core/aft/aor_live_bridge.py", start_line=1, end_line=10).output
    )
    assert blame["ok"] is True
    assert len(blame["commits"]) >= 1

    dead = json.loads(
        reg.execute("dead_symbol_finder", package_dir="saleha/core/aiep").output
    )
    assert dead["ok"] is True
    assert dead["symbols_checked"] >= 10


def test_atomic_patch_and_test_rolls_back_on_broken_edit_and_keeps_good_edit(tmp_path: Path) -> None:
    reg = ToolRegistry()
    register_engineering_tools(reg)

    mod = tmp_path / "calc.py"
    tst = tmp_path / "test_calc.py"
    mod.write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    tst.write_text("from calc import add\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n", encoding="utf-8")

    # Broken edit must automatically roll back exact original bytes.
    bad = json.loads(
        reg.execute(
            "atomic_patch_and_test",
            file_path=str(mod),
            target="return a + b",
            replacement="return a - b",
            pytest_target=str(tst),
        ).output
    )
    assert bad["ok"] is False
    assert bad["rolled_back"] is True
    assert bad["reason"] == "pytest_failed"
    assert "return a + b" in mod.read_text(encoding="utf-8")

    # Valid edit passes ruff + pytest and persists cleanly.
    good = json.loads(
        reg.execute(
            "atomic_patch_and_test",
            file_path=str(mod),
            target="return a + b",
            replacement="return int(a) + int(b)",
            pytest_target=str(tst),
        ).output
    )
    assert good["ok"] is True
    assert good["rolled_back"] is False
    assert "return int(a) + int(b)" in mod.read_text(encoding="utf-8")
