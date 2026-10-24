"""Unit tests for Grammar-Constrained Engine & AST State Machine."""

from __future__ import annotations

import pytest

from saleha.core.cognitive.grammar_constrained_engine import (
    ASTGrammarStateMachine,
    GrammarValidationResult,
)


def test_valid_code_passes_cleanly():
    engine = ASTGrammarStateMachine()
    code = "def add(a: int, b: int) -> int:\n    return a + b\n"
    res = engine.validate_and_repair(code)

    assert res.is_valid
    assert res.ast_node_count > 0
    assert len(res.violations) == 0
    assert len(res.repairs_applied) == 0


def test_missing_header_colon_auto_repair():
    engine = ASTGrammarStateMachine()
    # Missing colon on def and if
    broken_code = (
        "def compute_total(items)\n"
        "    if len(items) == 0\n"
        "        return 0\n"
        "    return sum(items)\n"
    )
    res = engine.validate_and_repair(broken_code)

    assert res.is_valid
    assert "def compute_total(items):" in res.repaired_code
    assert "if len(items) == 0:" in res.repaired_code
    assert any("Inserted missing colon" in r for r in res.repairs_applied)


def test_unbalanced_delimiters_auto_closed_at_eof():
    engine = ASTGrammarStateMachine()
    # Unterminated parenthesis and brackets from model truncation
    truncated_code = "data = {'values': [1, 2, (3 + 4"
    res = engine.validate_and_repair(truncated_code)

    # Should auto-close ) ] }
    assert res.is_valid
    assert res.repaired_code.rstrip().endswith(")]}")
    assert any("Auto-closed unbalanced delimiters" in r for r in res.repairs_applied)


def test_unterminated_string_literal_repair():
    engine = ASTGrammarStateMachine()
    truncated_str_code = "msg = 'hello world\nprint(msg)\n"
    res = engine.validate_and_repair(truncated_str_code)

    assert res.is_valid
    assert any("Auto-closed unterminated single-quote" in r for r in res.repairs_applied)


def test_tab_indentation_normalized():
    engine = ASTGrammarStateMachine()
    tabbed_code = "def test():\n\treturn True\n"
    res = engine.validate_and_repair(tabbed_code)

    assert res.is_valid
    assert "\t" not in res.repaired_code
    assert "    return True" in res.repaired_code
    assert any("Normalized tab indentation" in r for r in res.repairs_applied)


def test_empty_block_pass_insertion():
    engine = ASTGrammarStateMachine()
    empty_block = "def empty_func():\n"
    res = engine.validate_and_repair(empty_block)

    assert res.is_valid
    assert "    pass" in res.repaired_code
    assert any("Inserted 'pass' in empty block" in r for r in res.repairs_applied)
