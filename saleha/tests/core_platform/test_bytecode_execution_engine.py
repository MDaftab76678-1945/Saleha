"""Unit tests for Low-Level Machine Bytecode Execution Engine."""

from __future__ import annotations

import pytest

from saleha.core.platform.bytecode_execution_engine import (
    BytecodeAnalysisReport,
    BytecodeExecutionEngine,
    BytecodeInstruction,
)


def test_bytecode_disassembly_analysis():
    engine = BytecodeExecutionEngine()
    source = (
        "def compute(a, b):\n"
        "    x = a * 2\n"
        "    if x > b:\n"
        "        return x + b\n"
        "    return 0\n"
    )
    report = engine.analyze_source_code(source)

    assert report.total_instructions > 0
    assert report.stacksize > 0
    assert "compute" in report.names
    assert "x" in report.variable_names
    assert len(report.instructions) == report.total_instructions

    # Must contain bytecode operations like RETURN_VALUE or RESUME
    opnames = set(report.opcode_counts.keys())
    assert any("RETURN" in op for op in opnames)


def test_bytecode_dead_code_detection():
    engine = BytecodeExecutionEngine()
    # Code with dead code following an unconditional return
    code_with_dead = (
        "def test_dead():\n"
        "    return 42\n"
        "    print('unreachable')\n"
    )
    report = engine.analyze_source_code(code_with_dead)
    assert report.has_dead_code


def test_bytecode_comparison_delta():
    engine = BytecodeExecutionEngine()
    orig = "def f(x):\n    return x + 1\n"
    # Patched adds an extra operation
    patched = "def f(x):\n    val = x * 2\n    return val + 1\n"

    diff = engine.compare_bytecodes(orig, patched)
    assert diff["instruction_delta"] != 0
    assert "instruction_count_original" in diff
    assert "instruction_count_patched" in diff
    assert not diff["patched_has_dead_code"]
