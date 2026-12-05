"""Tests wiring RepoMap and RepoGraph into OmniTools/MCP and OctopusCoordinator."""

from __future__ import annotations

import json
import os
from pathlib import Path

from saleha.core.skills.omni_tools import (
    OMNI_TOOLS,
    register_omni_tools,
    repo_graph_importers,
    repo_map,
)
from saleha.core.skills.tool_calling import ToolRegistry
from saleha.core.swarm.octopus_coordinator import OctopusCoordinator


def test_repo_map_and_importers_exposed_in_omni_and_mcp(tmp_path: Path) -> None:
    (tmp_path / "core_mod.py").write_text("def helper() -> int:\n    return 42\n", encoding="utf-8")
    (tmp_path / "caller_mod.py").write_text("from core_mod import helper\n\nVAL = helper()\n", encoding="utf-8")

    assert "repo_map" in OMNI_TOOLS
    assert "repo_graph_importers" in OMNI_TOOLS

    reg = ToolRegistry()
    register_omni_tools(reg)
    mcp_names = {t.to_mcp_definition()["name"] for t in reg.list_tools()}
    assert "repo_map" in mcp_names
    assert "repo_graph_importers" in mcp_names

    rmap_payload = json.loads(repo_map(root_dir=str(tmp_path), goal="helper", max_chars=1200))
    assert rmap_payload["files_count"] >= 2
    assert "core_mod.py" in rmap_payload["rendered_map"]

    imp_payload = json.loads(repo_graph_importers(target="core_mod.py", root_dir=str(tmp_path)))
    assert "error" not in imp_payload
    assert any("caller_mod.py" in p for p in imp_payload["importers"])


def test_octopus_coordinator_accepts_workspace_repo_map(tmp_path: Path) -> None:
    from saleha.tests.swarm_stubs import stub_agents

    (tmp_path / "alpha.py").write_text("def alpha() -> int:\n    return 1\n", encoding="utf-8")
    with stub_agents():
        coord = OctopusCoordinator(model="mock", workspace_dir=str(tmp_path), use_repo_map=True)
        res = coord.coordinate("Write a simple add function for alpha")
    assert res.code_generated is True
    assert os.path.isdir(tmp_path)
