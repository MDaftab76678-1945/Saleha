"""Lenient extraction of one tool call from a small model's reply.

Local models do not reliably emit canonical JSON. Every fallback here exists
because a real reply was measured to lose an otherwise correct intent:

* ``{"patch_file": {"path": ..., "search": ...}}`` -- the tool name used as the
  JSON *key* with the arguments nested inside it. Measured qwen3.5:9b on a
  three-line bug: four replies in a row took this shape, none could be parsed,
  the run hit its parse-retry limit and reported NOT_FIXED with the right file
  and the right edit sitting in the text.
* ``{'tool': 'patch_file', 'args': {...}}`` -- a Python dict literal with single
  quotes, which ``json.loads`` rejects but ``ast.literal_eval`` reads safely.
* raw newlines and tabs inside a JSON string, triple-quoted values, and an
  optional markdown fence that starts on the same line as the payload.

Nothing here executes the reply: only ``json.loads`` and
``ast.literal_eval`` (which parses literals and cannot run code or names).
"""

from __future__ import annotations

import ast
import json
import re
from typing import Dict, Final, List, Optional, Tuple

#: Keys a model may use to name the tool it wants to call.
NAME_KEYS: Final[Tuple[str, ...]] = (
    "tool", "name", "action", "tool_name", "toolName", "function", "function_name",
)

#: Keys a model may use to carry the arguments object.
ARGS_KEYS: Final[Tuple[str, ...]] = (
    "args", "arguments", "argument", "parameters", "params", "action_input", "input",
)

#: Single-key objects whose key must not be mistaken for a tool name.
_NOT_A_TOOL: Final[frozenset] = frozenset({
    "error", "result", "data", "output", "message", "response", "content", "text",
    "args", "arguments", "parameters", "tool_call", "tool_calls", "finish", "reason",
    "thought", "thoughts", "analysis", "status", "detail", "details", "value",
})

#: A tool name is a lowercase identifier, sometimes dotted or hyphenated
#: (``mcp.files.read``). Used only to decide whether a lone key is a tool.
_TOOL_NAME_RE: Final = re.compile(r"^[a-z][a-z0-9_]{1,40}(?:[.\-][a-z0-9_]{1,40})*$")

#: A Python triple-quoted value where JSON wants a string. Measured
#: (qwen2.5-coder:3b, `saleha fix` on a real bug): four replies in a row were
#: ``"search": """def discount(...):\n    """Docstring."""\n ..."""``, the run hit
#: the parse-retry limit and ended with nothing fixed. The closing quotes are
#: the ones followed by the next key or the closing brace, so a docstring
#: inside the value does not end it early.
_TRIPLE_QUOTED_VALUE: Final = re.compile(
    r':\s*"""(.*?)"""(?=\s*(?:,\s*"[A-Za-z_]\w*"\s*:|\}))', re.DOTALL)


def triple_quoted_to_json(payload: str) -> str:
    """Turn ``key: \"\"\"value\"\"\"`` into ``key: "value"`` so json can read it."""
    return _TRIPLE_QUOTED_VALUE.sub(lambda m: ": " + json.dumps(m.group(1)), payload)


def escape_raw_controls(payload: str) -> str:
    """Escape newlines and tabs that sit inside a double-quoted string.

    Quote state is tracked so separators between fields are left untouched.
    """
    out: List[str] = []
    in_string = False
    escaped = False
    for ch in payload:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            continue
        if ch == '"':
            in_string = not in_string
            out.append(ch)
            continue
        if in_string and ch == "\n":
            out.append("\\n")
            continue
        if in_string and ch == "\r":
            continue
        if in_string and ch == "\t":
            out.append("\\t")
            continue
        out.append(ch)
    return "".join(out)


def _literal_dict(payload: str) -> Optional[Dict]:
    """Read a Python dict literal (single quotes, True/False/None) without running it."""
    try:
        value = ast.literal_eval(payload.strip())
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def loads_lenient(payload: str) -> Optional[Dict]:
    """Parse a model-written JSON object, tolerating the shapes models produce.

    Measured against a real repo bug: a `patch_file` call whose `search` value
    spanned several source lines was rejected outright, costing a step, because
    `json.loads` forbids a literal newline inside a string and the model wrote
    exactly what it saw in the file. The same call with escaped newlines parses
    fine. Multi-line `search` text is the natural shape for the one tool that
    matters most here, so rejecting it penalises the model for being literal
    rather than for being wrong. Strict parsing is tried first and the
    fallbacks only run after it fails, so a well-formed payload is never
    reinterpreted.
    """
    if not payload or not payload.strip():
        return None
    try:
        parsed = json.loads(payload)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    for candidate in (payload, triple_quoted_to_json(payload)):
        try:
            parsed = json.loads(escape_raw_controls(candidate))
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    # A Python literal, which small models emit constantly.
    return _literal_dict(payload)


def balanced_objects(text: str) -> List[str]:
    """Return every brace-balanced ``{...}`` substring, longest first.
    String quotes are tracked so a brace inside a string does not end a span."""
    found: List[str] = []
    start = -1
    depth = 0
    in_string = False
    quote = ""
    escaped = False
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                in_string = False
            continue
        if ch in ("'", '"'):
            in_string = True
            quote = ch
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
            continue
        if ch == "}" and depth:
            depth -= 1
            if depth == 0 and start >= 0:
                found.append(text[start:i + 1])
                start = -1
    found.sort(key=len, reverse=True)
    return found


def _fenced_bodies(text: str) -> List[str]:
    """Payloads inside markdown fences, whatever the fence is labelled."""
    bodies: List[str] = []
    for match in re.finditer(r"```[A-Za-z0-9_\-]*[ \t]*\r?\n?(.*?)```", text, re.DOTALL):
        body = match.group(1).strip()
        if body:
            bodies.append(body)
    return bodies


def _from_colon_block(text: str) -> Optional[Dict]:
    """A ``tool_call:`` YAML-ish block: a ``name:`` line plus an ``arguments:`` object.

    Measured: qwen3:8b picks the right tool and the right argument but emits
    neither a JSON object spanning the call nor a fence, so both JSON paths
    miss it. The `arguments:` value is already valid JSON on its own.
    """
    name = re.search(r"^[ \t]*name[ \t]*:[ \t]*['\"]?([\w.\-]+)['\"]?[ \t]*$",
                     text, re.MULTILINE)
    if not name:
        return None
    args_match = re.search(r"^[ \t]*(?:arguments|args)[ \t]*:[ \t]*(\{.*\})[ \t]*$",
                           text, re.MULTILINE | re.DOTALL)
    args = loads_lenient(args_match.group(1)) if args_match else {}
    return {"tool": name.group(1), "arguments": args or {}}


def _name_and_args(data: Dict) -> Optional[Tuple[str, Dict]]:
    """Normalise an already-parsed object into ``(tool_name, arguments)``."""
    if not isinstance(data, dict) or not data:
        return None

    # Some models nest the call one level deeper:
    # {"tool_call": {"tool": ..., "args": ...}}
    for nested_key in ("tool_call", "tool_calls", "function"):
        nested = data.get(nested_key)
        if isinstance(nested, dict) and any(k in nested for k in NAME_KEYS):
            data = nested
            break
        if isinstance(nested, list) and nested and isinstance(nested[0], dict):
            data = nested[0]
            break

    name: Optional[str] = None
    for key in NAME_KEYS:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            name = value.strip()
            break
    args: Optional[Dict] = None
    for key in ARGS_KEYS:
        value = data.get(key)
        if isinstance(value, dict):
            args = value
            break
        if isinstance(value, str) and value.strip().startswith("{"):
            args = loads_lenient(value)
            if args is not None:
                break

    if name is None:
        # The tool name as the JSON key: {"patch_file": {"path": ..., ...}}
        candidates = [(k, v) for k, v in data.items() if isinstance(v, dict)]
        if len(candidates) == 1:
            key, inner = candidates[0]
            if _TOOL_NAME_RE.match(key) and key not in _NOT_A_TOOL:
                name = key
                args = inner
                # {"patch_file": {"args": {...}}} -- unwrap the extra level.
                if args and set(args) <= set(ARGS_KEYS) and isinstance(
                        next(iter(args.values())), dict):
                    args = next(iter(args.values()))

    if not name:
        return None
    return name, args if isinstance(args, dict) else {}


def extract_call_object(text: str) -> Optional[Tuple[str, Dict]]:
    """Find one tool call in ``text`` and return ``(name, arguments)``.

    Tried in order: each fenced payload, the whole text, a ``name:``/
    ``arguments:`` block, then any embedded brace-balanced object. The first
    candidate that names a tool wins.
    """
    if not text:
        return None
    for body in _fenced_bodies(text):
        candidate = loads_lenient(body) or _from_colon_block(body)
        if candidate is None:
            for chunk in balanced_objects(body):
                candidate = loads_lenient(chunk)
                if candidate is not None:
                    break
        parsed = _name_and_args(candidate) if candidate else None
        if parsed:
            return parsed

    whole = loads_lenient(text) or _from_colon_block(text)
    if whole:
        parsed = _name_and_args(whole)
        if parsed:
            return parsed

    for chunk in balanced_objects(text):
        candidate = loads_lenient(chunk)
        if not candidate:
            continue
        parsed = _name_and_args(candidate)
        if parsed:
            return parsed
    return None
