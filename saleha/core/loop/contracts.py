"""
Saleha Core Loop Subsystem Contracts & Typed Protocols.
"""

from __future__ import annotations

from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class AutonomousLoopProtocol(Protocol):
    """Protocol for autonomous execution and deliberation loops."""
    def run(self, goal: str, **kwargs: Any) -> Any:
        """Executes autonomous agentic loop towards specified goal."""
        ...


@runtime_checkable
class SelfHealingProtocol(Protocol):
    """Protocol for stack-trace diagnosis and healing engines."""
    def analyze_and_heal(self, error_message: str, user_goal: str) -> Any:
        """Diagnoses runtime errors and produces corrective patches."""
        ...
