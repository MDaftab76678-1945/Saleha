"""
Unit tests for SALEHA v2 Hardened RTL Generation & Verification Pipeline.

Validates the 5-layer pipeline:
1. Spec Interrogation
2. Hard Generation Rules (R1-R8)
3. Validation Contract (Assumptions, Self-Checks, Known Limitations)
4. Static Linter Gate (Zero-waiver auditor)
5. Self-Checking Testbench & SVA Property Synthesizer
"""

import json

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.research.hardened_rtl_engine import (
    ConflictPolicy,
    HardenedRTLEngine,
    HardenedRTLLinter,
    HardenedRTLPackage,
    ResetType,
)


def test_layer1_spec_interrogation() -> None:
    engine = HardenedRTLEngine()
    
    # Test Async FIFO CDC interrogation
    spec_async = engine._interrogate_spec(
        circuit_type="async_fifo",
        module_name="custom_cdc_fifo",
        data_width=64,
        depth=32,
        reset_type=ResetType.ASYNC_LOW,
        conflict_policy=ConflictPolicy.WRITE_WINS,
    )
    assert spec_async.module_name == "custom_cdc_fifo"
    assert spec_async.data_width == 64
    assert spec_async.depth == 32
    assert spec_async.is_dual_clock_cdc is True
    assert spec_async.target_frequency_mhz == 450
    assert len(spec_async.assumptions) > 0
    assert len(spec_async.self_checks) > 0
    assert len(spec_async.known_limitations) > 0

    # Test Arbiter interrogation
    spec_arb = engine._interrogate_spec(
        circuit_type="arbiter",
        module_name=None,
        data_width=8,
        depth=8,
        reset_type=ResetType.SYNC_LOW,
        conflict_policy=ConflictPolicy.PRIORITY_ENCODED,
    )
    assert spec_arb.module_name == "rtl_arbiter"
    assert spec_arb.is_dual_clock_cdc is False
    assert spec_arb.conflict_policy == ConflictPolicy.PRIORITY_ENCODED


def test_layer2_async_fifo_cdc_generation() -> None:
    engine = HardenedRTLEngine()
    pkg = engine.synthesize_module("async_fifo", data_width=32, depth=16)

    assert isinstance(pkg, HardenedRTLPackage)
    assert pkg.spec.circuit_type == "async_fifo"
    assert "wr_clk" in pkg.verilog_rtl
    assert "rd_clk" in pkg.verilog_rtl
    assert "wr_rst_n" in pkg.verilog_rtl
    assert "rd_rst_n" in pkg.verilog_rtl
    
    # Verify Gray-code pointer arithmetic
    assert "wr_ptr_gray <= (wr_ptr_bin + 1'b1) ^ ((wr_ptr_bin + 1'b1) >> 1);" in pkg.verilog_rtl
    assert "rd_ptr_gray <= (rd_ptr_bin + 1'b1) ^ ((rd_ptr_bin + 1'b1) >> 1);" in pkg.verilog_rtl

    # Verify 2-FF CDC synchronizers
    assert "rd_ptr_gray_sync1" in pkg.verilog_rtl
    assert "rd_ptr_gray_sync2" in pkg.verilog_rtl
    assert "wr_ptr_gray_sync1" in pkg.verilog_rtl
    assert "wr_ptr_gray_sync2" in pkg.verilog_rtl


def test_layer2_sync_fifo_generation() -> None:
    engine = HardenedRTLEngine()
    pkg = engine.synthesize_module("sync_fifo", data_width=16, depth=8)

    assert pkg.spec.circuit_type == "sync_fifo"
    assert "always_ff @(posedge clk or negedge rst_n)" in pkg.verilog_rtl
    assert "i_wr_en" in pkg.verilog_rtl
    assert "i_rd_en" in pkg.verilog_rtl
    assert "o_full" in pkg.verilog_rtl
    assert "o_empty" in pkg.verilog_rtl


def test_layer2_round_robin_arbiter_generation() -> None:
    engine = HardenedRTLEngine()
    pkg = engine.synthesize_module("arbiter", data_width=4)

    assert pkg.spec.circuit_type == "round_robin_arbiter"
    assert "w_unmasked_arb" in pkg.verilog_rtl
    assert "o_grant" in pkg.verilog_rtl
    assert "r_mask" in pkg.verilog_rtl


def test_layer2_spi_master_generation() -> None:
    engine = HardenedRTLEngine()
    pkg = engine.synthesize_module("spi")

    assert pkg.spec.circuit_type == "spi_master"
    assert "spi_sclk" in pkg.verilog_rtl
    assert "spi_mosi" in pkg.verilog_rtl
    assert "spi_miso" in pkg.verilog_rtl
    assert "spi_cs_n" in pkg.verilog_rtl
    assert "r_shift_reg" in pkg.verilog_rtl


def test_layer2_mram_ecc_generation() -> None:
    engine = HardenedRTLEngine()
    pkg = engine.synthesize_module("mram", data_width=64)

    assert pkg.spec.circuit_type == "mram_ecc_controller"
    assert "calc_parity" in pkg.verilog_rtl
    assert "o_single_err_corrected" in pkg.verilog_rtl
    assert "o_double_err_fatal" in pkg.verilog_rtl


def test_layer2_revalu_bennett_uncomputation() -> None:
    engine = HardenedRTLEngine()
    pkg = engine.synthesize_module("revalu", data_width=32)

    assert pkg.spec.circuit_type == "reversible_revalu"
    assert "PH_COMPUTE" in pkg.verilog_rtl
    assert "PH_UNCOMPUTE" in pkg.verilog_rtl
    assert "o_ancilla_zero_verified" in pkg.verilog_rtl
    assert "r_ancilla" in pkg.verilog_rtl


def test_layer3_validation_contract_embedded() -> None:
    engine = HardenedRTLEngine()
    for ctype in ["async_fifo", "sync_fifo", "arbiter", "spi", "mram", "revalu"]:
        pkg = engine.synthesize_module(ctype)
        assert "// VALIDATION CONTRACT:" in pkg.verilog_rtl
        assert "// ASSUMPTIONS:" in pkg.verilog_rtl
        assert "// SELF-CHECK PARAMETERS:" in pkg.verilog_rtl
        assert "// KNOWN LIMITATIONS:" in pkg.verilog_rtl


def test_layer4_linter_compliance_zero_waivers() -> None:
    engine = HardenedRTLEngine()
    for ctype in ["async_fifo", "sync_fifo", "arbiter", "spi", "mram", "revalu"]:
        pkg = engine.synthesize_module(ctype)
        assert pkg.lint_report.is_compliant is True
        assert pkg.lint_report.total_violations == 0
        assert pkg.lint_report.rules_checked == 8


def test_layer4_linter_catches_intentional_violations() -> None:
    # R1: Async reset mismatch
    bad_r1_code = """
    module bad_r1 (input wire clk, input wire rst, output reg q);
        always_ff @(posedge clk) begin
            if (rst) q <= 0;
        end
    endmodule
    """
    report_r1 = HardenedRTLLinter.audit_rtl(bad_r1_code, reset_type=ResetType.ASYNC_LOW)
    assert report_r1.is_compliant is False
    assert any(v.rule_id == "R1" for v in report_r1.violations)

    # R2: Blocking assignment in sequential logic
    bad_r2_code = """
    module bad_r2 (input wire clk, input wire rst_n, output reg [3:0] cnt);
        always_ff @(posedge clk or negedge rst_n) begin
            if (!rst_n) cnt = 4'd0;
            else cnt = cnt + 1'b1;
        end
    endmodule
    """
    report_r2 = HardenedRTLLinter.audit_rtl(bad_r2_code, reset_type=ResetType.ASYNC_LOW)
    assert report_r2.is_compliant is False
    assert any(v.rule_id == "R2" for v in report_r2.violations)

    # R3: Latches in combinational logic
    bad_r3_code = """
    module bad_r3 (input wire [1:0] sel, output reg out);
        always_comb begin
            case (sel)
                2'b00: out = 1'b0;
                2'b01: out = 1'b1;
            endcase
        end
    endmodule
    """
    report_r3 = HardenedRTLLinter.audit_rtl(bad_r3_code)
    assert report_r3.is_compliant is False
    assert any(v.rule_id == "R3" for v in report_r3.violations)

    # R7: Lint waiver rejected
    bad_r7_code = """
    module bad_r7 (input wire clk, output reg q);
        // verilator lint_off UNUSED
        always_ff @(posedge clk) q <= 0;
    endmodule
    """
    report_r7 = HardenedRTLLinter.audit_rtl(bad_r7_code)
    assert report_r7.is_compliant is False
    assert any(v.rule_id == "R7" for v in report_r7.violations)


def test_layer5_sva_testbenches() -> None:
    engine = HardenedRTLEngine()
    for ctype in ["async_fifo", "sync_fifo", "arbiter", "spi", "mram", "revalu"]:
        pkg = engine.synthesize_module(ctype)
        assert pkg.sva_assertions_count > 0
        assert pkg.testbench_sv != ""
        assert "initial begin" in pkg.testbench_sv
        assert "$finish;" in pkg.testbench_sv


def test_cli_hardened_rtl_command() -> None:
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["frontier", "hardened-rtl", "--type", "async_fifo", "--width", "32", "--depth", "16", "--json"],
    )
    assert result.exit_code == 0, f"Command failed: {result.output}"
    data = json.loads(result.output)
    assert data["module_name"] == "rtl_async_fifo"
    assert data["circuit_type"] == "async_fifo"
    assert data["lint_compliant"] is True
    assert data["lint_violations_count"] == 0
    assert data["is_dual_clock_cdc"] is True
    assert data["sva_assertions_count"] > 0
    assert "rtl_async_fifo" in data["verilog_rtl"]
