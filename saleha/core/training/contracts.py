"""
Saleha Core Training Subsystem Contracts & Typed Protocols.
"""

from __future__ import annotations

from typing import Any, Optional, Protocol, runtime_checkable


@runtime_checkable
class LocalTrainerProtocol(Protocol):
    """Protocol for local model fine-tuning engines."""
    def train(self, config: Optional[Any] = None) -> Any:
        """Executes fine-tuning pass and yields training results."""
        ...

    def is_in_training_environment(self) -> bool:
        """Verifies if torch, CUDA, and bitsandbytes dependencies are available."""
        ...


@runtime_checkable
class DynamicRouterProtocol(Protocol):
    """Protocol for dynamic LoRA adapter routing."""
    def route_task(self, prompt: str) -> str:
        """Determines best active LoRA adapter for given task complexity."""
        ...
