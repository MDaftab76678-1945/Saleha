"""
File and code tools the agents were promised: every built-in agent profile
lists `read_file`, `write_file`, `search_repo` and friends in allowed_tools,
but the registry never had them -- so agents invented arguments for tools
that did not exist and every run failed. These are the real ones, with the
exact names and plain schemas the profiles expect.
"""

from __future__ import annotations

import os
import re
from typing import Any

MAX_READ = 8000
MAX_HITS = 30
TEXT_EXTS = (".py", ".md", ".json", ".yaml", ".yml", ".txt", ".sql", ".toml",
             ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".xml", ".ini",
             ".cfg", ".log", ".java", ".c", ".h", ".cpp", ".go", ".rs")


class FileToolError(Exception):
    pass


def _resolve(path: str) -> str:
    path = (path or "").strip().strip("\"'")
    if not path:
        raise FileToolError("Give a file path.")
    return os.path.abspath(os.path.expanduser(path))


def read_file(path: str, head: int = 0, tail: int = 0) -> str:
    """Read a text file, optionally only its first/last N lines."""
    full = _resolve(path)
    if not os.path.isfile(full):
        raise FileToolError(f"No such file: {path}")
    try:
        with open(full, "r", encoding="utf-8", errors="strict") as fh:
            lines = fh.readlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise FileToolError(f"Could not read {path}: {exc}") from exc
    if head and head > 0:
        lines = lines[:head]
    elif tail and tail > 0:
        lines = lines[-tail:]
    text = "".join(lines)
    if len(text) > MAX_READ:
        text = text[:MAX_READ] + f"\n... [cut at {MAX_READ} chars]"
    return text or "(empty file)"


def write_file(path: str, content: str) -> str:
    """Create or overwrite a text file (parent folders are made)."""
    from saleha.core.harness.approval_gate import approve
    if not approve("file_write", f"Write file: {(path or '')[:120]}"):
        raise FileToolError("Execution Blocked: human approval denied/required.")
    full = _resolve(path)
    try:
        os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(content or "")
    except OSError as exc:
        raise FileToolError(f"Could not write {path}: {exc}") from exc
    return f"Wrote {len(content or '')} characters to {full}."


def list_dir(path: str = ".") -> str:
    """Files and folders in one directory, [FILE]/[DIR] prefixed."""
    full = _resolve(path or ".")
    if not os.path.isdir(full):
        raise FileToolError(f"No such folder: {path}")
    try:
        entries = sorted(os.listdir(full))
    except OSError as exc:
        raise FileToolError(f"Could not list {path}: {exc}") from exc
    lines = []
    for name in entries[:200]:
        tag = "[DIR]" if os.path.isdir(os.path.join(full, name)) else "[FILE]"
        lines.append(f"{tag} {name}")
    if len(entries) > 200:
        lines.append(f"... and {len(entries) - 200} more")
    return "\n".join(lines) or "(empty folder)"


def search_repo(pattern: str, root: str = ".") -> str:
    """Regex-search text files under a folder. Same engine as file_search."""
    try:
        rx = re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise FileToolError(f"Bad pattern: {exc}") from exc
    base = _resolve(root or ".")
    if not os.path.isdir(base):
        raise FileToolError(f"No such folder: {root}")
    matches = []
    for dirpath, dirnames, files in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__", ".venv")]
        for name in files:
            if not name.lower().endswith(TEXT_EXTS):
                continue
            full = os.path.join(dirpath, name)
            try:
                with open(full, "r", encoding="utf-8", errors="ignore") as fh:
                    for no, line in enumerate(fh, 1):
                        if rx.search(line):
                            matches.append(f"{full}:{no}: {line.strip()[:200]}")
                            if len(matches) >= MAX_HITS:
                                break
            except OSError:
                continue
            if len(matches) >= MAX_HITS:
                break
        if len(matches) >= MAX_HITS:
            break
    if not matches:
        return f"No matches for '{pattern}' under '{root}'."
    return "\n".join(matches)


def run_code(code: str, language: str = "python") -> str:
    """Run code in the engine sandbox (docker first, subprocess fallback)."""
    from saleha.core.harness.approval_gate import approve
    from saleha.core.sandbox.hardened_sandbox import HardenedSandboxEngine
    if not approve("run_code", f"Run {language} code ({len(code or '')} chars)"):
        raise FileToolError("Execution Blocked: human approval denied/required.")
    if not (code or "").strip():
        raise FileToolError("No code given.")
    try:
        result = HardenedSandboxEngine(prefer_docker=True).execute_code(
            code, language=language or "python", timeout=30)
    except Exception as exc:
        raise FileToolError(f"Sandbox failed: {exc}") from exc
    out = (result.output or "")[:4000]
    if not result.success:
        raise FileToolError(f"{result.error or 'failed'}\n{out}".strip()[:4000])
    return out or "(no output)"


FILE_TOOLS = ("read_file", "write_file", "list_dir", "search_repo", "run_code")


def register_file_tools(registry: Any) -> None:
    """Add the file/code tools to a ToolRegistry. Import-time safe everywhere."""
    from saleha.core.skills.tool_calling import ToolDefinition, ToolParameter

    registry.register(ToolDefinition(
        name="read_file", description="Read a text file. Optional head/tail line counts.",
        parameters=[ToolParameter("path", "string", "File path.", required=True),
                    ToolParameter("head", "integer", "First N lines only.", required=False),
                    ToolParameter("tail", "integer", "Last N lines only.", required=False)],
        handler=lambda path, head=0, tail=0: read_file(path, head, tail)))
    registry.register(ToolDefinition(
        name="write_file", description="Create or overwrite a text file. Asks first in chat.",
        parameters=[ToolParameter("path", "string", "File path.", required=True),
                    ToolParameter("content", "string", "Full file content.", required=True)],
        handler=lambda path, content: write_file(path, content)))
    registry.register(ToolDefinition(
        name="list_dir", description="List one folder, [FILE]/[DIR] prefixed.",
        parameters=[ToolParameter("path", "string", "Folder path.", required=False)],
        handler=lambda path=".": list_dir(path)))
    registry.register(ToolDefinition(
        name="search_repo", description="Regex-search text files under a folder.",
        parameters=[ToolParameter("pattern", "string", "Regex pattern.", required=True),
                    ToolParameter("root", "string", "Folder to search.", required=False)],
        handler=lambda pattern, root=".": search_repo(pattern, root)))
    registry.register(ToolDefinition(
        name="run_code", description="Run code in the engine sandbox. Asks first in chat.",
        parameters=[ToolParameter("code", "string", "Code to run.", required=True),
                    ToolParameter("language", "string", "Language.", required=False)],
        handler=lambda code, language="python": run_code(code, language)))


__all__: list = ["FILE_TOOLS", "FileToolError", "list_dir", "read_file", "register_file_tools",
                 "run_code", "search_repo", "write_file"]
