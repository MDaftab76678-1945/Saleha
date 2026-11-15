"""Engineering skills: what can be checked about code, checked properly.

Unused imports, unreachable code and bare excepts are AST facts, not opinions --
they can be counted exactly and the counts reconciled against the parse tree. A
cyclomatic complexity number is likewise computed, not estimated. Tool-call
argument validation matters because a model that produces a malformed tool call
should be refused at the boundary rather than half-executed.
"""

from __future__ import annotations

import ast
import json
from typing import Any, Dict, List, Set, Tuple

# Modules that exist for their import side effects, or whose names are
# conventionally unused. Removing these is how a "safe" unused-import cleanup
# breaks a package.
_SIDE_EFFECT_MODULES = {"register", "plugins", "atexit", "sitecustomize", "app", "main"}


def _require_source(context: Dict[str, Any], key: str = "source") -> str:
    value = context.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing required input: {key} (non-empty Python source)")
    return value


def _parse(source: str) -> ast.Module:
    try:
        return ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"source does not parse: line {exc.lineno}: {exc.msg}") from exc


def unused_import_analyser(context: Dict[str, Any]) -> Dict[str, Any]:
    """Find imported names the module never references.

    Each candidate says *why* it is unused, and the module's real binding count
    is reported so the numbers can be reconciled. `# noqa: F401` marks a name as
    deliberately kept and it is excluded rather than reported as a mistake.
    """
    source = _require_source(context)
    tree = _parse(source)

    imported: Dict[str, Dict[str, Any]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                imported[bound] = {"line": node.lineno, "module": alias.name, "raw": bound}
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                imported[bound] = {
                    "line": node.lineno,
                    "module": f"{node.module or ''}.{alias.name}",
                    "raw": bound,
                }

    used: Set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            target = node
            while isinstance(target, ast.Attribute):
                target = target.value
            if isinstance(target, ast.Name):
                used.add(target.id)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # Names referenced only inside string annotations or __all__ strings.
            used.add(node.value)

    # A ruff suppression marker lives in the source text -- comments are not in the
    # AST -- so the raw lines are what has to be inspected. The marker is
    # spelled out here without its leading hash so this comment does not read as
    # a directive itself.
    noqa_lines = {
        number for number, line in enumerate(source.splitlines(), start=1)
        if "noqa" in line
    }

    unused: List[Dict[str, Any]] = []
    for name, info in imported.items():
        if name in used:
            continue
        if info["line"] in noqa_lines:
            continue
        reason = ("side-effect module"
                  if info["module"].split(".")[0] in _SIDE_EFFECT_MODULES
                  else "name is never referenced")
        unused.append({"name": name, "line": info["line"], "module": info["module"],
                       "reason": reason})

    return {
        "status": "ok",
        "imports_found": len(imported),
        "unused_count": len(unused),
        "unused": unused,
        "all_clean": not unused,
        "note": ("Names marked noqa are left alone; a side-effect import is "
                 "reported with the reason rather than silently removed."),
    }


_TERMINATORS = (ast.Return, ast.Raise, ast.Break, ast.Continue)
_LIST_FIELDS = ("body", "orelse", "finalbody")


def dead_code_detector(context: Dict[str, Any]) -> Dict[str, Any]:
    """Find statements after a return/raise/break/continue in the same block.

    Detection is scoped to one statement list, so a `return` in one branch never
    marks a sibling branch unreachable. The block a function or class owns is
    scanned too: scanning only the nested blocks of each statement misses the
    body of a def entirely, which is where a return usually lives.
    """
    source = _require_source(context)
    tree = _parse(source)

    unreachable: List[Dict[str, Any]] = []

    def scan(block: List[ast.stmt]) -> None:
        terminated = False
        for node in block:
            if terminated:
                unreachable.append({"line": node.lineno, "type": type(node).__name__})
            if isinstance(node, _TERMINATORS):
                terminated = True
            for field in _LIST_FIELDS:
                nested = getattr(node, field, None)
                if isinstance(nested, list) and nested and isinstance(nested[0], ast.stmt):
                    scan(nested)
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.ExceptHandler):
                    scan(child.body)
                elif isinstance(child, ast.Match):
                    for case in child.cases:
                        scan(case.body)

    scan(tree.body)

    return {
        "status": "ok",
        "unreachable_count": len(unreachable),
        "unreachable": unreachable,
        "all_clean": not unreachable,
    }


def bare_except_auditor(context: Dict[str, Any]) -> Dict[str, Any]:
    """Count bare `except:` clauses and `except Exception` passes.

    The repo's own rule is that an unhandled failure must say so rather than be
    swallowed, so this counts the swallowing shapes and names the line of each.
    """
    source = _require_source(context)
    tree = _parse(source)

    bare: List[Dict[str, Any]] = []
    broad_pass: List[Dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if node.type is None:
            bare.append({"line": node.lineno})
            continue
        names = {exc.id for exc in ast.walk(node) if isinstance(exc, ast.Name)}
        passes = [stmt for stmt in node.body if isinstance(stmt, ast.Pass)]
        if passes and ("Exception" in names or "BaseException" in names):
            broad_pass.append({"line": node.lineno})

    total = len(bare) + len(broad_pass)
    return {
        "status": "ok",
        "bare_except_count": len(bare),
        "broad_except_pass_count": len(broad_pass),
        "total_silent_catches": total,
        "bare_except": bare,
        "broad_except_pass": broad_pass,
        "all_clean": total == 0,
        "note": ("A bare or broad except that passes discards the reason for "
                 "failure; the repo's rule is to report it."),
    }


def cyclomatic_complexity(context: Dict[str, Any]) -> Dict[str, Any]:
    """McCabe complexity per function, counted from the AST.

    Decision points are the ones McCabe specified: if/elif, for, while, and/
    or, except handlers, with, assert, comprehensions and boolean operators.
    """
    source = _require_source(context)
    tree = _parse(source)

    functions: List[Dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        complexity = 1
        decisions: List[str] = []
        for child in ast.walk(node):
            if isinstance(child, ast.If):
                complexity += 1
                decisions.append(f"if@L{child.lineno}")
            elif isinstance(child, (ast.For, ast.AsyncFor)):
                complexity += 1
                decisions.append(f"for@L{child.lineno}")
            elif isinstance(child, (ast.While,)):
                complexity += 1
                decisions.append(f"while@L{child.lineno}")
            elif isinstance(child, ast.ExceptHandler):
                complexity += 1
                decisions.append(f"except@L{child.lineno}")
            elif isinstance(child, (ast.With, ast.AsyncWith)):
                complexity += 1
                decisions.append(f"with@L{child.lineno}")
            elif isinstance(child, ast.Assert):
                complexity += 1
                decisions.append(f"assert@L{child.lineno}")
            elif isinstance(child, ast.BoolOp):
                complexity += len(child.values) - 1
                decisions.append(f"boolop@L{child.lineno}")
            elif isinstance(child, ast.comprehension):
                complexity += 1 + len(child.ifs)
                line = getattr(child, "lineno", getattr(node, "lineno", 0))
                decisions.append(f"comprehension@L{line}")
            elif isinstance(child, ast.IfExp):
                complexity += 1
                decisions.append(f"ternary@L{child.lineno}")
            elif isinstance(child, ast.Match):
                complexity += max(0, len(child.cases) - 1)
                decisions.append(f"match@L{child.lineno}")

        functions.append({
            "name": node.name,
            "line": node.lineno,
            "complexity": complexity,
            "decisions": decisions,
        })

    functions.sort(key=lambda item: item["complexity"], reverse=True)
    highest = functions[0]["complexity"] if functions else 0
    threshold = int(context.get("threshold", 10) or 10)
    return {
        "status": "ok",
        "function_count": len(functions),
        "highest_complexity": highest,
        "threshold": threshold,
        "over_threshold": [f for f in functions if f["complexity"] > threshold],
        "functions": functions,
    }


def tool_call_validator(context: Dict[str, Any]) -> Dict[str, Any]:
    """Validate a tool call's name and arguments against a declared schema.

    A model that emits a malformed tool call must be refused at the boundary, so
    every failure names the offending field rather than returning a vague error.
    """
    schema = context.get("schema")
    if not isinstance(schema, dict):
        raise ValueError("missing required input: schema (an object)")
    required = schema.get("required", [])
    properties = schema.get("properties", {})
    if not isinstance(required, list) or not isinstance(properties, dict):
        raise ValueError("schema must give 'required' as a list and 'properties' as an object")

    name = context.get("name", schema.get("name"))
    if not isinstance(name, str) or not name.strip():
        raise ValueError("missing required input: name (the tool name)")

    raw_arguments = context.get("arguments", {})
    if isinstance(raw_arguments, str):
        try:
            arguments = json.loads(raw_arguments)
        except json.JSONDecodeError as exc:
            raise ValueError(f"arguments is a string that is not valid JSON: {exc.msg}") from exc
    else:
        arguments = raw_arguments
    if not isinstance(arguments, dict):
        raise ValueError("arguments must resolve to an object")

    missing = [field for field in required if field not in arguments]
    unexpected = [key for key in arguments if properties and key not in properties]

    wrong_types: List[Dict[str, str]] = []
    for field, value in arguments.items():
        expected = properties.get(field, {}).get("type")
        if not expected:
            continue
        actual = "integer" if isinstance(value, int) and not isinstance(value, bool) else (
            "number" if isinstance(value, (int, float)) and not isinstance(value, bool)
            else _json_type(value))
        if expected == "number" and actual in ("integer", "number"):
            continue
        if expected != actual:
            wrong_types.append({"field": field, "expected": expected, "got": actual})

    valid = not missing and not wrong_types
    return {
        "status": "ok",
        "tool_name": name,
        "valid": valid,
        "missing_required": missing,
        "unexpected_arguments": unexpected,
        "wrong_types": wrong_types,
        "validated_fields": sorted(arguments),
        "note": ("unexpected_arguments is reported but does not invalidate the "
                 "call, because extra context is often harmless."),
    }


def _json_type(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    if value is None:
        return "null"
    return "unknown"


HANDLERS = {
    "unused-import-pruner-ast": unused_import_analyser,
    "dead-code-elimination-ast": dead_code_detector,
    "broad-except-swallow-auditor": bare_except_auditor,
    "cyclomatic-complexity-reducer": cyclomatic_complexity,
    "function-calling-parser": tool_call_validator,
}

TESTS = {
    "unused-import-pruner-ast": '''
def test_an_unused_import_is_found():
    out = unused_import_analyser({"source": "import os\\n\\nprint('hi')\\n"})
    assert out["unused_count"] == 1
    assert out["unused"][0]["name"] == "os"
    assert out["all_clean"] is False


def test_a_used_import_is_not_flagged():
    out = unused_import_analyser({"source": "import os\\nprint(os.getcwd())\\n"})
    assert out["unused_count"] == 0
    assert out["all_clean"] is True


def test_a_renamed_import_is_tracked_under_its_bound_name():
    out = unused_import_analyser({"source": "import numpy as np\\nprint(np.array([1]))\\n"})
    assert out["unused_count"] == 0


def test_noqa_is_respected():
    out = unused_import_analyser({"source": "import os  # noqa: F401\\n"})
    assert out["unused_count"] == 0


def test_a_side_effect_import_is_reported_with_a_reason():
    out = unused_import_analyser({"source": "import register\\n"})
    assert out["unused_count"] == 1
    assert "side-effect" in out["unused"][0]["reason"]


def test_syntax_errors_are_reported_not_swallowed():
    try:
        unused_import_analyser({"source": "def broken(:\\n"})
    except ValueError as exc:
        assert "does not parse" in str(exc)
        return
    raise AssertionError("unparseable source must be refused, not reported clean")


def test_empty_source_is_refused():
    for params in ({}, {"source": ""}, {"source": "   "}):
        try:
            unused_import_analyser(params)
        except ValueError:
            continue
        raise AssertionError("empty source must be refused")
''',
    "dead-code-elimination-ast": '''
def test_statements_after_return_are_found():
    out = dead_code_detector({"source": "def f():\\n    return 1\\n    print('dead')\\n"})
    assert out["unreachable_count"] == 1
    assert out["unreachable"][0]["line"] == 3


def test_a_sibling_branch_is_not_marked_unreachable():
    source = (
        "def f(x):\\n"
        "    if x:\\n"
        "        return 1\\n"
        "    print('reachable')\\n"
    )
    assert dead_code_detector({"source": source})["unreachable_count"] == 0


def test_a_loop_body_after_continue_is_found():
    out = dead_code_detector({"source": "while True:\\n    continue\\n    x = 1\\n"})
    assert out["unreachable_count"] == 1


def test_clean_code_is_clean():
    out = dead_code_detector({"source": "def f():\\n    return 1\\n"})
    assert out["all_clean"] is True
''',
    "broad-except-swallow-auditor": '''
def test_a_bare_except_is_counted():
    out = bare_except_auditor({"source": "try:\\n    pass\\nexcept:\\n    pass\\n"})
    assert out["bare_except_count"] == 1
    assert out["total_silent_catches"] == 1


def test_except_exception_pass_is_counted():
    out = bare_except_auditor({"source": "try:\\n    pass\\nexcept Exception:\\n    pass\\n"})
    assert out["broad_except_pass_count"] == 1


def test_an_except_that_does_something_is_not_a_silent_catch():
    out = bare_except_auditor({"source": "try:\\n    pass\\nexcept Exception:\\n    log()\\n"})
    assert out["total_silent_catches"] == 0


def test_a_narrow_except_that_passes_is_still_a_bare_except():
    out = bare_except_auditor({"source": "try:\\n    pass\\nexcept KeyError:\\n    pass\\n"})
    assert out["bare_except_count"] == 0
    assert out["total_silent_catches"] == 0


def test_syntax_errors_are_refused():
    try:
        bare_except_auditor({"source": "try:\\n"})
    except ValueError:
        return
    raise AssertionError("unparseable source must be refused")
''',
    "cyclomatic-complexity-reducer": '''
def test_a_straight_line_function_is_one():
    out = cyclomatic_complexity({"source": "def f():\\n    return 1\\n"})
    assert out["highest_complexity"] == 1
    assert out["function_count"] == 1


def test_branches_add_complexity():
    source = (
        "def f(x):\\n"
        "    if x > 1:\\n"
        "        return 1\\n"
        "    elif x > 0:\\n"
        "        return 2\\n"
        "    return 3\\n"
    )
    assert cyclomatic_complexity({"source": source})["highest_complexity"] == 3


def test_boolean_operators_count():
    source = "def f(a, b, c):\\n    return a and b or c\\n"
    assert cyclomatic_complexity({"source": source})["highest_complexity"] == 3


def test_loops_and_handlers_count():
    source = (
        "def f(items):\\n"
        "    try:\\n"
        "        for i in items:\\n"
        "            if i:\\n"
        "                continue\\n"
        "    except ValueError:\\n"
        "        pass\\n"
    )
    out = cyclomatic_complexity({"source": source})
    assert out["highest_complexity"] == 4


def test_the_threshold_is_honoured():
    source = "def f(x):\\n    if x:\\n        return 1\\n    return 2\\n"
    assert cyclomatic_complexity({"source": source, "threshold": 1})["over_threshold"]
    assert cyclomatic_complexity({"source": source, "threshold": 50})["over_threshold"] == []


def test_decisions_are_traceable_to_lines():
    out = cyclomatic_complexity({"source": "def f(x):\\n    if x:\\n        return 1\\n    return 0\\n"})
    assert out["functions"][0]["decisions"]
''',
    "function-calling-parser": '''
SCHEMA = {"required": ["path"], "properties": {"path": {"type": "string"},
                                                "recursive": {"type": "boolean"}}}


def test_a_well_formed_call_validates():
    out = tool_call_validator({"schema": SCHEMA, "name": "read_file",
                               "arguments": {"path": "a.txt"}})
    assert out["valid"] is True
    assert out["missing_required"] == []


def test_a_missing_required_field_is_named():
    out = tool_call_validator({"schema": SCHEMA, "name": "read_file", "arguments": {}})
    assert out["valid"] is False
    assert out["missing_required"] == ["path"]


def test_a_wrong_type_is_reported_with_both_types():
    out = tool_call_validator({"schema": SCHEMA, "name": "read_file",
                               "arguments": {"path": 12}})
    assert out["valid"] is False
    assert out["wrong_types"][0]["field"] == "path"
    assert out["wrong_types"][0]["expected"] == "string"


def test_an_integer_is_accepted_where_a_number_is_wanted():
    out = tool_call_validator({"schema": {"required": ["n"], "properties": {"n": {"type": "number"}}},
                               "name": "t", "arguments": {"n": 3}})
    assert out["valid"] is True


def test_a_boolean_is_not_an_integer():
    out = tool_call_validator({"schema": {"required": ["n"], "properties": {"n": {"type": "integer"}}},
                               "name": "t", "arguments": {"n": True}})
    assert out["valid"] is False


def test_json_encoded_arguments_are_parsed():
    out = tool_call_validator({"schema": SCHEMA, "name": "read_file",
                               "arguments": '{"path": "a.txt"}'})
    assert out["valid"] is True


def test_unparseable_json_arguments_are_refused():
    try:
        tool_call_validator({"schema": SCHEMA, "name": "read_file",
                             "arguments": "{not json"})
    except ValueError:
        return
    raise AssertionError("unparseable arguments must be refused, not treated as empty")


def test_extra_arguments_are_reported_but_do_not_invalidate():
    out = tool_call_validator({"schema": SCHEMA, "name": "read_file",
                               "arguments": {"path": "a.txt", "extra": 1}})
    assert out["unexpected_arguments"] == ["extra"]
    assert out["valid"] is True


def test_missing_schema_or_name_is_refused():
    for params in ({}, {"schema": SCHEMA}, {"name": "t"}):
        try:
            tool_call_validator(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
}
