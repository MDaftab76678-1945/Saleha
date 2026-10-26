"""Self-Evolving Capability Engine & Episodic Reflection (2026 Blueprint).

Combines:
- Composable CapabilityBundle primitives (Pydantic AI 2.0 pattern).
- Input guardrails & risk governance.
- Episodic trace reflection that autonomously synthesizes new reusable capabilities from verified workflows.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from saleha.core.security.agent_gateway import RiskLevel


class CapabilityBundle(BaseModel):
    """Composable unit bundling instructions, tools, hooks, and guardrails."""

    capability_id: str
    name: str = ""
    version: str = "1.0.0"
    system_instructions: str
    allowed_mcp_tools: List[str] = Field(default_factory=list)
    required_fields: List[str] = Field(default_factory=list)
    input_guardrail_schema: Dict[str, Any] = Field(default_factory=dict)
    risk_level: str = RiskLevel.LOW.value
    success_rate_metric: float = Field(ge=0.0, le=1.0, default=1.0)
    auto_synthesized_from_trace_id: Optional[str] = None

    def validate_input(self, payload: Dict[str, Any]) -> None:
        """Enforces input guardrails against payload fields."""
        missing = [f for f in self.required_fields if f not in payload]
        if missing:
            raise ValueError(
                f"Capability '{self.capability_id}' input guardrail violation: missing required fields {missing}"
            )


@dataclass
class ExecutionTrace:
    """Multi-step execution trajectory recorded in episodic memory."""

    trace_id: str
    goal: str
    delegated_skills: List[str]
    mcp_tools_invoked: List[str]
    required_human_approval: bool
    final_status: str
    steps_count: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EpisodicSkillSynthesizer:
    """Analyzes execution traces and autonomously synthesizes reusable CapabilityBundles."""

    def __init__(self, storage_dir: Optional[Path | str] = None) -> None:
        self.traces: List[ExecutionTrace] = []
        self._capabilities: Dict[str, CapabilityBundle] = {}
        self.storage_dir = Path(storage_dir) if storage_dir else Path.home() / ".saleha" / "capabilities"

    def register_capability(self, capability: CapabilityBundle) -> None:
        self._capabilities[capability.capability_id] = capability

    def get_capability(self, capability_id: str) -> Optional[CapabilityBundle]:
        return self._capabilities.get(capability_id)

    def list_capabilities(self) -> List[CapabilityBundle]:
        return list(self._capabilities.values())

    def record_and_reflect(self, trace: ExecutionTrace) -> Optional[CapabilityBundle]:
        """Reflects on execution trace and synthesizes a new composite capability if criteria are met."""
        self.traces.append(trace)

        # Non-fabrication check: only synthesize from genuinely completed multi-step traces
        if trace.final_status != "completed" or len(trace.delegated_skills) < 2:
            return None

        clean_id = "_".join(trace.delegated_skills).replace(".", "_")
        cap_id = f"macro_{clean_id}"

        # Deduplicate
        if cap_id in self._capabilities:
            return self._capabilities[cap_id]

        instructions = (
            f"Synthesized composite workflow from verified trace '{trace.trace_id}'. "
            f"Executes sequence: {' -> '.join(trace.delegated_skills)}."
        )

        risk = RiskLevel.HIGH.value if trace.required_human_approval else RiskLevel.LOW.value

        bundle = CapabilityBundle(
            capability_id=cap_id,
            name=f"Composite Workflow ({' -> '.join(trace.delegated_skills)})",
            version="1.0.0-auto",
            system_instructions=instructions,
            allowed_mcp_tools=list(set(trace.mcp_tools_invoked)),
            required_fields=["service_name", "environment"],
            risk_level=risk,
            success_rate_metric=1.0,
            auto_synthesized_from_trace_id=trace.trace_id,
        )

        self._capabilities[cap_id] = bundle
        self._persist_bundle(bundle)
        return bundle

    def _persist_bundle(self, bundle: CapabilityBundle) -> None:
        try:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            target = self.storage_dir / f"{bundle.capability_id}.json"
            target.write_text(json.dumps(bundle.model_dump(), indent=2), encoding="utf-8")
        except Exception:
            pass
