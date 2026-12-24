# `saleha/core/sandbox`

Process isolation, Windows job object sandboxing, Docker/WASM runtimes, and bounded code execution.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `agent_pc.py`
Saleha Core: Agent Personal Computer (AgentPC).

- **Classes**: `PCCheckpoint`, `WorkspaceFS`, `AgentSandbox`, `AgentBlackbox`, `AgentPersonalComputer`
- **Key Functions**: `get_agent_pc()`, `list_active_agent_pcs()`, `clear_agent_pc_registry()`

### `bounded_run.py`
Run a command under a timeout that holds for everything the command starts.

- **Key Functions**: `kill_tree()`, `run_bounded()`

### `command_runner.py`
Policy-guarded workspace shell command runner: deterministic command screen (nested shells, inline code, destructive/system/network/git-write guards), sanitized environment, workspace-confined cwd, bounded process-tree timeout and secret redaction in output.

- **Classes**: `CommandPolicy`, `CommandResult`, `PolicyDecision`
- **Key Functions**: `evaluate_command()`, `execute_command()`, `redact_secrets()`

### `docker_sandbox.py`
Saleha Core: Docker Micro-Container Isolation Sandbox

- **Classes**: `DockerSandboxRunner`
- **Key Functions**: `is_docker_available()`, `ensure_docker_running()`

### `environment_sanitizer.py`
Saleha Core: Sandbox Environment Sanitizer.

- **Key Functions**: `sanitize_environment()`

### `ephemeral_container_runner.py`
Saleha Core: Ephemeral Container Sandbox Runner (EphemeralContainerRunner)

- **Classes**: `ContainerExecutionResult`, `EphemeralContainerRunner`

### `execution_policy.py`
Saleha Core: Execution Backend Policy

- **Classes**: `PolicyDecision`, `ExecutionPolicy`
- **Key Functions**: `get_sandbox_mode()`, `docker_available()`, `image_present()`, `ensure_image()`, `build_docker_command()`, `resolve_backend()`

### `gamma_critic_sandbox.py`
Gamma Deterministic AST Critic and Sandbox Engine for Saleha Platform.

- **Classes**: `ASTViolation`, `GammaReport`, `GammaASTInspector`, `GammaSandboxEngine`

### `hardened_sandbox.py`
Saleha Core: Hardened Isolated Sandbox Engine

- **Classes**: `SandboxResourceUsage`, `HardenedExecutionResult`, `HardenedSandboxEngine`

### `prewarmed_sandbox_pool.py`
Pre-Warmed High-Speed Sandbox Pool for Saleha Platform.

- **Classes**: `PreWarmedExecutionResult`, `PreWarmedWorker`, `PreWarmedSandboxPool`

### `saleha_wasm_runtime.py`
Saleha Wasm Plugin Host Simulator.

- **Classes**: `WASIPermission`, `WasmExecutionResult`, `SalehaWasmRuntime`

### `sandbox_mock_synthesizer.py`
Saleha Core: Autonomous Sandbox Virtual Mock Synthesizer.

- **Classes**: `MockContract`, `SandboxMockSynthesizer`

### `universal_sandbox.py`
Saleha Core: Universal Multi-Platform Hardware Sandbox & Process Isolation.

- **Classes**: `UniversalSandbox`

### `wasm_micro_sandbox.py`
Microsecond Wasm & WASI Component Sandbox Engine (2026-2027 Frontier Moat).

- **Classes**: `WASICapability`, `MicroSandboxConfig`, `MicroExecutionReport`, `WasmMicroSandbox`

### `wasm_runner.py`
Saleha WebAssembly (Wasm) & Client-Side Polyglot Sandbox Engine.

- **Classes**: `WasmManifest`, `WasmRunnerEngine`

### `windows_job_sandbox.py`
Windows-Native Job Object Hardware Sandbox & Process Isolation.

- **Classes**: `SandboxRunResult`, `WindowsJobSandbox`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.sandbox` and registered in the centralized lazy loader `saleha/core/__init__.py`.
