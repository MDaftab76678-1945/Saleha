"""
Unit tests for Saleha Recursive Self-Improvement (RSI) Engine.

Validates:
- Generation cycling and Quality-Diversity exploration
- AST constant folding and memoization injection
- Formal SMT equivalence verification with Z3
- Empirical sandbox test-suite verification
- Atomic hotpath promotion and cryptographic ledger recording
"""

from __future__ import annotations

import ast
import json
import tempfile
from pathlib import Path

import pytest

from saleha.core.rsi.rsi_engine import (
    ConstantFoldingTransformer,
    LoopToComprehensionTransformer,
    MemoizationTransformer,
    RecursiveSelfImprovementEngine,
)


def test_rsi_constant_folding_ast() -> None:
    code = "def compute(x):\n    return x + (10 * 5) - (20 // 4)\n"
    tree = ast.parse(code)
    folded_tree = ConstantFoldingTransformer().visit(tree)
    ast.fix_missing_locations(folded_tree)
    new_code = ast.unparse(folded_tree)
    assert "45" in new_code or "50 - 5" in new_code or "50" in new_code


def test_rsi_memoization_ast() -> None:
    code = (
        "def fib(n):\n"
        "    if n <= 1:\n"
        "        return n\n"
        "    return fib(n - 1) + fib(n - 2)\n"
    )
    tree = ast.parse(code)
    memo_tree = MemoizationTransformer().visit(tree)
    ast.fix_missing_locations(memo_tree)
    new_code = ast.unparse(memo_tree)
    assert "_cache" in new_code
    assert "fib._cache" in new_code


def test_rsi_loop_to_comprehension() -> None:
    code = (
        "def transform(items):\n"
        "    res = []\n"
        "    for x in items:\n"
        "        res.append(x * 2)\n"
        "    return res\n"
    )
    tree = ast.parse(code)
    comp_tree = LoopToComprehensionTransformer().visit(tree)
    ast.fix_missing_locations(comp_tree)
    new_code = ast.unparse(comp_tree)
    assert "res = [x * 2 for x in items]" in new_code


def test_rsi_formal_z3_equivalence() -> None:
    engine = RecursiveSelfImprovementEngine()
    code_a = "def f(x):\n    return x + 2 + 3\n"
    code_b = "def f(x):\n    return x + 5\n"
    code_c = "def f(x):\n    return x + 6\n"

    # Equivalence should pass for (a, b)
    assert engine._formal_equivalence_check(code_a, code_b) is True
    # Non-equivalent should fail for (a, c)
    assert engine._formal_equivalence_check(code_a, code_c) is False


def test_rsi_generation_evolution_and_promotion(tmp_path: Path) -> None:
    source = (
        "def calc(x):\n"
        "    return x + (2 * 10)\n"
    )
    test_suite = (
        "def run_tests():\n"
        "    assert calc(5) == 25\n"
        "    assert calc(0) == 20\n"
    )
    ledger = tmp_path / "rsi_ledger.jsonl"
    engine = RecursiveSelfImprovementEngine(
        source_code=source,
        test_suite=test_suite,
        function_name="calc",
        ledger_path=ledger,
    )

    gen_res = engine.evolve_generation()
    assert gen_res.generation == 1
    assert gen_res.total_candidates_explored > 0
    assert gen_res.verified_candidates_count > 0
    assert gen_res.promoted_new_winner is True
    assert "20" in gen_res.active_code

    # Verify audit ledger write
    assert ledger.exists()
    lines = ledger.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["generation"] == 1
    assert record["promoted"] is True
    assert "winner_code_sha256" in record


def test_rsi_regression_rejection() -> None:
    # If mutated code fails the test suite, it must be rejected
    source = "def calc(x):\n    return x + 10\n"
    # Strict test suite that fails if any wrong mutation occurs
    test_suite = "def run_tests():\n    assert calc(1) == 11\n"
    engine = RecursiveSelfImprovementEngine(
        source_code=source,
        test_suite=test_suite,
        function_name="calc",
    )
    # Deliberately broken candidate
    passed, code, err = engine._verify_candidate("def calc(x):\n    return x - 999\n")
    assert passed is False
    assert code != 0

