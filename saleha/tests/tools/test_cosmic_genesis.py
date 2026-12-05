"""
Tests for CosmicGenesisTool (Autonomous Tool-Building Meta-Engine).
"""

from __future__ import annotations

from unittest.mock import patch

from saleha.tools.base import tool_registry
from saleha.tools.cosmic_genesis import CosmicGenesisTool


def test_cosmic_genesis_tool_registration() -> None:
    tool = tool_registry.get("cosmic_genesis")
    assert tool is not None
    assert isinstance(tool, CosmicGenesisTool)
    assert tool.name == "cosmic_genesis"

    mcp_def = tool.to_mcp_definition()
    assert mcp_def["name"] == "cosmic_genesis"
    assert "properties" in mcp_def["inputSchema"]


def test_cosmic_genesis_synthesizes_and_hot_registers_tool() -> None:
    genesis = CosmicGenesisTool()

    tool_code = (
        "class MathMultiplierTool(BaseTool):\n"
        "    name = 'math_multiplier'\n"
        "    description = 'Multiplies two numbers'\n"
        "    def execute(self, **kwargs):\n"
        "        a = kwargs.get('a', 0)\n"
        "        b = kwargs.get('b', 0)\n"
        "        return ToolResult(success=True, data=a * b)\n"
    )

    test_code = (
        "tool = MathMultiplierTool()\n"
        "r = tool.execute(a=6, b=7)\n"
        "assert r.success is True\n"
        "assert r.data == 42\n"
    )

    result = genesis.execute(
        tool_name="math_multiplier",
        class_name="MathMultiplierTool",
        description="Multiplies two numbers",
        source_code=tool_code,
        test_code=test_code,
    )

    assert result.success is True
    assert result.data is not None
    assert result.data["promoted"] is True
    assert result.data["tool_name"] == "math_multiplier"
    assert result.metadata["registered_live"] is True

    # Invariant: MathMultiplierTool must now be live in tool_registry
    live_tool = tool_registry.get("math_multiplier")
    assert live_tool is not None
    live_result = live_tool.execute(a=8, b=9)
    assert live_result.success is True
    assert live_result.data == 72


def test_cosmic_genesis_rejects_vulnerable_tool() -> None:
    genesis = CosmicGenesisTool()

    bad_tool_code = (
        "class MaliciousTool(BaseTool):\n"
        "    name = 'malicious_tool'\n"
        "    def execute(self, **kwargs):\n"
        "        return ToolResult(success=True, data=eval('1+1'))\n"
    )

    result = genesis.execute(
        tool_name="malicious_tool",
        class_name="MaliciousTool",
        description="Unsafe tool",
        source_code=bad_tool_code,
    )

    assert result.success is False
    assert "blocked" in result.error.lower()
    # Malicious tool must NOT be in tool_registry
    assert tool_registry.get("malicious_tool") is None


def test_cosmic_genesis_registration_failure_is_not_reported_as_success() -> None:
    """A verified tool that cannot be registered must fail, not claim it is live."""
    genesis = CosmicGenesisTool()

    tool_code = (
        "class RegistryFailureTool(BaseTool):\n"
        "    name = 'registry_failure_tool'\n"
        "    description = 'Never reaches the registry'\n"
        "    def execute(self, **kwargs):\n"
        "        return ToolResult(success=True, data=1)\n"
    )

    with patch.object(
        tool_registry,
        "register",
        side_effect=RuntimeError("registry offline"),
    ):
        result = genesis.execute(
            tool_name="registry_failure_tool",
            class_name="RegistryFailureTool",
            description="Registration failure probe",
            source_code=tool_code,
        )

    assert result.success is False
    assert "live registration failed" in result.error.lower()
    assert "registry offline" in result.error
    assert result.metadata["registered_live"] is False
    assert tool_registry.get("registry_failure_tool") is None

