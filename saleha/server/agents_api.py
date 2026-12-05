"""
HTTP routes for making and installing agents and tools, and running a tool.

Agents: create, edit, duplicate, delete (custom ones only) and install from a
pasted file or a URL. Tools: add an HTTP API as a tool, delete it, and run any
registered tool with arguments. Changing agents or tools and running a tool by
hand are admin-only; listing is open to any signed-in user.
"""

from __future__ import annotations

import urllib.parse
from typing import Any, Dict, Optional

from saleha.core.platform.agent_store import (
    AgentStore,
    AgentStoreError,
    markdown_of,
    profile_detail,
)
from saleha.core.skills.custom_tools import CustomToolError, CustomToolStore, HttpToolSpec

_tool_store: Optional[CustomToolStore] = None


def tool_store() -> CustomToolStore:
    global _tool_store
    if _tool_store is None:
        from saleha.core.skills.tool_calling import global_tool_registry
        _tool_store = CustomToolStore(global_tool_registry)
        _tool_store.load_all()
    return _tool_store


def agent_store() -> AgentStore:
    from saleha.core.platform.agent_profile_loader import profile_registry
    return AgentStore(profile_registry)


def handle_get(handler: Any, path: str, parsed: urllib.parse.ParseResult) -> bool:
    if path == "/api/agents/detail":
        from saleha.core.platform.agent_profile_loader import profile_registry
        agent_id = (urllib.parse.parse_qs(parsed.query).get("id") or [""])[0]
        p = next((x for x in profile_registry.list_profiles() if x.id == agent_id), None)
        if p is None:
            handler._send_json(404, {"error": f"No agent '{agent_id}'."})
        else:
            handler._send_json(200, {"agent": profile_detail(p), "markdown": markdown_of(p)})
        return True
    if path == "/api/tools/custom":
        handler._send_json(200, {"tools": tool_store().list()})
        return True
    if path == "/api/agents/skill":
        from saleha.core.platform.agent_store import AgentStoreError
        agent_id = (urllib.parse.parse_qs(parsed.query).get("id") or [""])[0]
        try:
            handler._send_json(200, {"skill": agent_store().export_skill(agent_id)})
        except AgentStoreError as err:
            handler._send_json(404, {"error": str(err)})
        return True
    return False


AGENT_WRITES = ("/api/agents/create", "/api/agents/update", "/api/agents/delete", "/api/agents/install", "/api/agents/duplicate",
                "/api/agents/skill/import")
TOOL_WRITES = ("/api/tools/custom/add", "/api/tools/custom/delete", "/api/tools/run")


def handle_post(handler: Any, path: str, parsed: urllib.parse.ParseResult, payload: Dict[str, Any]) -> bool:
    if path not in AGENT_WRITES and path not in TOOL_WRITES:
        return False
    if not handler._is_admin(parsed):
        handler._reject_forbidden()
        return True

    if path in AGENT_WRITES:
        store = agent_store()
        try:
            if path == "/api/agents/create":
                p = store.create(payload)
            elif path == "/api/agents/update":
                p = store.update(str(payload.get("id", "")), payload)
            elif path == "/api/agents/duplicate":
                p = store.duplicate(str(payload.get("id", "")), str(payload.get("name") or ""))
            elif path == "/api/agents/install":
                p = store.install(str(payload.get("markdown") or ""), str(payload.get("url") or ""), str(payload.get("id") or ""))
            elif path == "/api/agents/skill/import":
                p = store.import_skill(str(payload.get("markdown") or ""), str(payload.get("url") or ""), str(payload.get("id") or ""))
            else:
                store.delete(str(payload.get("id", "")))
                handler._send_json(200, {"deleted": payload.get("id")})
                return True
        except AgentStoreError as err:
            handler._send_json(400, {"error": str(err)})
            return True
        handler._send_json(200, {"agent": profile_detail(p)})
        return True

    tools = tool_store()
    try:
        if path == "/api/tools/custom/add":
            spec = HttpToolSpec(
                name=str(payload.get("name") or "").strip(), description=str(payload.get("description") or "").strip(),
                url=str(payload.get("url") or "").strip(), method=str(payload.get("method") or "GET"),
                headers={str(k): str(v) for k, v in (payload.get("headers") or {}).items()},
                params=list(payload.get("params") or []),
            )
            tools.add(spec)
            handler._send_json(200, {"tool": spec.public()})
        elif path == "/api/tools/custom/delete":
            tools.delete(str(payload.get("name") or ""))
            handler._send_json(200, {"deleted": payload.get("name")})
        else:
            from saleha.core.skills.tool_calling import global_tool_registry
            name = str(payload.get("name") or "")
            if global_tool_registry.get(name) is None:
                handler._send_json(404, {"error": f"No tool '{name}'."})
                return True
            res = global_tool_registry.execute(name, **(payload.get("arguments") or {}))
            handler._send_json(200, {"ok": res.success, "output": res.output, "error": res.error})
    except CustomToolError as err:
        handler._send_json(400, {"error": str(err)})
    except TypeError as err:
        handler._send_json(400, {"error": f"Bad arguments: {err}"})
    return True
