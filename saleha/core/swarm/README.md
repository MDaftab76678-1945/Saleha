# `saleha/core/swarm`

9-Brain Octopus coordinator, PBFT consensus voting, CRDT shared state, and worker pools.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `agent_contracts.py`
Saleha Core: Type-Safe Agent Output Schema Contracts & Validation Layer

- **Classes**: `ArchitectOutputContract`, `CoderOutputContract`, `SecurityOutputContract`, `QAOutputContract`, `ReviewerOutputContract`, `FinOpsOutputContract`, +3 more

### `agent_council.py`
Saleha Core: Multi-Agent Architectural Council & Debate Engine

- **Classes**: `CouncilProposal`, `CouncilDebateResult`, `AgentCouncil`

### `agent_message_bus.py`
Saleha Core: Inter-Agent Asynchronous Event Bus & Pub/Sub Broker

- **Classes**: `AgentEvent`, `TaskAssignedEvent`, `ADRGeneratedEvent`, `CodeSynthesizedEvent`, `SecurityVulnerabilityEvent`, `TestExecutionEvent`, +7 more

### `agent_worker_pool.py`
Saleha Core: Sandboxed Agent Worker Pool & Execution Isolation Layer

- **Classes**: `WorkerTaskResult`, `AgentWorkerPool`

### `architecture_debater.py`
Saleha Core: Multi-Agent Architecture Debate & ADR Synthesis Engine

- **Classes**: `DebateRound`, `ADRDocument`, `ArchitectureDebater`
- **Key Functions**: `get_architecture_debater()`

### `context_board.py`
Saleha Core: Swarm Shared Context Blackboard (ContextBoard)

- **Classes**: `BoardEntry`, `ContextBoard`

### `crdt_state.py`
Saleha Core: Last-Write-Wins (LWW) CRDT State Store.

- **Classes**: `MonotonicTimestamp`, `LWWRegister`, `CRDTStateStore`

### `debate_consensus_orchestrator.py`
Saleha Core: Multi-Agent Debate & Consensus Council

- **Classes**: `DebateRound`, `DebateVerdict`, `DebateConsensusOrchestrator`

### `distributed_server.py`
Saleha Core: Distributed GPU Swarm Server Daemon

- **Classes**: `TaskQueueItem`, `DistributedSwarmServer`

### `emergence_detector.py`
Saleha Core: Emergent Swarm Behavior & Collusion Detector (EmergenceDetector)

- **Classes**: `SwarmMessageEvent`, `EmergenceHealthReport`, `EmergenceDetector`

### `gnn_emergence_bridge.py`
Saleha Graph Neural Network (GNN) Emergence Detector Native Bridge.

- **Classes**: `GNNEmergenceBridge`
- **Key Functions**: `get_native_gnn_dll()`, `is_native_gnn_available()`

### `octopus_coordinator.py`
Saleha Core: The Octopus Multi-Brain Coordination Engine (Step 3 Master Vision)

- **Classes**: `ArmBrainRole`, `ArmBrainOutput`, `SynapticBlackboard`, `OctopusExecutionResult`, `OctopusCoordinator`

### `octopus_swarm_expansion.py`
Saleha Core: Octopus Swarm Expansion & Multi-Brain Coordination Hub.

- **Classes**: `SwarmMissionOutcome`, `OctopusSwarmExpansion`

### `p2p_mesh.py`
Distributed P2P Swarm Mesh Engine for Saleha Platform (saleha-mesh).

- **Classes**: `MeshNodeHeartbeat`, `RemoteTaskPacket`, `P2PMeshNode`

### `p2p_swarm.py`
Saleha Batched Mutation Fuzzing Engine.

- **Classes**: `BatchResult`, `BatchedFuzzResult`, `BatchedFuzzingEngine`

### `pbft_consensus_bridge.py`
Saleha Practical Byzantine Fault Tolerance (PBFT) Consensus Bridge.

- **Classes**: `PBFTConsensusBridge`
- **Key Functions**: `get_native_pbft_dll()`, `is_native_pbft_available()`

### `quadratic_voting.py`
Saleha Core: Quadratic Voting & VCG Swarm Resource Allocator (QuadraticVotingEngine)

- **Classes**: `AgentProposal`, `QuadraticBallot`, `QuadraticVotingReport`, `QuadraticVotingEngine`

### `saleha_swarm_topology.py`
Saleha Swarm Topology Engine (250 Agents + 250 Shadow Models + 500 Swarm Pool).

- **Classes**: `AgentRole`, `SwarmDepartment`, `SwarmMessage`, `AgentControlBlock`, `LockFreeMailbox`, `SalehaSwarmTopology`

### `swarm_checkpoint_store.py`
Saleha Core: Swarm State Checkpoint Store & Session Resume Engine

- **Classes**: `SwarmCheckpoint`, `SwarmCheckpointStore`, `_LazyCheckpointStore`

### `swarm_cluster_node.py`
SwarmClusterNode: in-memory peer registry for the Saleha Swarm.

- **Classes**: `ClusterPeer`, `DispatchedJobResult`, `SwarmClusterNode`

### `swarm_consensus.py`
Saleha Core: Swarm quorum voting for multi-agent proposals

- **Classes**: `SwarmProposal`, `ConsensusVote`, `ConsensusDecision`, `SwarmPBFTConsensus`

### `swarm_pipeline_engine.py`
Saleha Core: Autonomous Swarm Pipeline Engine & Dynamic DAG Router

- **Classes**: `RepairTier`, `SwarmPipelineStage`, `SwarmExecutionResult`, `AutonomousSwarmRouter`, `SwarmPipelineEngine`

### `swarm_self_play_arena.py`
Saleha Core: Swarm Self-Play Arena

- **Classes**: `AdversarialBattleResult`, `RoundReward`, `SwarmSelfPlaySummary`, `CurriculumLevelController`, `RewardAggregator`, `SwarmSelfPlayArena`

### `team_orchestrator.py`
Saleha Core: Team Orchestrator (Multi-Agent Swarm / Collaborative Pipeline)

- **Classes**: `TeamResult`, `TeamOrchestrator`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.swarm` and registered in the centralized lazy loader `saleha/core/__init__.py`.
