"""Native tool-calling gateway (OpenAI-compatible function calling).

Small local models work best with Saleha's fenced ``tool_call`` block, so that
remains the default protocol. Frontier OpenAI-compatible endpoints (Groq,
DeepSeek, OpenRouter, OpenAI, vLLM, LM Studio) also accept a real ``tools``
array and reply with structured ``tool_calls``; this module builds those
request definitions and normalizes the reply into a provider-agnostic shape:

    [{"id": "call_1", "name": "read_file", "arguments": {"path": "a.py"},
      "parse_error": ""}]

A malformed JSON arguments string is reported with ``parse_error`` instead of
silently becoming an empty argument dict that runs the wrong call.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)


def _schema(properties: Dict[str, Any], required: Sequence[str]) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


NATIVE_TOOL_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "list_dir": {
        "description": "List entries of a directory in the repository.",
        "parameters": _schema(
            {"path": {"type": "string", "description": "Directory path; '.' for repo root"}},
            ["path"],
        ),
    },
    "read_file": {
        "description": "Read a text file, optionally a line range.",
        "parameters": _schema(
            {
                "path": {"type": "string"},
                "start_line": {"type": "integer", "minimum": 1},
                "end_line": {"type": "integer", "minimum": 1},
            },
            ["path"],
        ),
    },
    "get_file_outline": {
        "description": "List top-level definitions and line ranges of a Python file.",
        "parameters": _schema({"path": {"type": "string"}}, ["path"]),
    },
    "search_repo": {
        "description": "Search repository file contents with a regular expression.",
        "parameters": _schema({"pattern": {"type": "string"}}, ["pattern"]),
    },
    "find_symbols": {
        "description": "Find definitions of a function or class by name.",
        "parameters": _schema({"symbol_name": {"type": "string"}}, ["symbol_name"]),
    },
    "find_references": {
        "description": "Find call sites and usages of a symbol.",
        "parameters": _schema({"symbol": {"type": "string"}}, ["symbol"]),
    },
    "patch_file": {
        "description": "Apply an exact search/replace edit to a file.",
        "parameters": _schema(
            {
                "path": {"type": "string"},
                "search": {"type": "string"},
                "replace": {"type": "string"},
            },
            ["path", "search", "replace"],
        ),
    },
    "write_file": {
        "description": "Write full content to a file.",
        "parameters": _schema(
            {"path": {"type": "string"}, "content": {"type": "string"}},
            ["path", "content"],
        ),
    },
    "run_tests": {
        "description": "Run the project's test command, optionally narrowed to a target.",
        "parameters": _schema({"target": {"type": "string"}}, []),
    },
    "run_code": {
        "description": "Execute a Python snippet in the sandbox.",
        "parameters": _schema({"code": {"type": "string"}}, ["code"]),
    },
    "spawn_subagents": {
        "description": "Delegate independent read-only investigations to parallel child agents.",
        "parameters": _schema(
            {
                "tasks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "task_id": {"type": "string"},
                            "goal": {"type": "string"},
                            "allow_write": {"type": "boolean"},
                            "allowed_tools": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                        "required": ["goal"],
                    },
                },
            },
            ["tasks"],
        ),
    },
}


def openai_tools(tool_names: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
    """Build an OpenAI ``tools`` array for the requested (or all known) tools."""
    names = list(tool_names) if tool_names is not None else list(NATIVE_TOOL_SCHEMAS)
    result: List[Dict[str, Any]] = []
    for name in names:
        spec = NATIVE_TOOL_SCHEMAS.get(name)
        if spec is None:
            continue
        result.append({
            "type": "function",
            "function": {
                "name": name,
                "description": spec["description"],
                "parameters": spec["parameters"],
            },
        })
    return result


def normalize_openai_tool_calls(message: Any) -> List[Dict[str, Any]]:
    """Normalize ``message.tool_calls`` from an OpenAI-compatible reply."""
    if not isinstance(message, dict):
        return []
    raw_calls = message.get("tool_calls")
    if not isinstance(raw_calls, list):
        return []
    normalized: List[Dict[str, Any]] = []
    for index, raw in enumerate(raw_calls):
        if not isinstance(raw, dict):
            continue
        function = raw.get("function")
        if not isinstance(function, dict):
            continue
        name = str(function.get("name") or "").strip()
        if not name:
            continue
        raw_args = function.get("arguments")
        arguments: Any = {}
        parse_error = ""
        if isinstance(raw_args, dict):
            arguments = raw_args
        elif raw_args is None or raw_args == "":
            arguments = {}
        elif isinstance(raw_args, str):
            try:
                parsed = json.loads(raw_args)
            except json.JSONDecodeError as exc:
                parse_error = f"invalid JSON tool arguments: {exc}"
                logger.warning("native tool call %s has invalid arguments: %s",
                               name, exc)
                parsed = {}
            arguments = parsed if isinstance(parsed, dict) else {}
            if not parse_error and not isinstance(parsed, dict):
                parse_error = "tool arguments JSON was not an object"
        else:
            parse_error = "tool arguments had an unsupported type"
        normalized.append({
            "id": str(raw.get("id") or f"call_{index + 1}"),
            "name": name,
            "arguments": arguments,
            "parse_error": parse_error,
        })
    return normalized


def to_prompt_block(tool_call: Dict[str, Any]) -> str:
    """Render one normalized call as the fenced block AgentLoop already parses."""
    name = str(tool_call.get("name") or "")
    args = tool_call.get("arguments")
    if not isinstance(args, dict):
        args = {}
    payload = json.dumps({"tool": name, "args": args}, ensure_ascii=True)
    fence = "`" * 3
    return f"{fence}tool_call\n{payload}\n{fence}"
