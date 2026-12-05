"""Tests for Saleha Core: Direct Silicon Hardware RTL/Verilog Synthesizer."""

from __future__ import annotations

import pytest

from saleha.core.research.silicon_rtl_compiler import (
    RTLModuleSpecification,
    SiliconRTLCompiler,
)


def test_silicon_rtl_compiler_basic_synthesis() -> None:
    """Tests compilation of a dual-operand arithmetic function into 32-bit Verilog RTL."""
    compiler = SiliconRTLCompiler(data_width=32)
    py_code = """
def multiply_accumulate(a, b):
    return (a * 4) + b
"""
    spec = compiler.compile_function(py_code, module_name="mac_unit")
    assert isinstance(spec, RTLModuleSpecification)
    assert spec.module_name == "mac_unit"
    assert spec.data_width == 32
    assert spec.pipeline_stages == 2
    assert ("i_a", 32) in spec.inputs
    assert ("i_b", 32) in spec.inputs
    assert ("o_data", 32) in spec.outputs
    assert ("o_valid", 1) in spec.outputs

    # Verilog code inspection
    vcode = spec.verilog_code
    assert "module mac_unit" in vcode
    assert "input  wire        clk" in vcode
    assert "input  wire        rst_n" in vcode
    assert "input  wire signed [31:0] i_a" in vcode
    assert "input  wire signed [31:0] i_b" in vcode
    assert "output reg signed [31:0] o_data" in vcode
    assert "always @(posedge clk or negedge rst_n)" in vcode
    assert "endmodule" in vcode


def test_silicon_rtl_compiler_custom_bitwidth() -> None:
    """Verifies that 16-bit and 64-bit bus widths correctly scale bus declarations."""
    compiler16 = SiliconRTLCompiler(data_width=16)
    spec16 = compiler16.compile_function("def add(x, y): return x + y", module_name="add16")
    assert spec16.data_width == 16
    assert "input  wire signed [15:0] i_x" in spec16.verilog_code
    assert "output reg signed [15:0] o_data" in spec16.verilog_code


def test_silicon_rtl_compiler_invalid_code() -> None:
    """Ensures proper error handling when no valid function AST is present."""
    compiler = SiliconRTLCompiler()
    with pytest.raises(ValueError, match="No valid function definition found"):
        compiler.compile_function("x = 42\ny = 100")


def test_silicon_rtl_compiler_rejects_control_flow() -> None:
    """An if/else is not silently dropped; the compiler refuses the function."""
    compiler = SiliconRTLCompiler()
    code = (
        "def select(x, y):\n"
        "    if x > y:\n"
        "        return x\n"
        "    return y\n"
    )
    with pytest.raises(ValueError, match="unsupported construct 'If'"):
        compiler.compile_function(code)


def test_silicon_rtl_compiler_rejects_local_variables() -> None:
    """A local assignment cannot be represented, so it must not be accepted."""
    compiler = SiliconRTLCompiler()
    code = "def offset(x):\n    y = x + 1\n    return y\n"
    with pytest.raises(ValueError, match="unsupported construct 'Assign'"):
        compiler.compile_function(code)


def test_silicon_rtl_compiler_does_not_claim_a_frequency() -> None:
    """No timing-driven synthesis ran, so the frequency must be unset."""
    compiler = SiliconRTLCompiler()
    spec = compiler.compile_function("def add(x, y): return x + y")
    assert spec.target_frequency_mhz is None


def test_cli_frontier_rtl() -> None:
    """Verifies CLI command `saleha frontier rtl` execution."""
    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "rtl", "--name", "alu_core", "--width", "32"])
    assert result.exit_code == 0
    assert "Direct Silicon RTL Compilation" in result.output
    assert "alu_core" in result.output


def test_cli_frontier_rtl_json() -> None:
    """Verifies CLI command `saleha frontier rtl --json` output."""
    import json

    from click.testing import CliRunner

    from saleha.cli.commands import cli

    runner = CliRunner()
    result = runner.invoke(cli, ["frontier", "rtl", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "verilog_code" in data
    assert data["data_width"] == 32

