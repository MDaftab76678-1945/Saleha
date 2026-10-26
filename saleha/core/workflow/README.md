# `saleha/core/workflow`

Deterministic Directed Acyclic Graph (DAG) engines, workflow DSL, and self-healing execution nodes.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `bft_consensus_node.py`
Saleha Workflow Engine: Byzantine Fault Tolerant (BFT) Consensus Node.

- **Classes**: `BFTConsensusNode`

### `dag_engine.py`
Saleha Core: Parallel DAG Task Graph Engine

- **Classes**: `TaskNode`, `DAGResult`, `TaskDAG`

### `dsl.py`
Saleha Workflow Engine: Declarative Pythonic DSL (Workflow-as-Code).

- **Classes**: `WorkflowBuilder`
- **Key Functions**: `register_workflow()`, `get_workflow()`, `list_registered_workflows()`, `workflow()`, `step()`

### `nodes.py`
Saleha Workflow Engine: Core Nodes & Abstractions.

- **Classes**: `NodeStatus`, `WorkflowExecutionContext`, `WorkflowNode`, `ActionNode`, `CodeNode`, `HTTPNode`, +2 more
- **Key Functions**: `run_code_isolated()`

### `self_healing_node.py`
Saleha Workflow Engine: Autonomous Self-Healing Node.

- **Classes**: `SelfHealingNode`

### `triggers.py`
Saleha Workflow Engine: Codebase-Native & Autonomous System Triggers.

- **Classes**: `TriggerNode`, `CronTrigger`, `WebhookTrigger`, `FileWatchTrigger`, `TestFailureTrigger`, `ComplexityTrigger`

### `verified_sandbox_node.py`
Saleha Workflow Engine: Formally Verified & Sandboxed Code Node.

- **Classes**: `SecurityViolationError`, `ASTSecurityAuditor`, `VerifiedSandboxNode`

### `workflow_engine.py`
Saleha Workflow Engine: Topological DAG Graph & Autonomous Parallel Execution Kernel.

- **Classes**: `WorkflowExecutionResult`, `WorkflowDAG`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.workflow` and registered in the centralized lazy loader `saleha/core/__init__.py`.
