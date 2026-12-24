"""
A real Model Context Protocol client: starts MCP servers, talks JSON-RPC 2.0 to
them, lists their tools and calls them.

Two transports, as in the MCP spec:

- stdio: the server is a child process; one JSON message per line on its
  stdin/stdout. Anything it prints to stderr is kept (last lines) for errors.
- Streamable HTTP: JSON-RPC is POSTed to one URL; the reply is either JSON or a
  text/event-stream whose `data:` lines carry the messages. The server may
  hand out an `Mcp-Session-Id`, which is sent back on every later request.

`MCPManager` keeps the servers a person has added (in ~/.saleha/mcp_servers.json),
the live sessions, and puts every tool of a running server into the global
tool registry as `mcp__<server>__<tool>`, so the rest of Saleha can call it.

Nothing here reports a server as connected unless the `initialize` handshake
actually completed.
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, List, Optional

from saleha.core.platform.path_utils import get_saleha_home

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "saleha", "version": "2.6.0"}

DEFAULT_CONFIG_PATH = str(get_saleha_home() / "mcp_servers.json")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")


class MCPError(Exception):
    """A server could not be started, did not answer, or answered with an error."""


@dataclass
class ServerConfig:
    name: str
    transport: str = "stdio"          # "stdio" or "http"
    command: str = ""
    args: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    url: str = ""
    headers: Dict[str, str] = field(default_factory=dict)
    description: str = ""
    source: str = "custom"            # "custom" or "catalog"
    # Registry installs remember how, so updates rebuild the same option.
    registry_version: str = ""
    registry_option: int = 0
    registry_values: Dict[str, str] = field(default_factory=dict)

    def validate(self) -> None:
        if not NAME_RE.match(self.name or ""):
            raise MCPError("Name must be 1-48 characters: lowercase letters, digits, - or _.")
        if self.transport == "stdio":
            if not self.command.strip():
                raise MCPError("A stdio server needs a command to start it.")
        elif self.transport == "http":
            if not re.match(r"^https?://", self.url or ""):
                raise MCPError("An HTTP server needs a URL starting with http:// or https://.")
        else:
            raise MCPError("Transport must be 'stdio' or 'http'.")

    def public(self) -> Dict[str, Any]:
        """For the app: env values, header values and registry answers (often secrets) are masked."""
        d = asdict(self)
        d["env"] = {k: "••••" for k in self.env}
        d["headers"] = {k: "••••" for k in self.headers}
        d["registry_values"] = {k: "••••" for k in self.registry_values}
        return d


# ---------------------------------------------------------------- transports

class _StdioConnection:
    def __init__(self, cfg: ServerConfig, timeout: float) -> None:
        self.cfg = cfg
        self.timeout = timeout
        self.stderr_tail: Deque[str] = deque(maxlen=40)
        self._pending: Dict[int, "queue.Queue[Dict[str, Any]]"] = {}
        self._lock = threading.Lock()
        self._next_id = 0
        exe = shutil.which(cfg.command) or cfg.command
        env = {**os.environ, **cfg.env}
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        # Run stdio MCP servers (especially `npx`/`npm`) from a clean isolated
        # directory under ~/.saleha/mcp_runtime so npm's arborist never crashes
        # trying to scan a parent pnpm monorepo's node_modules/.npmrc.
        spawn_cwd = get_saleha_home() / "mcp_runtime"
        spawn_cwd.mkdir(parents=True, exist_ok=True)
        try:
            self.proc = subprocess.Popen(
                [exe, *cfg.args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=env, cwd=str(spawn_cwd), creationflags=flags, bufsize=0,
            )
        except OSError as exc:
            raise MCPError(f"Could not start `{cfg.command}`: {exc}") from exc
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        for raw in iter(self.proc.stdout.readline, b""):
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                self.stderr_tail.append(f"(stdout, not JSON) {line[:300]}")
                continue
            if isinstance(msg, dict) and "id" in msg and ("result" in msg or "error" in msg):
                q = self._pending.get(msg["id"])
                if q is not None:
                    q.put(msg)
            # Server-to-client requests and notifications are not needed here.

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        for raw in iter(self.proc.stderr.readline, b""):
            self.stderr_tail.append(raw.decode("utf-8", errors="replace").rstrip()[:500])

    def _send(self, msg: Dict[str, Any]) -> None:
        if self.proc.poll() is not None:
            raise MCPError(f"The server exited (code {self.proc.returncode}). {self.last_error()}")
        assert self.proc.stdin is not None
        try:
            self.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except OSError as exc:
            raise MCPError(f"Could not write to the server: {exc}. {self.last_error()}") from exc

    def request(self, method: str, params: Optional[Dict[str, Any]] = None, timeout: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            self._next_id += 1
            rid = self._next_id
            q: "queue.Queue[Dict[str, Any]]" = queue.Queue()
            self._pending[rid] = q
        try:
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
            deadline = time.time() + (timeout or self.timeout)
            while True:
                try:
                    return q.get(timeout=0.25)
                except queue.Empty:
                    # from None: the empty queue is a polling artefact, not the
                    # cause. The cause is the server exiting or the deadline.
                    if self.proc.poll() is not None:
                        raise MCPError(f"The server exited (code {self.proc.returncode}). {self.last_error()}") from None
                    if time.time() > deadline:
                        raise MCPError(f"No answer to `{method}` within {int(timeout or self.timeout)}s. {self.last_error()}") from None
        finally:
            self._pending.pop(rid, None)

    def notify(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def last_error(self) -> str:
        lines = [ln for ln in self.stderr_tail if ln.strip()]
        return ("Last output: " + " | ".join(lines[-3:])) if lines else ""

    def alive(self) -> bool:
        return self.proc.poll() is None

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
                self.proc.wait(timeout=2)
            except Exception:
                pass
        if self.proc.poll() is None:
            if sys.platform == "win32":
                # npx and friends start a tree; take the whole tree down.
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                    capture_output=True,
                    creationflags=0x08000000,
                    timeout=15,
                )
            else:
                self.proc.kill()


class _HttpConnection:
    def __init__(self, cfg: ServerConfig, timeout: float) -> None:
        self.cfg = cfg
        self.timeout = timeout
        self.session_id = ""
        self._next_id = 0
        self._lock = threading.Lock()
        self.stderr_tail: Deque[str] = deque(maxlen=10)

    def _post(self, body: Dict[str, Any], timeout: float) -> Optional[Dict[str, Any]]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            **self.cfg.headers,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.cfg.url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                ctype = (resp.headers.get("Content-Type") or "").lower()
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", errors="replace")[:300]
            raise MCPError(f"HTTP {err.code} from {self.cfg.url}: {detail}") from err
        except (urllib.error.URLError, OSError) as err:
            raise MCPError(f"Could not reach {self.cfg.url}: {getattr(err, 'reason', err)}") from err
        if "id" not in body:
            return None  # a notification: 202 Accepted, no body
        if "text/event-stream" in ctype:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    try:
                        msg = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    if isinstance(msg, dict) and msg.get("id") == body["id"]:
                        return msg
            raise MCPError(f"The event stream from {self.cfg.url} had no answer to `{body['method']}`.")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as err:
            raise MCPError(f"{self.cfg.url} did not answer with JSON: {raw[:200]}") from err

    def request(self, method: str, params: Optional[Dict[str, Any]] = None, timeout: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            self._next_id += 1
            rid = self._next_id
        msg = self._post({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}, timeout or self.timeout)
        assert msg is not None
        return msg

    def notify(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        self._post({"jsonrpc": "2.0", "method": method, "params": params or {}}, self.timeout)

    def last_error(self) -> str:
        return ""

    def alive(self) -> bool:
        return True

    def close(self) -> None:
        if self.session_id:
            try:
                req = urllib.request.Request(self.cfg.url, method="DELETE", headers={"Mcp-Session-Id": self.session_id, **self.cfg.headers})
                urllib.request.urlopen(req, timeout=5).close()
            except Exception:
                pass  # ending the session is a courtesy; the server times it out anyway


# ------------------------------------------------------------------ session

class MCPSession:
    """One initialized connection to one MCP server."""

    def __init__(self, cfg: ServerConfig, timeout: float = 30.0, start_timeout: float = 120.0) -> None:
        self.cfg = cfg
        self.conn = _StdioConnection(cfg, timeout) if cfg.transport == "stdio" else _HttpConnection(cfg, timeout)
        try:
            # The first start of an `npx -y ...` server downloads the package: allow for it.
            init = self._result(self.conn.request("initialize", {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": CLIENT_INFO,
            }, timeout=start_timeout), "initialize")
            self.server_info: Dict[str, Any] = init.get("serverInfo") or {}
            self.protocol_version: str = init.get("protocolVersion") or ""
            self.capabilities: Dict[str, Any] = init.get("capabilities") or {}
            self.instructions: str = init.get("instructions") or ""
            self.conn.notify("notifications/initialized")
            # Servers that offer tools declare the capability (MCP spec).
            self.tools: List[Dict[str, Any]] = self.list_tools() if "tools" in self.capabilities else []
        except Exception:
            self.conn.close()
            raise

    @staticmethod
    def _result(msg: Dict[str, Any], method: str) -> Dict[str, Any]:
        if "error" in msg:
            err = msg["error"] or {}
            raise MCPError(f"`{method}` failed: {err.get('message', err)}")
        return msg.get("result") or {}

    def list_tools(self) -> List[Dict[str, Any]]:
        tools: List[Dict[str, Any]] = []
        cursor = None
        for _ in range(50):  # pagination, bounded
            params = {"cursor": cursor} if cursor else {}
            res = self._result(self.conn.request("tools/list", params), "tools/list")
            tools.extend(res.get("tools") or [])
            cursor = res.get("nextCursor")
            if not cursor:
                break
        return tools

    def call_tool(self, name: str, arguments: Dict[str, Any], timeout: Optional[float] = None) -> Dict[str, Any]:
        return self._result(self.conn.request("tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout), "tools/call")

    def close(self) -> None:
        self.conn.close()


def result_text(result: Dict[str, Any]) -> str:
    """The text an MCP tool result carries (text parts joined; other parts named)."""
    parts = []
    for item in result.get("content") or []:
        kind = item.get("type")
        if kind == "text":
            parts.append(item.get("text", ""))
        elif kind == "resource":
            res = item.get("resource") or {}
            parts.append(res.get("text") or f"[resource {res.get('uri', '')}]")
        else:
            parts.append(f"[{kind} content]")
    if not parts and result.get("structuredContent") is not None:
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False))
    return "\n".join(parts)


# ------------------------------------------------------------------ manager

class MCPManager:
    def __init__(self, config_path: str = DEFAULT_CONFIG_PATH) -> None:
        self.config_path = config_path
        self._lock = threading.RLock()
        self._sessions: Dict[str, MCPSession] = {}
        self._errors: Dict[str, str] = {}
        self._auto_attempted = False

    def _parse_entry(self, name: str, item: Dict[str, Any]) -> Optional[ServerConfig]:
        try:
            transport = item.get("transport")
            if not transport:
                transport = "http" if item.get("url") else "stdio"
            cfg = ServerConfig(
                name=name,
                transport=transport,
                command=str(item.get("command") or ""),
                args=[str(a) for a in item.get("args") or []],
                env={str(k): str(v) for k, v in (item.get("env") or {}).items()},
                url=str(item.get("url") or ""),
                headers={str(k): str(v) for k, v in (item.get("headers") or {}).items()},
                description=str(item.get("description") or ""),
                source=str(item.get("source") or "custom"),
                registry_version=str(item.get("registry_version") or ""),
                registry_option=int(item.get("registry_option") or 0),
                registry_values={str(k): str(v) for k, v in (item.get("registry_values") or {}).items()},
            )
            return cfg
        except Exception:
            return None

    # ---- stored servers
    def _load(self) -> Dict[str, ServerConfig]:
        out: Dict[str, ServerConfig] = {}
        # 1. Primary config path (~/.saleha/mcp_servers.json)
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, list):
                for item in raw:
                    if isinstance(item, dict) and "name" in item:
                        cfg = self._parse_entry(item["name"], item)
                        if cfg:
                            out[cfg.name] = cfg
            elif isinstance(raw, dict):
                servers = raw.get("mcpServers") if "mcpServers" in raw else raw
                if isinstance(servers, dict):
                    for name, item in servers.items():
                        if isinstance(item, dict):
                            cfg = self._parse_entry(name, item)
                            if cfg:
                                out[cfg.name] = cfg
        except (OSError, json.JSONDecodeError):
            pass

        # 2. Workspace mcp_config.json / .mcp_config.json (only when using default global config path)
        if self.config_path == DEFAULT_CONFIG_PATH:
            for candidate in ("mcp_config.json", ".mcp_config.json", os.path.join(".saleha", "mcp_config.json")):
                if os.path.isfile(candidate):
                    try:
                        with open(candidate, "r", encoding="utf-8") as fh:
                            raw = json.load(fh)
                        servers = raw.get("mcpServers") if (isinstance(raw, dict) and "mcpServers" in raw) else raw
                        if isinstance(servers, dict):
                            for name, item in servers.items():
                                if isinstance(item, dict) and name not in out:
                                    cfg = self._parse_entry(name, item)
                                    if cfg:
                                        out[cfg.name] = cfg
                        elif isinstance(servers, list):
                            for item in servers:
                                if isinstance(item, dict) and "name" in item and item["name"] not in out:
                                    cfg = self._parse_entry(item["name"], item)
                                    if cfg:
                                        out[cfg.name] = cfg
                    except (OSError, json.JSONDecodeError):
                        continue
        return out

    def mount_omni_tools(self) -> None:
        """Mount omni-domain tools into the global tool registry under first-class definitions."""
        from saleha.core.skills.omni_tools import register_omni_tools
        from saleha.core.skills.tool_calling import global_tool_registry
        register_omni_tools(global_tool_registry)

    def _save(self, servers: Dict[str, ServerConfig]) -> None:
        os.makedirs(os.path.dirname(self.config_path) or ".", exist_ok=True)
        tmp = f"{self.config_path}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump([asdict(c) for c in servers.values()], fh, indent=2)
        os.replace(tmp, self.config_path)

    def add(self, cfg: ServerConfig, replace: bool = False) -> ServerConfig:
        cfg.validate()
        with self._lock:
            servers = self._load()
            if cfg.name in servers and not replace:
                raise MCPError(f"A server named '{cfg.name}' is already added.")
            servers[cfg.name] = cfg
            self._save(servers)
        return cfg

    def install_from_catalog(self, name: str, env: Optional[Dict[str, str]] = None) -> ServerConfig:
        from saleha.core.platform.mcp_hub import mcp_hub
        spec = mcp_hub.get_server(name)
        if spec is None:
            raise MCPError(f"'{name}' is not in the catalog.")
        cfg = ServerConfig(name=spec.name, transport="http" if spec.transport == "sse" and spec.url else "stdio",
                           command=spec.command, args=list(spec.args), env={**spec.env, **(env or {})},
                           url=spec.url or "", description=spec.description, source="catalog")
        return self.add(cfg)

    def remove(self, name: str) -> None:
        self.stop(name)
        with self._lock:
            servers = self._load()
            if name not in servers:
                raise MCPError(f"No server named '{name}'.")
            del servers[name]
            self._save(servers)
            self._errors.pop(name, None)

    def update(self, name: str) -> ServerConfig:
        """Re-install a registry server at its latest version, same option and answers.

        A server that was running is restarted so the new code takes effect.
        """
        from saleha.core.platform import mcp_registry as reg
        with self._lock:
            cfg = self._load().get(name)
            if cfg is None:
                raise MCPError(f"No server named '{name}'.")
            if not cfg.source.startswith("registry:"):
                raise MCPError("Only registry servers update this way; re-add others by hand.")
            was_running = name in self._sessions and self._sessions[name].conn.alive()
        entry = reg.latest(cfg.source[len("registry:"):])
        if entry is None:
            raise MCPError("The registry could not be reached, or the server left it.")
        values = {**cfg.registry_values, **cfg.env}
        try:
            new = reg.build_config(entry, cfg.registry_option, name, values)
        except (MCPError, IndexError):
            # from None: the actionable message is the one below. The underlying
            # build error names an internal detail the user cannot act on.
            raise MCPError("The latest version changed how this server starts; remove and install it again.") from None
        new.source = cfg.source
        new.registry_version = str(entry.get("version") or "")
        new.registry_option = cfg.registry_option
        new.registry_values = dict(values)
        if was_running:
            self.stop(name)
        self.add(new, replace=True)
        if was_running:
            self.start(name)
        return new

    # ---- running
    def start_auto(self) -> List[str]:
        """Start the servers named in `SALEHA_MCP_AUTOSTART`, at most once per process.

        The variable holds comma-separated server names, or `all` for every
        configured server. Unset or empty means off (the default, so plain
        runs and tests never spawn a server). With the variable set, the
        attempt happens on the first call only; a server that fails to start
        keeps its real error in `status()` and is not retried, and an unknown
        name becomes a visible error entry instead of a silent no-op. Returns
        the names that are actually running -- never what was merely asked for.
        """
        raw = os.environ.get("SALEHA_MCP_AUTOSTART", "").strip()
        if not raw:
            return []
        with self._lock:
            if self._auto_attempted:
                return [n for n, s in self._sessions.items() if s.conn.alive()]
            self._auto_attempted = True
            servers = self._load()
        if raw.lower() in ("1", "all"):
            names = list(servers)
        else:
            names = [n.strip() for n in raw.split(",") if n.strip()]
        started: List[str] = []
        for name in names:
            session = self._sessions.get(name)
            if session is not None and session.conn.alive():
                started.append(name)
                continue
            if name not in servers:
                with self._lock:
                    self._errors[name] = (
                        "SALEHA_MCP_AUTOSTART names a server that is not in the config."
                    )
                continue
            try:
                self.start(name)
            except MCPError:
                continue  # start() already recorded the real error
            started.append(name)
        return started

    def start(self, name: str) -> MCPSession:
        with self._lock:
            cfg = self._load().get(name)
            if cfg is None:
                raise MCPError(f"No server named '{name}'.")
            old = self._sessions.pop(name, None)
        if old:
            self._unregister_tools(name)
            old.close()
        try:
            session = MCPSession(cfg)
        except MCPError as exc:
            self._errors[name] = str(exc)
            raise
        with self._lock:
            self._sessions[name] = session
            self._errors.pop(name, None)
        self._register_tools(name, session)
        return session

    def stop(self, name: str) -> bool:
        with self._lock:
            session = self._sessions.pop(name, None)
        if session is None:
            return False
        self._unregister_tools(name)
        session.close()
        return True

    def stop_all(self) -> None:
        for name in list(self._sessions):
            self.stop(name)

    def session(self, name: str) -> MCPSession:
        s = self._sessions.get(name)
        if s is None or not s.conn.alive():
            raise MCPError(f"'{name}' is not running. Start it first.")
        return s

    def call(self, name: str, tool: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        return self.session(name).call_tool(tool, arguments, timeout=120)

    def status(self) -> List[Dict[str, Any]]:
        out = []
        seen = set()
        for name, cfg in sorted(self._load().items()):
            seen.add(name)
            s = self._sessions.get(name)
            live = s if (s is not None and s.conn.alive()) else None
            running = live is not None
            out.append({
                **cfg.public(),
                "running": running,
                "server_info": live.server_info if live else None,
                "tools": [{"name": t.get("name"), "description": t.get("description", ""), "inputSchema": t.get("inputSchema") or {}}
                          for t in (live.tools if live else [])],
                "error": self._errors.get(name, "") if not running else "",
                "log": list(s.conn.stderr_tail)[-10:] if s else [],
            })
        # Errors recorded for names that are not in the config (for example a
        # typo in SALEHA_MCP_AUTOSTART) must be visible here, not swallowed.
        for name in sorted(self._errors):
            if name in seen:
                continue
            out.append({
                "name": name, "transport": "", "command": "", "args": [], "env": {},
                "url": "", "headers": {}, "description": "", "source": "",
                "registry_version": "", "registry_option": 0, "registry_values": {},
                "running": False, "server_info": None, "tools": [],
                "error": self._errors[name], "log": [],
            })
        return out

    # ---- tool registry
    @staticmethod
    def registry_name(server: str, tool: str) -> str:
        return f"mcp__{server}__{tool}"

    def _register_tools(self, server: str, session: MCPSession) -> None:
        from saleha.core.skills.tool_calling import (
            ToolDefinition,
            ToolParameter,
            global_tool_registry,
        )
        for tool in session.tools:
            tname = tool.get("name") or ""
            schema = tool.get("inputSchema") or {}
            required = set(schema.get("required") or [])
            params = [ToolParameter(name=k, type=str((v or {}).get("type") or "string"), description=str((v or {}).get("description") or ""),
                                    required=k in required) for k, v in (schema.get("properties") or {}).items()]

            def handler(_server: str = server, _tool: str = tname, **kwargs: Any) -> str:
                res = self.call(_server, _tool, kwargs)
                text = result_text(res)
                if res.get("isError"):
                    raise RuntimeError(text or "the tool reported an error")
                return text

            global_tool_registry.register(ToolDefinition(
                name=self.registry_name(server, tname),
                description=f"[MCP {server}] {tool.get('description', '')}".strip(),
                parameters=params, handler=handler,
            ))

    def _unregister_tools(self, server: str) -> None:
        from saleha.core.skills.tool_calling import global_tool_registry
        prefix = f"mcp__{server}__"
        for t in list(global_tool_registry.list_tools()):
            if t.name.startswith(prefix):
                global_tool_registry.unregister(t.name)


mcp_manager = MCPManager()
