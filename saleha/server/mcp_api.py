"""
HTTP routes for MCP servers: add, install (from Saleha's catalog or the
official MCP Registry), start, stop, remove, and call a tool.

Starting a server runs a program on the engine's computer, so every change is
admin-only; calling a tool of a running server is open to any signed-in user.
"""

from __future__ import annotations

import atexit
import shlex
import urllib.parse
from typing import Any, Dict

from saleha.core.platform.mcp_runtime import MCPError, ServerConfig, mcp_manager, result_text

atexit.register(mcp_manager.stop_all)


def _status_of(name: str) -> Dict[str, Any]:
    return next((s for s in mcp_manager.status() if s["name"] == name), {})


def _args(value: Any) -> list:
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str) and value.strip():
        return shlex.split(value, posix=True)
    return []


def handle_get(handler: Any, path: str, parsed: urllib.parse.ParseResult) -> bool:
    if path == "/api/mcp/installed":
        handler._send_json(200, {"servers": mcp_manager.status()})
        return True
    if path == "/api/mcp/updates":
        from saleha.core.platform.mcp_registry import check_updates
        handler._send_json(200, {"updates": check_updates(mcp_manager.status())})
        return True
    if path == "/api/mcp/registry":
        from saleha.core.platform.mcp_registry import search
        q = urllib.parse.parse_qs(parsed.query)
        try:
            handler._send_json(200, search((q.get("q") or [""])[0], (q.get("cursor") or [""])[0]))
        except MCPError as err:
            handler._send_json(502, {"error": str(err)})
        return True
    return False


def handle_post(handler: Any, path: str, parsed: urllib.parse.ParseResult, payload: Dict[str, Any]) -> bool:
    if not path.startswith("/api/mcp/"):
        return False

    if path == "/api/mcp/call":
        try:
            res = mcp_manager.call(str(payload.get("name", "")), str(payload.get("tool", "")), payload.get("arguments") or {})
        except MCPError as err:
            handler._send_json(400, {"error": str(err)})
            return True
        handler._send_json(200, {"result": res, "text": result_text(res), "is_error": bool(res.get("isError"))})
        return True

    if path not in ("/api/mcp/add", "/api/mcp/install", "/api/mcp/install_registry", "/api/mcp/remove",
                    "/api/mcp/start", "/api/mcp/stop", "/api/mcp/update"):
        return False
    if not handler._is_admin(parsed):
        handler._reject_forbidden()
        return True

    name = str(payload.get("name", "")).strip()
    try:
        if path == "/api/mcp/add":
            cfg = ServerConfig(
                name=name, transport=str(payload.get("transport") or "stdio"),
                command=str(payload.get("command") or "").strip(), args=_args(payload.get("args")),
                env={str(k): str(v) for k, v in (payload.get("env") or {}).items()},
                url=str(payload.get("url") or "").strip(),
                headers={str(k): str(v) for k, v in (payload.get("headers") or {}).items()},
                description=str(payload.get("description") or ""), source="custom",
            )
            mcp_manager.add(cfg)
        elif path == "/api/mcp/install":
            cfg = mcp_manager.install_from_catalog(str(payload.get("catalog") or name),
                                                   {str(k): str(v) for k, v in (payload.get("env") or {}).items()})
            name = cfg.name
        elif path == "/api/mcp/install_registry":
            from saleha.core.platform.mcp_registry import build_config, local_name_for
            entry = payload.get("entry") or {}
            values = {str(k): str(v) for k, v in (payload.get("values") or {}).items()}
            option = int(payload.get("option", 0))
            cfg = build_config(entry, option, name or local_name_for(entry.get("name", "")), values)
            cfg.registry_version = str(entry.get("version") or "")
            cfg.registry_option = option
            cfg.registry_values = values
            mcp_manager.add(cfg)
            name = cfg.name
        elif path == "/api/mcp/remove":
            mcp_manager.remove(name)
            handler._send_json(200, {"removed": name})
            return True
        elif path == "/api/mcp/stop":
            handler._send_json(200, {"stopped": mcp_manager.stop(name), "server": _status_of(name)})
            return True
        elif path == "/api/mcp/update":
            mcp_manager.update(name)
            handler._send_json(200, {"server": _status_of(name)})
            return True

        if path == "/api/mcp/start" or payload.get("start"):
            mcp_manager.start(name)
    except MCPError as err:
        handler._send_json(400, {"error": str(err), "server": _status_of(name)})
        return True
    except (TypeError, ValueError) as err:
        handler._send_json(400, {"error": f"Bad request: {err}"})
        return True
    handler._send_json(200, {"server": _status_of(name)})
    return True
