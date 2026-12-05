"""The shapes a small local model actually writes for a tool call.

Every case here is a reply that was measured on this box and lost by the
previous parser: the model named the right tool, pointed at the right file and
wrote the right edit, and the loop still reported NOT_FIXED because the text
around it was not canonical JSON.
"""

from __future__ import annotations

from saleha.core.loop.agentic_loop import AgentLoop, _parse_defect_hint
from saleha.core.loop.lenient_json import (
    balanced_objects,
    extract_call_object,
    loads_lenient,
)
from saleha.core.skills.tool_calling import ToolDispatcher


def test_tool_name_as_json_key_is_parsed() -> None:
    # The exact shape qwen3.5:9b sent four times in a row on a three-line bug,
    # with a tab-indented search block taken straight from the file.
    reply = (
        '```tool_call\n{"patch_file": {"path": "fizz.py", '
        '"search": "\\treturn [str(i) for i in range(1, n + 1) if i % 3 == 0]", '
        '"replace": "\\tif n:\\n\\t\\treturn []"}}\n```'
    )
    call = AgentLoop._parse_call(reply)
    assert call is not None
    name, args = call
    assert name == "patch_file"
    assert args["path"] == "fizz.py"
    assert "range(1, n + 1)" in args["search"]


def test_python_dict_literal_with_single_quotes_is_parsed() -> None:
    reply = "```tool_call\n{'tool': 'read_file', 'args': {'path': 'fizz.py'}}\n```"
    assert AgentLoop._parse_call(reply) == ("read_file", {"path": "fizz.py"})


def test_trailing_comma_is_tolerated_as_a_python_literal() -> None:
    # A trailing comma is not valid JSON, but it is an unambiguous Python dict
    # literal, so the intent is recovered instead of costing a step.
    reply = '```tool_call\n{"tool": "read_file", "args": {"path": "a.py",},}\n```'
    assert AgentLoop._parse_call(reply) == ("read_file", {"path": "a.py"})


def test_canonical_shape_still_wins_first() -> None:
    reply = '```tool_call\n{"tool": "patch_file", "args": {"path": "a.py", "search": "x", "replace": "y"}}\n```'
    assert AgentLoop._parse_call(reply) == (
        "patch_file", {"path": "a.py", "search": "x", "replace": "y"})


def test_raw_newlines_inside_a_string_are_tolerated() -> None:
    reply = (
        '```tool_call\n{"tool": "patch_file", "args": {"path": "a.py", '
        '"search": "def f():\n    return 1", "replace": "def f():\n    return 2"}}\n```'
    )
    call = AgentLoop._parse_call(reply)
    assert call is not None
    assert call[1]["search"] == "def f():\n    return 1"


def test_triple_quoted_value_is_tolerated() -> None:
    reply = (
        '```tool_call\n{"tool": "patch_file", "args": {"path": "a.py", '
        '"search": """def f():\n    """doc"""\n    return 1""", "replace": "x"}}\n```'
    )
    call = AgentLoop._parse_call(reply)
    assert call is not None
    assert "return 1" in call[1]["search"]


def test_yaml_style_name_and_arguments_block() -> None:
    reply = (
        "```python\n"
        "tool_call:\n"
        "  name: read_file\n"
        '  arguments: {"path": "src/requests/utils.py"}\n'
        "```"
    )
    assert AgentLoop._parse_call(reply) == (
        "read_file", {"path": "src/requests/utils.py"})


def test_bare_object_inside_prose_is_parsed() -> None:
    reply = 'I will check the file first.\n{"tool": "read_file", "args": {"path": "app.py"}}'
    assert AgentLoop._parse_call(reply) == ("read_file", {"path": "app.py"})


def test_nested_tool_call_key_is_unwrapped() -> None:
    reply = '{"tool_call": {"tool": "list_dir", "args": {"path": "."}}}'
    assert AgentLoop._parse_call(reply) == ("list_dir", {"path": "."})


def test_xml_tool_call_still_parses() -> None:
    reply = '<tool_call>{"name": "read_file", "arguments": {"path": "a.py"}}</tool_call>'
    assert AgentLoop._parse_call(reply) == ("read_file", {"path": "a.py"})


def test_single_key_form_with_extra_args_level_is_unwrapped() -> None:
    reply = '{"patch_file": {"args": {"path": "a.py", "search": "x", "replace": "y"}}}'
    assert AgentLoop._parse_call(reply) == (
        "patch_file", {"path": "a.py", "search": "x", "replace": "y"})


def test_prose_without_any_object_returns_none() -> None:
    assert AgentLoop._parse_call("I will start by listing all the files now.") is None


def test_payload_key_is_not_mistaken_for_a_tool() -> None:
    assert AgentLoop._parse_call('{"result": {"items": []}}') is None
    assert AgentLoop._parse_call('{"finish": "done"}') is None
    assert AgentLoop._parse_call('{"error": {"message": "boom"}}') is None


def test_python_literal_is_never_executed(tmp_path) -> None:
    # ast.literal_eval parses literals only: a call expression must be refused,
    # not evaluated.
    marker = tmp_path / "pwned.txt"
    reply = "{'tool': __import__('pathlib').Path(%r).touch()}" % str(marker)
    assert extract_call_object(reply) is None
    assert not marker.exists()


def test_balanced_objects_ignores_braces_inside_strings() -> None:
    text = 'prefix {"tool": "a", "args": {"search": "x } y"}} suffix'
    objects = balanced_objects(text)
    assert objects
    assert objects[0] == '{"tool": "a", "args": {"search": "x } y"}}'


def test_loads_lenient_rejects_non_dict_json() -> None:
    assert loads_lenient("[1, 2, 3]") is None
    assert loads_lenient("") is None


def test_dispatcher_accepts_the_same_shapes() -> None:
    # The server-side dispatcher used a narrower parser than the agent loop;
    # both must accept the same reply.
    reply = '```tool_call\n{"read_file": {"path": "fizz.py"}}\n```'
    call = ToolDispatcher().parse_tool_call(reply)
    assert call is not None
    assert call.tool_name == "read_file"
    assert call.arguments == {"path": "fizz.py"}


def test_defect_hint_names_each_structural_problem() -> None:
    assert "empty" in _parse_defect_hint("").lower()
    assert "no JSON object" in _parse_defect_hint("I will now list the files.")
    assert "never closes" in _parse_defect_hint('{"tool": "read_file", "args": {"path": "a"}')
    assert "not valid JSON" in _parse_defect_hint('```tool_call\n{"tool": "read_file", "args": }\n```')
    assert "named a tool" in _parse_defect_hint('{"args": {"path": "a.py"}}')
