"""
Make, edit, delete and install agents.

An agent is a markdown file with YAML frontmatter, the same format as the
built-in ones in saleha/skills (see agent_profile_loader.py). Agents people make
or install are written to ~/.saleha/agents and only those can be edited or
deleted; the built-in ones are read-only.

Install takes the markdown of an agent: pasted, or downloaded from an http(s)
URL. It is parsed with the same loader before anything is written, so a file
that is not a valid agent is refused instead of half-installed.
"""

from __future__ import annotations

import os
import re
import tempfile
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:  # pragma: no cover - yaml ships with Saleha's deps
    yaml = None

from saleha.core.platform.agent_profile_loader import AgentProfile, AgentProfileRegistry

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
MAX_MARKDOWN = 200_000


class AgentStoreError(Exception):
    pass


def normalise_id(raw: str) -> str:
    s = re.sub(r"[^a-z0-9_]+", "_", (raw or "").strip().lower()).strip("_")
    if s and not s.startswith("agent_"):
        s = f"agent_{s}"
    return s[:63]


def to_markdown(data: Dict[str, Any]) -> str:
    """The agent file for a set of fields."""
    front: Dict[str, Any] = {
        "id": data["id"],
        "name": data["name"],
        "type": "agent_profile",
        "version": str(data.get("version") or "1.0.0"),
        "system_prompt": data.get("system_prompt") or "",
        "goals": [g for g in (data.get("goals") or []) if str(g).strip()],
        "constraints": [c for c in (data.get("constraints") or []) if str(c).strip()],
        "allowed_tools": [t for t in (data.get("allowed_tools") or []) if str(t).strip()],
    }
    routing: Dict[str, Any] = {}
    if data.get("temperature") not in (None, ""):
        routing["temperature"] = float(data["temperature"])
    if data.get("model"):
        routing["model"] = str(data["model"])
    if routing:
        front["llm_routing"] = routing
    if yaml is None:
        raise AgentStoreError("PyYAML is not installed.")
    head = yaml.safe_dump(front, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{head}\n---\n\n{(data.get('body') or '').strip()}\n"


def _parse(markdown: str) -> AgentProfile:
    if len(markdown) > MAX_MARKDOWN:
        raise AgentStoreError("The agent file is too large.")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "agent_upload.md")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(markdown)
        profile = AgentProfileRegistry.parse_profile_file(path)
    if profile is None:
        raise AgentStoreError("Not an agent file: it needs YAML frontmatter between --- lines, with at least an id or a name.")
    return profile


def to_skill_markdown(profile: AgentProfile) -> str:
    """The agent as SKILL.md: the cross-tool standard Claude Code, Copilot
    CLI and OpenCode all read. Name and description up front, instructions
    as the body, so a Saleha agent drops into those tools unchanged."""
    description = (list(profile.goals) or [""])[0].strip()
    if not description:
        first = (profile.system_prompt or "").strip().split("\n")[0]
        description = first[:140]
    if yaml is None:
        raise AgentStoreError("PyYAML is not installed.")
    head = yaml.safe_dump({"name": profile.name, "description": description},
                          sort_keys=False, allow_unicode=True).strip()
    parts = [(profile.system_prompt or "").strip()]
    rest_goals = [g for g in profile.goals if g.strip() and g.strip() != description]
    if rest_goals:
        parts.append("Goals:\n" + "\n".join(f"- {g}" for g in rest_goals))
    if list(profile.constraints):
        parts.append("Constraints:\n" + "\n".join(f"- {c}" for c in profile.constraints))
    if (profile.body or "").strip():
        parts.append(profile.body.strip())
    if list(profile.allowed_tools):
        parts.append(f"Tools: {', '.join(profile.allowed_tools)}")
    body = "\n\n".join(p for p in parts if p)
    return f"---\n{head}\n---\n\n{body}\n"


def parse_skill_markdown(markdown: str) -> Dict[str, Any]:
    """SKILL.md back into agent fields: body becomes the instructions, the
    description becomes the first goal, tools stay listed for reference."""
    if len(markdown) > MAX_MARKDOWN:
        raise AgentStoreError("The skill file is too large.")
    match = re.match(r"\s*---\s*\n(.*?)\n---\s*\n?(.*)$", markdown, re.DOTALL)
    if not match or yaml is None:
        raise AgentStoreError("Not a skill file: it needs a --- name/description header.")
    try:
        front = yaml.safe_load(match.group(1)) or {}
    except Exception as exc:
        raise AgentStoreError(f"Not a skill file: bad header ({exc}).") from exc
    if not isinstance(front, dict) or not str(front.get("name") or "").strip():
        raise AgentStoreError("Not a skill file: the header needs at least a name.")
    body = match.group(2).strip()
    if not body:
        raise AgentStoreError("Not a skill file: no instructions in the body.")
    goals = [str(front.get("description") or "").strip()] if str(front.get("description") or "").strip() else []
    return {"name": str(front["name"]).strip(), "system_prompt": body,
            "goals": goals, "constraints": [], "allowed_tools": [],
            "temperature": None, "model": "", "body": ""}


class AgentStore:
    def __init__(self, registry: AgentProfileRegistry, custom_dir: Optional[str] = None) -> None:
        self.registry = registry
        folder = custom_dir or registry.custom_dir
        if not folder:
            raise AgentStoreError("This registry has no folder for custom agents.")
        self.custom_dir: str = folder

    def _path(self, agent_id: str) -> str:
        return os.path.join(self.custom_dir, f"{agent_id}.md")

    def _check_new_id(self, agent_id: str, replacing: Optional[str] = None) -> None:
        if not ID_RE.match(agent_id):
            raise AgentStoreError("The id must be lowercase letters, digits and _ (for example agent_release_notes).")
        if agent_id != replacing and agent_id in {p.id for p in self.registry.list_profiles()}:
            raise AgentStoreError(f"An agent with the id '{agent_id}' already exists.")

    def _write(self, agent_id: str, markdown: str) -> AgentProfile:
        os.makedirs(self.custom_dir, exist_ok=True)
        tmp = self._path(agent_id) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(markdown)
        os.replace(tmp, self._path(agent_id))
        self.registry.reload()
        profile = next((p for p in self.registry.list_profiles() if p.id == agent_id), None)
        if profile is None or profile.source != "custom":
            raise AgentStoreError("The agent was written but could not be loaded back.")
        return profile

    def create(self, data: Dict[str, Any]) -> AgentProfile:
        name = str(data.get("name") or "").strip()
        if not name:
            raise AgentStoreError("Give the agent a name.")
        if not str(data.get("system_prompt") or "").strip():
            raise AgentStoreError("Give the agent instructions: what it does and how.")
        agent_id = normalise_id(str(data.get("id") or name))
        self._check_new_id(agent_id)
        return self._write(agent_id, to_markdown({**data, "id": agent_id, "name": name}))

    def update(self, agent_id: str, data: Dict[str, Any]) -> AgentProfile:
        current = next((p for p in self.registry.list_profiles() if p.id == agent_id), None)
        if current is None:
            raise AgentStoreError(f"No agent '{agent_id}'.")
        if current.source != "custom":
            raise AgentStoreError("Built-in agents cannot be edited. Duplicate it and edit the copy.")
        merged = {
            "id": agent_id,
            "name": data.get("name", current.name),
            "version": data.get("version", current.version),
            "system_prompt": data.get("system_prompt", current.system_prompt),
            "goals": data.get("goals", current.goals),
            "constraints": data.get("constraints", current.constraints),
            "allowed_tools": data.get("allowed_tools", current.allowed_tools),
            "temperature": data.get("temperature", (current.llm_routing or {}).get("temperature")),
            "model": data.get("model", (current.llm_routing or {}).get("model")),
            "body": data.get("body", current.body),
        }
        if not str(merged["name"]).strip():
            raise AgentStoreError("Give the agent a name.")
        return self._write(agent_id, to_markdown(merged))

    def delete(self, agent_id: str) -> None:
        current = next((p for p in self.registry.list_profiles() if p.id == agent_id), None)
        if current is None:
            raise AgentStoreError(f"No agent '{agent_id}'.")
        if current.source != "custom":
            raise AgentStoreError("Built-in agents cannot be deleted.")
        os.remove(current.source_file)
        self.registry.reload()

    def install(self, markdown: str = "", url: str = "", new_id: str = "") -> AgentProfile:
        if url:
            if not re.match(r"^https?://", url):
                raise AgentStoreError("The URL must start with http:// or https://.")
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "saleha"}), timeout=30) as resp:
                    markdown = resp.read(MAX_MARKDOWN + 1).decode("utf-8", errors="replace")
            except (urllib.error.URLError, OSError) as exc:
                raise AgentStoreError(f"Could not download {url}: {getattr(exc, 'reason', exc)}") from exc
        if not markdown.strip():
            raise AgentStoreError("Paste an agent file or give its URL.")
        profile = _parse(markdown)
        agent_id = normalise_id(new_id or profile.id)
        self._check_new_id(agent_id)
        data = {
            "id": agent_id, "name": profile.name, "version": profile.version, "system_prompt": profile.system_prompt,
            "goals": profile.goals, "constraints": profile.constraints, "allowed_tools": profile.allowed_tools,
            "temperature": (profile.llm_routing or {}).get("temperature"), "model": (profile.llm_routing or {}).get("model"),
            "body": profile.body,
        }
        return self._write(agent_id, to_markdown(data))

    def export_skill(self, agent_id: str) -> str:
        """The agent as SKILL.md text, for Claude Code / Copilot / OpenCode."""
        current = next((p for p in self.registry.list_profiles() if p.id == agent_id), None)
        if current is None:
            raise AgentStoreError(f"No agent '{agent_id}'.")
        return to_skill_markdown(current)

    def import_skill(self, markdown: str = "", url: str = "", new_id: str = "") -> AgentProfile:
        """Install a SKILL.md file: pasted, or downloaded from an http(s) URL."""
        if url:
            if not re.match(r"^https?://", url):
                raise AgentStoreError("The URL must start with http:// or https://.")
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "saleha"}), timeout=30) as resp:
                    markdown = resp.read(MAX_MARKDOWN + 1).decode("utf-8", errors="replace")
            except (urllib.error.URLError, OSError) as exc:
                raise AgentStoreError(f"Could not download {url}: {getattr(exc, 'reason', exc)}") from exc
        if not markdown.strip():
            raise AgentStoreError("Paste a SKILL.md file or give its URL.")
        data = parse_skill_markdown(markdown)
        agent_id = normalise_id(new_id or data["name"])
        self._check_new_id(agent_id)
        return self._write(agent_id, to_markdown({**data, "id": agent_id}))

    def duplicate(self, agent_id: str, new_name: str = "") -> AgentProfile:
        src = next((p for p in self.registry.list_profiles() if p.id == agent_id), None)
        if src is None:
            raise AgentStoreError(f"No agent '{agent_id}'.")
        name = new_name.strip() or f"{src.name} (copy)"
        base = normalise_id(f"{src.id}_copy")
        candidate, n = base, 2
        ids = {p.id for p in self.registry.list_profiles()}
        while candidate in ids:
            candidate, n = f"{base}_{n}", n + 1
        return self._write(candidate, to_markdown({
            "id": candidate, "name": name, "system_prompt": src.system_prompt, "goals": src.goals,
            "constraints": src.constraints, "allowed_tools": src.allowed_tools,
            "temperature": (src.llm_routing or {}).get("temperature"), "model": (src.llm_routing or {}).get("model"),
            "body": src.body,
        }))


def profile_detail(p: AgentProfile) -> Dict[str, Any]:
    """Everything the app's agent editor needs."""
    return {
        "id": p.id, "name": p.name, "version": p.version, "source": p.source, "editable": p.source == "custom",
        "system_prompt": p.system_prompt, "goals": list(p.goals), "constraints": list(p.constraints),
        "allowed_tools": list(p.allowed_tools), "temperature": (p.llm_routing or {}).get("temperature"),
        "model": (p.llm_routing or {}).get("model") or "", "body": p.body,
    }


def markdown_of(p: AgentProfile) -> str:
    try:
        with open(p.source_file, "r", encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return to_markdown(profile_detail(p))


__all__: List[str] = ["AgentStore", "AgentStoreError", "markdown_of", "normalise_id", "parse_skill_markdown",
              "profile_detail", "to_markdown", "to_skill_markdown"]
