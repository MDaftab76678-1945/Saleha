"""Saleha Tools: Universal CLI-Anything Bridge (`CLIAnythingBridgeTool`).

Discovers local installed CLI executables, parses `--help` output into
structured MCP-compatible JSON schemas (subcommands, flags, value options),
and executes allowlisted non-destructive subcommands safely without shell=True.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from saleha.tools.base import BaseTool, ToolResult

DEFAULT_DISCOVERY_CLIS: Tuple[str, ...] = (
    "git",
    "rg",
    "pytest",
    "python",
    "ruff",
    "ollama",
    "cargo",
    "docker",
    "gh",
    "node",
)

_DESTRUCTIVE_FLAG_TOKENS: Tuple[str, ...] = (
    "--force",
    "-f",
    "--hard",
    "--no-verify",
    "--delete",
    "--prune",
    "reset",
    "clean",
    "rm",
    "rmdir",
    "del",
    "erase",
    "format",
    "mkfs",
    "shutdown",
    "reboot",
)

_SHELL_META_RE = re.compile(r"[;&|`$<>]")
_OPTION_LINE_RE = re.compile(
    r"^\s{1,8}(?:(-[A-Za-z0-9]),?\s+)?(--[A-Za-z0-9][A-Za-z0-9_-]*)(?:[=\s]+(<[^>]+>|[A-Z][A-Z0-9_-]{1,20}))?\s+(.*)$"
)
_SUBCMD_LINE_RE = re.compile(r"^\s{2,6}([a-z][a-z0-9_-]{1,24})\s{2,}(.+)$")


def parse_help_to_schema(cli_name: str, help_text: str) -> Dict[str, Any]:
    """Parse `--help` output into a structured MCP-compatible tool schema."""
    subcommands: List[Dict[str, str]] = []
    options: List[Dict[str, Any]] = []
    seen_opts: set[str] = set()
    seen_subs: set[str] = set()

    for line in (help_text or "").splitlines():
        opt_m = _OPTION_LINE_RE.match(line)
        if opt_m:
            short_flag, long_flag, arg_hint, desc = opt_m.groups()
            if long_flag not in seen_opts:
                seen_opts.add(long_flag)
                options.append({
                    "short": short_flag or "",
                    "flag": long_flag,
                    "type": "string" if arg_hint else "boolean",
                    "arg_hint": arg_hint or "",
                    "description": desc.strip()[:160],
                })
            continue

        sub_m = _SUBCMD_LINE_RE.match(line)
        if sub_m:
            sub_name, desc = sub_m.groups()
            if sub_name not in seen_subs and not sub_name.startswith("-"):
                seen_subs.add(sub_name)
                subcommands.append({"name": sub_name, "description": desc.strip()[:140]})

    props: Dict[str, Any] = {
        "args": {
            "type": "array",
            "items": {"type": "string"},
            "description": f"Argument list passed directly to {cli_name} (shell=False).",
        }
    }
    for opt in options[:25]:
        prop_name = opt["flag"].lstrip("-").replace("-", "_")
        props[prop_name] = {
            "type": opt["type"],
            "description": opt["description"] or f"CLI flag {opt['flag']}",
        }

    return {
        "name": f"cli_{cli_name.replace('-', '_')}",
        "cli": cli_name,
        "subcommands": subcommands[:30],
        "options": options[:30],
        "inputSchema": {
            "type": "object",
            "properties": props,
            "required": ["args"],
        },
    }


def _check_safe_args(cli_name: str, args: Sequence[str], allow_mutating: bool) -> Optional[str]:
    """Reject shell injection chars and destructive flags before spawning."""
    for raw in args:
        token = str(raw)
        if _SHELL_META_RE.search(token):
            return f"Refused shell metacharacter in argument: {token!r}"
        lowered = token.lower().strip()
        if not allow_mutating and lowered in _DESTRUCTIVE_FLAG_TOKENS:
            return f"Refused potentially destructive token '{token}' for '{cli_name}'."
    if not allow_mutating and cli_name.lower() == "git":
        joined = " ".join(str(a).lower() for a in args)
        for blocked in ("push --force", "reset --hard", "clean -", "branch -d", "checkout ."):
            if blocked in joined:
                return f"Refused destructive git subcommand '{blocked}'."
    return None


class CLIAnythingBridgeTool(BaseTool):
    """Discover local CLI `--help` contracts into MCP schemas and run commands safely."""

    name = "cli_anything_bridge"
    description = (
        "Discover installed CLI tools (--help -> MCP JSON schema) and run "
        "sandbox-checked subcommands without shell=True."
    )
    tags = ["cli", "mcp", "automation", "tools"]
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["discover", "inspect", "execute"],
                "description": "Operation mode: discover installed CLIs, inspect one CLI schema, or execute safely.",
            },
            "cli": {
                "type": "string",
                "description": "CLI executable name (e.g. git, rg, pytest, ruff).",
            },
            "clis": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional list of CLI names for discover mode.",
            },
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Argument vector for execute mode.",
            },
            "cwd": {
                "type": "string",
                "description": "Working directory inside workspace.",
            },
            "timeout_sec": {
                "type": "number",
                "description": "Execution timeout in seconds (default 15).",
            },
            "allow_mutating": {
                "type": "boolean",
                "description": "Allow non-read-only CLI flags (default False).",
            },
        },
        "required": ["action"],
    }

    def _inspect_cli(self, cli_name: str, timeout_sec: float = 5.0) -> Dict[str, Any]:
        exe = shutil.which(cli_name)
        if not exe:
            return {"cli": cli_name, "installed": False, "executable": None, "schema": None}
        help_text = ""
        try:
            proc = subprocess.run(
                [exe, "--help"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                timeout=timeout_sec,
            )
            help_text = (proc.stdout or proc.stderr or "").strip()
        except Exception as exc:
            return {
                "cli": cli_name,
                "installed": True,
                "executable": exe,
                "error": str(exc),
                "schema": parse_help_to_schema(cli_name, ""),
            }
        return {
            "cli": cli_name,
            "installed": True,
            "executable": exe,
            "schema": parse_help_to_schema(cli_name, help_text),
        }

    def execute(self, **kwargs: Any) -> ToolResult:
        action = str(kwargs.get("action", "")).strip().lower()
        timeout_sec = float(kwargs.get("timeout_sec", 15.0))

        if action == "discover":
            targets = kwargs.get("clis") or list(DEFAULT_DISCOVERY_CLIS)
            results = [self._inspect_cli(str(name), timeout_sec=min(5.0, timeout_sec)) for name in targets]
            installed = [r for r in results if r.get("installed")]
            return ToolResult(
                success=True,
                data={
                    "discovered_count": len(installed),
                    "total_checked": len(results),
                    "clis": results,
                },
            )

        cli_name = str(kwargs.get("cli", "")).strip()
        if not cli_name:
            return ToolResult(success=False, error="Parameter 'cli' is required for inspect/execute.")

        if action == "inspect":
            info = self._inspect_cli(cli_name, timeout_sec=min(8.0, timeout_sec))
            if not info.get("installed"):
                return ToolResult(success=False, error=f"CLI '{cli_name}' is not installed on PATH.", data=info)
            return ToolResult(success=True, data=info)

        if action != "execute":
            return ToolResult(success=False, error=f"Unsupported action '{action}'. Use discover, inspect, or execute.")

        exe = shutil.which(cli_name)
        if not exe:
            return ToolResult(success=False, error=f"CLI '{cli_name}' is not installed on PATH.")

        raw_args = kwargs.get("args")
        if not isinstance(raw_args, list):
            return ToolResult(success=False, error="Parameter 'args' must be a list of strings for execute.")
        args = [str(a) for a in raw_args]

        allow_mutating = bool(kwargs.get("allow_mutating", False))
        safety_err = _check_safe_args(cli_name, args, allow_mutating=allow_mutating)
        if safety_err:
            return ToolResult(success=False, error=safety_err)

        ws_root = Path(os.getcwd()).resolve()
        cwd_raw = kwargs.get("cwd")
        cwd = Path(cwd_raw).resolve() if cwd_raw else ws_root
        try:
            cwd.relative_to(ws_root)
        except ValueError:
            return ToolResult(success=False, error=f"Working directory '{cwd}' escapes workspace root '{ws_root}'.")
        if not cwd.is_dir():
            return ToolResult(success=False, error=f"Working directory does not exist: {cwd}")

        try:
            proc = subprocess.run(
                [exe, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(cwd),
                shell=False,
                timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired:
            return ToolResult(success=False, error=f"Command '{cli_name}' timed out after {timeout_sec}s.")
        except OSError as exc:
            return ToolResult(success=False, error=f"Failed to run '{cli_name}': {exc}")

        return ToolResult(
            success=(proc.returncode == 0),
            data={
                "cli": cli_name,
                "executable": exe,
                "args": args,
                "returncode": proc.returncode,
                "stdout": (proc.stdout or "")[:8000],
                "stderr": (proc.stderr or "")[:4000],
            },
            error=None if proc.returncode == 0 else f"'{cli_name}' exited with code {proc.returncode}.",
        )
