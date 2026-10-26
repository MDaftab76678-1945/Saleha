# `saleha/core/research`

Minkowski spacetime evolution, topological data analysis, sheaf consensus, and non-Euclidean geometry.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `doom_vault.py`
Saleha DooM Vault 2.0: Paper-Trading Simulator (fixed mock prices).

- **Classes**: `TradeOrder`, `WhaleAlert`, `DoomVaultFinTech`

### `doom_workspace_engine.py`
DooM Autonomous Workspace & Git Self-Healing Engine for Saleha Platform.

- **Classes**: `WorkspaceEventResult`, `DoomWorkspaceEngine`

### `godel_utility.py`
Saleha Core: Gödel Machine Self-Proving Utility Engine (GodelUtilityEngine)

- **Classes**: `SystemStateUtility`, `GodelProofDecision`, `GodelUtilityEngine`
- **Key Functions**: `measure_current_state()`

### `hyperbolic_engine.py`
Non-Euclidean Hyperbolic Poincaré & Lorentz Dual Engine with Multi-Attractor Energy Landscape.

- **Classes**: `HyperbolicVector`, `MultiAttractorLandscape`, `SAMHAttractorController`

### `iot_domotics.py`
Saleha IoT Domotics & Cyberpunk Flow Mode Controller.

- **Classes**: `FocusEnvironmentState`, `IoTDomoticsEngine`

### `math_logic.py`
Saleha Core: Math Logic & Complexity Estimator (v1.2 - Bilingual & Smart)

- **Classes**: `ComplexityResult`, `MathLogicEngine`

### `mech_interp.py`
Saleha Core: Code Structure Explainer (CodeStructureEngine)

- **Classes**: `LineAttribution`, `FunctionProfile`, `MechInterpReport`, `CodeStructureEngine`, `_Classifier`

### `minkowski_spacetime_evolution.py`
Saleha Core: Minkowski Spacetime Code Evolution & Lorentz Manifold Engine.

- **Classes**: `SpacetimeTrajectoryPoint`, `EvolutionTrajectorySummary`, `PurePythonLorentzSimulator`
- **Key Functions**: `build_pytorch_minkowski_engine()`

### `neural_designer.py`
Saleha Core: Neural Architecture & Transformer Model Designer (NeuralDesigner)

- **Classes**: `InvalidArchitectureError`, `NeuralArchitectureSpec`, `NeuralModelReport`, `NeuralDesigner`

### `nexus_mobile_bridge.py`
Saleha Nexus Mobile Mainframe Bridge.

- **Classes**: `MobileCommandResponse`, `NexusMobileBridge`

### `omni_arena_engine.py`
Saleha Core: aspirational benchmark targets. NOT measurements.

- **Classes**: `VoiceArenaResult`, `VideoArenaResult`, `AgenticIndexScore`, `OmniArenaEvaluationReport`, `VoiceArenaModule`, `VideoArenaModule`, +2 more

### `planetary_engine.py`
Saleha Planetary-Scale & Astrodynamics Intelligence Engine.

- **Classes**: `PlanetaryBody`, `OrbitState`, `GeodesicRoute`, `PlanetaryEngine`

### `quantum_compiler.py`
Saleha Core: single-qubit quantum circuit simulator.

- **Classes**: `QuantumStateVector`, `QuantumCircuitSimulationResult`, `QuantumCompiler`

### `saleha_chain_bridge.py`
Saleha Chain Bridge.

- **Classes**: `ChainUnavailableError`, `ChainTxResult`, `SalehaChainBridge`

### `saleha_economy.py`
Saleha Autonomous Web3 Agent Economy & Hallucination Insurance Bridge.

- **Classes**: `InsurancePolicy`, `SalehaAgentEconomy`

### `sheaf_consensus.py`
Topological Sheaf Cohomology Consensus Engine for Saleha Swarm & DooM Mesh.

- **Classes**: `RegionStateSection`, `SheafCohomologyConsensus`

### `silicon_circuit_orchestrator.py`
Saleha Core: Intelligent Hardware & Silicon RTL Synthesis Orchestrator.

- **Classes**: `SiliconCircuitDesign`, `SiliconCircuitOrchestrator`

### `spatial_coder.py`
Saleha Spatial 3D Neural Scene & UI Synthesizer.

- **Classes**: `SpatialSceneResult`, `Spatial3DCoder`

### `topological_persistence_kernel.py`
Saleha Core: Topological Data Analysis (TDA) & Persistent Homology Kernel.

- **Classes**: `TopologicalSignature`, `PurePythonTopologicalSimulator`
- **Key Functions**: `build_pytorch_topological_kernel()`

### `unimax_bridge.py`
Saleha UNIMAX-ABSOLUTE Silicon Co-Simulator & Ouroboros Bridge.

- **Classes**: `QuantumStateReport`, `OuroborosContainmentState`, `UnimaxSiliconBridge`

### `webgpu_accelerator.py`
Saleha WebGPU & NPU Local Hardware Acceleration Engine.

- **Classes**: `HardwareAccelerationReport`, `WebGPUAccelerator`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.research` and registered in the centralized lazy loader `saleha/core/__init__.py`.
