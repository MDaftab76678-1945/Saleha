"""Re-indentation when a patch's search block matched with a different indent.

The fuzzy matcher compares stripped lines, so a model that copies a block with
tabs over a file that uses spaces (or the reverse) still matches. What happens
to the *replacement* then decided whether the edit was usable at all: flattening
every replacement line to one indent turns a multi-line edit into an
IndentationError, and the agent loop then rejects the patch as invalid Python.
"""

from __future__ import annotations

import ast

from saleha.core.graph.codebase_indexer import SmartPatcher

SPACE_SOURCE = (
    "def f(n):\n"
    "    if n > 0:\n"
    "        return n\n"
    "    return 0\n"
)


def test_multiline_replacement_keeps_its_relative_indent() -> None:
    search = "\tif n > 0:\n\t\treturn n"
    replace = "\tif n > 0:\n\t\treturn n + 1\n\t\t# doubled"
    ok, patched, err = SmartPatcher.apply_search_replace(SPACE_SOURCE, search, replace)
    assert ok, err
    assert "        return n + 1\n" in patched
    assert "        # doubled\n" in patched
    ast.parse(patched)


def test_tab_indented_source_with_space_search_stays_python() -> None:
    tab_source = "def f(n):\n\tif n > 0:\n\t\treturn n\n\treturn 0\n"
    search = "    if n > 0:\n        return n"
    replace = "    if n > 0:\n        return n * 2"
    ok, patched, err = SmartPatcher.apply_search_replace(tab_source, search, replace)
    assert ok, err
    assert "\tif n > 0:\n\t\treturn n * 2\n" in patched
    ast.parse(patched)


def test_single_line_replacement_is_not_reindented_when_it_matches_exactly() -> None:
    ok, patched, err = SmartPatcher.apply_search_replace(
        SPACE_SOURCE, "    return 0\n", "    return 1\n")
    assert ok, err
    assert patched == SPACE_SOURCE.replace("    return 0\n", "    return 1\n")


def test_unmatched_search_reports_failure_and_leaves_text_alone() -> None:
    ok, patched, err = SmartPatcher.apply_search_replace(
        SPACE_SOURCE, "this text is not in the file", "x")
    assert ok is False
    assert patched == SPACE_SOURCE
    assert err and "Could not match" in err


def test_blank_line_inside_replacement_survives_reindent() -> None:
    search = "\tif n > 0:\n\t\treturn n"
    replace = "\tif n > 0:\n\n\t\treturn n + 2"
    ok, patched, err = SmartPatcher.apply_search_replace(SPACE_SOURCE, search, replace)
    assert ok, err
    ast.parse(patched)
    assert "        return n + 2\n" in patched
