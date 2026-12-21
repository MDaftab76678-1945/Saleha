"""Ground-truth tests for the 10-tool Sovereign Toolpack."""

from __future__ import annotations

import json
from pathlib import Path

from saleha.core.skills.sovereign_toolpack import register_sovereign_toolpack
from saleha.core.skills.tool_calling import ToolRegistry


def test_sovereign_toolpack_registers_all_ten_tools_with_schemas() -> None:
    reg = ToolRegistry()
    names = register_sovereign_toolpack(reg)
    assert len(names) == 10
    assert set(names) == {
        "edit_file",
        "run_pytest",
        "git_status",
        "git_diff",
        "ast_static_audit",
        "crystal_lift",
        "mutation_rigor_check",
        "overfit_branch_check",
        "firmware_scan",
        "rust_workspace_check",
    }
    for name in names:
        mcp = reg._tools[name].to_mcp_definition()
        assert mcp["name"] == name
        assert mcp["inputSchema"]["type"] == "object"


def test_edit_file_and_ast_and_crystal_tools_work_end_to_end(tmp_path: Path) -> None:
    reg = ToolRegistry()
    register_sovereign_toolpack(reg)

    target_file = tmp_path / "sample.py"
    target_file.write_text("def f(x):\n    return x + 1\n", encoding="utf-8")

    # Unique surgical edit succeeds with read-back verification.
    ed = reg.execute("edit_file", path=str(target_file), target="x + 1", replacement="x + 2")
    assert ed.success is True
    payload = json.loads(ed.output)
    assert payload["ok"] is True
    assert payload["read_back_verified"] is True
    assert "x + 2" in target_file.read_text(encoding="utf-8")

    # Ambiguous / missing target fails cleanly without touching file.
    bad_ed = reg.execute("edit_file", path=str(target_file), target="nonexistent", replacement="y")
    assert json.loads(bad_ed.output)["ok"] is False

    # Zero-LLM Crystal AST lift tool turns aligned constant into @@ALIGN@@ - 1.
    lift = reg.execute(
        "crystal_lift",
        code="def align_up(x):\n    return (x + 7) & ~7\n",
        params_json='{"ALIGN": 8}',
    )
    lift_data = json.loads(lift.output)
    assert lift_data["ok"] is True
    assert "@@ALIGN@@ - 1" in lift_data["template"]

    # Mutation rigor tool kills real mutant.
    mut = reg.execute(
        "mutation_rigor_check",
        code="def add(a, b):\n    return a + b\n",
        test_code="assert add(2, 3) == 5\nassert add(-1, 4) == 3\n",
    )
    assert json.loads(mut.output)["mutation_score"] == 1.0

    # Overfit branch tool catches cheat branch.
    ov = reg.execute(
        "overfit_branch_check",
        code="def align_up(x):\n    if x == 8:\n        return 8\n    return x\n",
        params_json='{"ALIGN": 8}',
    )
    assert json.loads(ov.output)["ok"] is False

    # Firmware scan tool detects unsafe strcpy.
    fw_file = tmp_path / "fw.c"
    fw_file.write_text("void f(char *s) { char b[8]; strcpy(b, s); }\n", encoding="utf-8")
    fw = reg.execute("firmware_scan", path=str(fw_file))
    fw_data = json.loads(fw.output)
    assert fw_data["ok"] is False
    assert fw_data["findings"][0]["cwe"] == "CWE-120"

    # AST audit tool passes clean code and flags eval.
    assert json.loads(reg.execute("ast_static_audit", code="def ok():\n    return 1\n").output)["ok"] is True
    assert json.loads(reg.execute("ast_static_audit", code="eval('1')\n").output)["ok"] is False
