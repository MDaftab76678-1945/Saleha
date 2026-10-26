# `saleha/core/a2a`

Agent-to-Agent communication protocols, contract negotiation, and multi-agent consensus bus.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `agent_card.py`
Agent Card module conforming to Google Agent2Agent (A2A) Protocol v1.0.

- **Classes**: `AgentSkill`, `AgentCapabilities`, `AgentCard`

### `router.py`
A2A Router and Specialist Agent Runtime conforming to Google A2A Protocol v1.0.

- **Classes**: `A2ASpecialistAgent`, `A2ACoordinator`

### `task_lifecycle.py`
Task lifecycle state machine conforming to the A2A v1.0 protocol specification.

- **Classes**: `TaskState`, `A2AInvalidStateTransitionError`, `TaskArtifact`, `A2ATask`, `TaskLifecycleManager`

### `x402_settlement.py`
Autonomous Machine-to-Machine (M2M) Economy & x402 Micropayment Protocol.

- **Classes**: `X402PaymentChallenge`, `X402PaymentReceipt`, `M2MBudgetGovernor`, `X402SettlementEngine`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.a2a` and registered in the centralized lazy loader `saleha/core/__init__.py`.
