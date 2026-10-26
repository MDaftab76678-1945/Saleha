"""Saleha A2A (Agent2Agent) Protocol Package.

Implements Google A2A Protocol v1.0:
- AgentCard discovery & skills manifest
- Task lifecycle state machine
- A2ASpecialistAgent runtime & A2ACoordinator router
"""

from saleha.core.a2a.agent_card import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
)
from saleha.core.a2a.router import (
    A2ACoordinator,
    A2ASpecialistAgent,
)
from saleha.core.a2a.task_lifecycle import (
    A2AInvalidStateTransitionError,
    A2ATask,
    TaskArtifact,
    TaskLifecycleManager,
    TaskState,
)

from saleha.core.a2a.x402_settlement import (
    M2MBudgetGovernor,
    X402PaymentChallenge,
    X402PaymentReceipt,
    X402SettlementEngine,
)

__all__ = [
    "AgentCard",
    "AgentSkill",
    "AgentCapabilities",
    "TaskState",
    "TaskArtifact",
    "A2ATask",
    "TaskLifecycleManager",
    "A2AInvalidStateTransitionError",
    "A2ASpecialistAgent",
    "A2ACoordinator",
    "X402PaymentChallenge",
    "X402PaymentReceipt",
    "X402SettlementEngine",
    "M2MBudgetGovernor",
]
