"""
Tools people add themselves: an HTTP API call described by a URL, a method and
its parameters. Saved in ~/.saleha/custom_tools.json and put into the global
tool registry, so agents (and the Run button in the app) can call them like any
built-in tool.

`{name}` in the URL is replaced by that argument (URL-encoded). Other arguments
go in the query string for GET/DELETE and in a JSON body for POST/PUT/PATCH.
The reply body is the tool's output; a 4xx/5xx reply makes the call fail with
the status and the start of the body.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from saleha.core.skills.tool_calling import ToolDefinition, ToolParameter, ToolRegistry

from saleha.core.platform.path_utils import get_saleha_home

DEFAULT_PATH = str(get_saleha_home() / "custom_tools.json")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
MAX_OUTPUT = 20_000
TYPES = ("string", "integer", "number", "boolean", "object", "array")


class CustomToolError(Exception):
    pass


@dataclass
class HttpToolSpec:
    name: str
    description: str
    url: str
    method: str = "GET"
    headers: Dict[str, str] = field(default_factory=dict)
    params: List[Dict[str, Any]] = field(default_factory=list)  # {name, type, description, required}

    def validate(self) -> None:
        if not NAME_RE.match(self.name or ""):
            raise CustomToolError("Tool name: lowercase letters, digits and _, starting with a letter.")
        if not (self.description or "").strip():
            raise CustomToolError("Describe what the tool does: agents read this to decide when to use it.")
        if not re.match(r"^https?://", self.url or ""):
            raise CustomToolError("The URL must start with http:// or https://.")
        if self.method.upper() not in METHODS:
            raise CustomToolError(f"Method must be one of {', '.join(METHODS)}.")
        seen = set()
        for p in self.params:
            pname = str(p.get("name") or "")
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,47}$", pname) or pname in seen:
                raise CustomToolError(f"Bad or repeated parameter name: '{pname}'.")
            if str(p.get("type") or "string") not in TYPES:
                raise CustomToolError(f"Parameter '{pname}': type must be one of {', '.join(TYPES)}.")
            seen.add(pname)
        for ph in re.findall(r"\{([^{}]+)\}", self.url):
            if ph not in seen:
                raise CustomToolError(f"The URL uses {{{ph}}} but there is no parameter named '{ph}'.")

    def public(self) -> Dict[str, Any]:
        d = asdict(self)
        d["headers"] = {k: "••••" for k in self.headers}  # often an API key
        return d


def call_http_tool(spec: HttpToolSpec, args: Dict[str, Any], timeout: float = 30.0) -> str:
    method = spec.method.upper()
    used = set()

    def sub(m: "re.Match[str]") -> str:
        key = m.group(1)
        used.add(key)
        if key not in args:
            raise CustomToolError(f"Missing argument '{key}'.")
        return urllib.parse.quote(str(args[key]), safe="")

    url = re.sub(r"\{([^{}]+)\}", sub, spec.url)
    rest = {k: v for k, v in args.items() if k not in used}
    data = None
    headers = {"User-Agent": "saleha-custom-tool", **spec.headers}
    if method in ("GET", "DELETE"):
        if rest:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode({k: v if isinstance(v, str) else json.dumps(v) for k, v in rest.items()})
    else:
        data = json.dumps(rest).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(MAX_OUTPUT).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        raise CustomToolError(f"HTTP {err.code}: {err.read(500).decode('utf-8', errors='replace')}") from err
    except (urllib.error.URLError, OSError) as err:
        raise CustomToolError(f"Could not reach {url}: {getattr(err, 'reason', err)}") from err


class CustomToolStore:
    def __init__(self, registry: ToolRegistry, path: str = DEFAULT_PATH) -> None:
        self.registry = registry
        self.path = path

    def _load(self) -> List[HttpToolSpec]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return []
        out = []
        for item in raw if isinstance(raw, list) else []:
            try:
                out.append(HttpToolSpec(**{k: v for k, v in item.items() if k in HttpToolSpec.__dataclass_fields__}))
            except TypeError:
                continue
        return out

    def _save(self, specs: List[HttpToolSpec]) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump([asdict(s) for s in specs], fh, indent=2)
        os.replace(tmp, self.path)

    def _register(self, spec: HttpToolSpec) -> None:
        params = [ToolParameter(name=str(p["name"]), type=str(p.get("type") or "string"),
                                description=str(p.get("description") or ""), required=bool(p.get("required", True)))
                  for p in spec.params]
        self.registry.register(ToolDefinition(
            name=spec.name, description=f"[HTTP {spec.method.upper()}] {spec.description}",
            parameters=params, handler=lambda **kw: call_http_tool(spec, kw)))

    def load_all(self) -> int:
        n = 0
        for spec in self._load():
            if self.registry.get(spec.name) is None:
                self._register(spec)
                n += 1
        return n

    def list(self) -> List[Dict[str, Any]]:
        return [s.public() for s in self._load()]

    def add(self, spec: HttpToolSpec) -> HttpToolSpec:
        spec.method = spec.method.upper()
        spec.validate()
        specs = self._load()
        if self.registry.get(spec.name) is not None or any(s.name == spec.name for s in specs):
            raise CustomToolError(f"A tool named '{spec.name}' already exists.")
        specs.append(spec)
        self._save(specs)
        self._register(spec)
        return spec

    def delete(self, name: str) -> None:
        specs = self._load()
        if not any(s.name == name for s in specs):
            raise CustomToolError(f"No custom tool '{name}'. Built-in and MCP tools cannot be deleted here.")
        self._save([s for s in specs if s.name != name])
        self.registry.unregister(name)
