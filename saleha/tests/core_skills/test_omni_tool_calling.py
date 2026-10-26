"""
Tests for Saleha Omni-Domain Tool Calling Integration in ToolRegistry.
"""

from typing import Any, Dict

import pytest
from saleha.core.skills.omni_tools import OMNI_TOOLS, register_omni_tools
from saleha.core.skills.tool_calling import ToolRegistry, ToolResult


def test_omni_tools_registered_in_tool_registry() -> None:
    registry = ToolRegistry()
    for tool_name in OMNI_TOOLS:
        tool_def = registry.get(tool_name)
        assert tool_def is not None, f"Tool '{tool_name}' missing from ToolRegistry"
        assert callable(tool_def.handler)


def test_omni_tool_json_schemas() -> None:
    registry = ToolRegistry()
    schemas = registry.get_schemas()
    schema_map: Dict[str, Any] = {s["name"]: s for s in schemas}

    for tool_name in OMNI_TOOLS:
        assert tool_name in schema_map
        schema = schema_map[tool_name]
        assert "description" in schema
        assert "parameters" in schema
        assert schema["parameters"]["type"] == "object"
        assert "properties" in schema["parameters"]


def test_tool_execution_generate_image() -> None:
    registry = ToolRegistry()
    res: ToolResult = registry.execute(
        "generate_image",
        prompt="astrodynamics satellite",
        format="svg",
        width=256,
        height=256,
    )
    assert res.success is True
    assert "Image generated successfully" in res.output
    assert ".svg" in res.output


def test_tool_execution_silicon_synthesize() -> None:
    registry = ToolRegistry()
    res: ToolResult = registry.execute(
        "silicon_synthesize",
        spec="16-bit up-down counter",
        target_freq_mhz=200.0,
        bit_width=16,
    )
    assert res.success is True
    assert "Silicon circuit" in res.output
    assert "synthesized successfully" in res.output


def test_tool_execution_planetary_orbit() -> None:
    registry = ToolRegistry()
    res: ToolResult = registry.execute(
        "planetary_orbit",
        body="earth",
        altitude_km=408.0,
        eccentricity=0.0,
    )
    assert res.success is True
    assert "Planetary orbit solution for Earth" in res.output
    assert "STABLE CLOSED ORBIT" in res.output


def test_tool_execution_planetary_route() -> None:
    registry = ToolRegistry()
    res: ToolResult = registry.execute(
        "planetary_route",
        lat1=0.0,
        lon1=0.0,
        lat2=0.0,
        lon2=90.0,
        body="earth",
    )
    assert res.success is True
    assert "Great-circle route on Earth" in res.output
    assert "surface distance of" in res.output


def test_tool_execution_harness_evolve() -> None:
    registry = ToolRegistry()
    res: ToolResult = registry.execute(
        "harness_evolve",
        cycles=1,
    )
    assert res.success is True
    assert "Cycle 1: Gen" in res.output


def test_tool_execution_lst_query_refactor() -> None:
    registry = ToolRegistry()
    sample_code = "def compute_alpha(x: int) -> int:\n    # Important invariant\n    return x * 2\n"
    res: ToolResult = registry.execute(
        "lst_query_refactor",
        code=sample_code,
        query="FunctionDef",
    )
    assert res.success is True
    assert "LST Parse Success" in res.output
    assert "whitespace/comments preserved" in res.output


def test_tool_execution_scg_graph_analyze() -> None:
    registry = ToolRegistry()
    sample_code = "a = 10\nb = a + 5\n"
    res: ToolResult = registry.execute(
        "scg_graph_analyze",
        code=sample_code,
    )
    assert res.success is True
    assert "Syntax Code Graph built" in res.output
    assert "nodes" in res.output


def test_tool_execution_smt_verify_bounds() -> None:
    registry = ToolRegistry()
    res: ToolResult = registry.execute(
        "smt_verify_bounds",
        indices="[0, 1, 2]",
        array_len=5,
        lower_bound=0,
    )
    assert res.success is True
    assert "COMPLIANT (Safe)" in res.output


def test_tool_execution_tda_code_topology() -> None:
    registry = ToolRegistry()
    points = "[[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]"
    res: ToolResult = registry.execute(
        "tda_code_topology",
        points_csv=points,
    )
    assert res.success is True
    assert "TDA Persistent Homology" in res.output
    assert "Betti numbers" in res.output


def test_tool_execution_minkowski_trajectory() -> None:
    registry = ToolRegistry()
    res: ToolResult = registry.execute(
        "minkowski_trajectory",
        initial_coords="[2.0, 1.0, 1.0, 1.0]",
        target_coords="[3.0, 1.5, 1.5, 1.5]",
        steps=3,
    )
    assert res.success is True
    assert "Minkowski Spacetime Trajectory" in res.output
    assert "Lorentz interval" in res.output
