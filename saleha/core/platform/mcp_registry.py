"""
Search the official MCP Registry (registry.modelcontextprotocol.io) and turn an
entry into a server config Saleha can start.

Each registry entry offers one or more ways to run it:
- a package (npm via `npx`, PyPI via `uvx`, or a Docker image) run over stdio;
- a remote endpoint (Streamable HTTP).

Values the server needs (environment variables, headers such as an API key,
and arguments like a folder path) are listed so the app can ask for them;
`build_config` fills them in. An option whose runner is not installed here
(no `uvx`, no `docker`) is marked unavailable with the reason, not hidden.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.platform.mcp_runtime import MCPError, ServerConfig

REGISTRY_URL = "https://registry.modelcontextprotocol.io/v0/servers"
CACHE_SECONDS = 600
_cache: Dict[Tuple[str, str], Tuple[float, Dict[str, Any]]] = {}
_cache_lock = threading.Lock()
_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


def _var(item: Dict[str, Any], kind: str) -> Dict[str, Any]:
    return {
        "name": item.get("name") or item.get("valueHint") or "value",
        "kind": kind,
        "description": item.get("description") or "",
        "required": bool(item.get("isRequired")),
        "secret": bool(item.get("isSecret")),
        "default": item.get("default") or "",
    }


def _args(items: List[Dict[str, Any]], inputs: List[Dict[str, Any]]) -> List[str]:
    """Registry arguments -> argv. A value the user must give becomes `{name}`."""
    out: List[str] = []
    for a in items or []:
        value = a.get("value")
        if value is None:
            value = a.get("default")
        if value is None:
            hint = a.get("valueHint") or a.get("name") or "value"
            if a.get("isRequired") or a.get("type") == "positional":
                inputs.append(_var({**a, "name": hint}, "arg"))
                value = "{" + hint + "}"
            else:
                continue
        if a.get("type") == "named" and a.get("name"):
            out.extend([a["name"], str(value)])
        else:
            out.append(str(value))
    return out


def _option_from_package(pkg: Dict[str, Any]) -> Dict[str, Any]:
    kind = pkg.get("registryType") or ""
    ident = pkg.get("identifier") or ""
    version = pkg.get("version") or ""
    transport = (pkg.get("transport") or {}).get("type") or "stdio"
    inputs: List[Dict[str, Any]] = [_var(e, "env") for e in pkg.get("environmentVariables") or []]
    runtime_args = _args(pkg.get("runtimeArguments") or [], inputs)
    package_args = _args(pkg.get("packageArguments") or [], inputs)
    if kind == "npm":
        command, args = "npx", (runtime_args or ["-y"]) + [f"{ident}@{version}" if version else ident] + package_args
    elif kind == "pypi":
        command, args = "uvx", runtime_args + [f"{ident}=={version}" if version else ident] + package_args
    elif kind == "oci":
        env_flags = [x for e in inputs if e["kind"] == "env" for x in ("-e", e["name"])]
        command, args = "docker", ["run", "-i", "--rm", *env_flags, *runtime_args, f"{ident}:{version}" if version else ident, *package_args]
    else:
        command, args = "", []
    available, reason = True, ""
    if transport != "stdio":
        available, reason = False, f"This package uses the '{transport}' transport, which Saleha does not start locally yet."
    elif not command:
        available, reason = False, f"Unknown package type '{kind}'."
    elif not shutil.which(command):
        available, reason = False, f"`{command}` is not installed on the engine's computer."
    return {"kind": kind or "package", "label": f"{kind} {ident}", "transport": "stdio", "command": command, "args": args,
            "url": "", "inputs": inputs, "available": available, "reason": reason}


def _option_from_remote(rem: Dict[str, Any]) -> Dict[str, Any]:
    rtype = rem.get("type") or ""
    inputs: List[Dict[str, Any]] = []
    headers: Dict[str, str] = {}
    for h in rem.get("headers") or []:
        hname = h.get("name")
        if not hname:
            continue
        template = h.get("value") or "{" + hname + "}"
        headers[hname] = template
        # Ask for what goes into the template ("Bearer {api_key}" asks for api_key).
        for ph in _PLACEHOLDER.findall(template) or [hname]:
            inputs.append(_var({**h, "name": ph}, "header"))
    ok = rtype == "streamable-http"
    return {"kind": "remote", "label": f"remote {rem.get('url', '')}", "transport": "http", "command": "", "args": [],
            "url": rem.get("url") or "", "headers": headers, "inputs": inputs, "available": ok,
            "reason": "" if ok else f"The '{rtype}' remote transport is not supported yet (only Streamable HTTP)."}


def normalize(entry: Dict[str, Any]) -> Dict[str, Any]:
    srv = entry.get("server") or entry
    options = [_option_from_package(p) for p in srv.get("packages") or []] + [_option_from_remote(r) for r in srv.get("remotes") or []]
    return {
        "name": srv.get("name") or "",
        "title": srv.get("title") or srv.get("name", "").split("/")[-1],
        "description": srv.get("description") or "",
        "version": srv.get("version") or "",
        "repository": (srv.get("repository") or {}).get("url") or "",
        "website": srv.get("websiteUrl") or "",
        "options": options,
    }


def search(query: str = "", cursor: str = "", limit: int = 30, timeout: float = 60.0) -> Dict[str, Any]:
    """One page of registry results (latest versions only), cached for 10 minutes."""
    key = (query.strip().lower(), cursor)
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    params = {"limit": str(max(1, min(limit, 100))), "version": "latest"}
    if query.strip():
        params["search"] = query.strip()
    if cursor:
        params["cursor"] = cursor
    url = f"{REGISTRY_URL}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise MCPError(f"The MCP Registry could not be reached: {getattr(exc, 'reason', exc)}") from exc
    result = {
        "servers": [normalize(e) for e in data.get("servers") or []],
        "next_cursor": (data.get("metadata") or {}).get("nextCursor") or "",
    }
    with _cache_lock:
        _cache[key] = (time.time(), result)
    return result



def build_config(entry: Dict[str, Any], option_index: int, local_name: str, values: Optional[Dict[str, str]] = None) -> ServerConfig:
    """Fill in the person's values and return a config ready for MCPManager.add."""
    values = {k: v for k, v in (values or {}).items() if v is not None and str(v) != ""}
    options = entry.get("options") or []
    if not 0 <= option_index < len(options):
        raise MCPError("Pick one of the ways to run this server.")
    opt = options[option_index]
    if not opt.get("available"):
        raise MCPError(opt.get("reason") or "This option cannot run here.")
    missing = [i["name"] for i in opt.get("inputs") or [] if i["required"] and not values.get(i["name"]) and not i.get("default")]
    if missing:
        raise MCPError(f"Needed: {', '.join(missing)}.")

    def fill(text: str) -> str:
        return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)

    env = {i["name"]: values.get(i["name"]) or i.get("default") for i in opt.get("inputs") or []
           if i["kind"] == "env" and (values.get(i["name"]) or i.get("default"))}
    if opt["transport"] == "http":
        headers = {k: fill(v) for k, v in (opt.get("headers") or {}).items()}
        for k, v in list(headers.items()):
            if _PLACEHOLDER.search(v):
                del headers[k]  # an optional header nobody filled in
        cfg = ServerConfig(name=local_name, transport="http", url=fill(opt["url"]), headers=headers,
                           description=entry.get("description", ""), source=f"registry:{entry.get('name', '')}")
    else:
        args = [fill(a) for a in opt.get("args") or []]
        unfilled = [a for a in args if _PLACEHOLDER.fullmatch(a)]
        if unfilled:
            raise MCPError(f"Needed: {', '.join(a.strip('{}') for a in unfilled)}.")
        cfg = ServerConfig(name=local_name, transport="stdio", command=opt["command"], args=args, env=env,
                           description=entry.get("description", ""), source=f"registry:{entry.get('name', '')}")
    cfg.validate()
    return cfg


def local_name_for(registry_name: str) -> str:
    """'io.github.foo/bar-server' -> 'bar-server' (a valid local server name)."""
    base = registry_name.split("/")[-1].lower()
    base = re.sub(r"[^a-z0-9_-]+", "-", base).strip("-_") or "server"
    return base[:48]


def latest(registry_name: str, timeout: float = 60.0) -> Optional[Dict[str, Any]]:
    """The latest registry entry for one exact server name, if any."""
    try:
        page = search(registry_name, timeout=timeout)
    except MCPError:
        return None  # offline or registry down: no update info, not an error
    for entry in page.get("servers") or []:
        if entry.get("name") == registry_name:
            return entry
    return None


def check_updates(installed: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Which registry-installed servers have a newer version upstream."""
    out = []
    for server in installed:
        source = str(server.get("source") or "")
        if not source.startswith("registry:"):
            continue
        entry = latest(source[len("registry:"):])
        if entry is None:
            continue
        current = str(server.get("registry_version") or "")
        newest = str(entry.get("version") or "")
        out.append({
            "name": server.get("name", ""),
            "title": entry.get("title", ""),
            "current": current,
            "latest": newest,
            "update_available": bool(newest) and newest != current,
        })
    return out
