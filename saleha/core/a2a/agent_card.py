"""Agent Card module conforming to Google Agent2Agent (A2A) Protocol v1.0.

Provides standard definitions and serialization for agent capability discovery,
skills metadata, and security schemes via /.well-known/agent-card.json.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class AgentSkill:
    """Specialized skill exposed by an agent."""

    id: str
    name: str
    description: str
    tags: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AgentSkill:
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            description=str(data.get("description", "")),
            tags=list(data.get("tags", [])),
            examples=list(data.get("examples", [])),
        )


@dataclass
class AgentCapabilities:
    """Operational capabilities of the agent."""

    streaming: bool = True
    push_notifications: bool = False
    state_sync: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "streaming": self.streaming,
            "pushNotifications": self.push_notifications,
            "stateSync": self.state_sync,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AgentCapabilities:
        return cls(
            streaming=bool(data.get("streaming", True)),
            push_notifications=bool(data.get("pushNotifications", data.get("push_notifications", False))),
            state_sync=bool(data.get("stateSync", data.get("state_sync", True))),
        )


@dataclass
class AgentCard:
    """Agent Card conforming to Google A2A v1.0 standard."""

    name: str
    description: str
    url: str
    version: str = "1.0.0"
    capabilities: AgentCapabilities = field(default_factory=AgentCapabilities)
    skills: List[AgentSkill] = field(default_factory=list)
    security_schemes: Dict[str, Any] = field(default_factory=dict)
    default_input_modes: List[str] = field(default_factory=lambda: ["text/plain", "application/json"])
    default_output_modes: List[str] = field(default_factory=lambda: ["application/json", "text/markdown"])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "url": self.url,
            "version": self.version,
            "capabilities": self.capabilities.to_dict(),
            "skills": [s.to_dict() for s in self.skills],
            "securitySchemes": self.security_schemes,
            "defaultInputModes": self.default_input_modes,
            "defaultOutputModes": self.default_output_modes,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> AgentCard:
        capabilities_raw = data.get("capabilities", {})
        capabilities = (
            AgentCapabilities.from_dict(capabilities_raw)
            if isinstance(capabilities_raw, dict)
            else AgentCapabilities()
        )
        skills_raw = data.get("skills", [])
        skills = [
            AgentSkill.from_dict(s)
            for s in skills_raw
            if isinstance(s, dict)
        ]
        return cls(
            name=str(data.get("name", "")),
            description=str(data.get("description", "")),
            url=str(data.get("url", "")),
            version=str(data.get("version", "1.0.0")),
            capabilities=capabilities,
            skills=skills,
            security_schemes=dict(data.get("securitySchemes", data.get("security_schemes", {}))),
            default_input_modes=list(data.get("defaultInputModes", data.get("default_input_modes", ["text/plain", "application/json"]))),
            default_output_modes=list(data.get("defaultOutputModes", data.get("default_output_modes", ["application/json", "text/markdown"]))),
        )

    @classmethod
    def from_json(cls, json_str: str) -> AgentCard:
        data = json.loads(json_str)
        return cls.from_dict(data)

    def save_to_file(self, target_path: Path | str) -> None:
        p = Path(target_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def load_from_file(cls, path: Path | str) -> AgentCard:
        p = Path(path)
        content = p.read_text(encoding="utf-8")
        return cls.from_json(content)
