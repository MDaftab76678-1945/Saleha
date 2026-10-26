# `saleha/core/devops`

Autonomous cloud deployment, infrastructure-as-code generation, chaos engineering, and SRE responder.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `chaos_engine.py`
Saleha Core: Autonomous Chaos Engineering & Fault Injection Engine

- **Classes**: `ChaosFaultConfig`, `ChaosProbeResult`, `ChaosEngine`

### `cloud_deployer.py`
Saleha Core: Autonomous Cloud Deployer & CI/CD Pipeline Synthesizer

- **Classes**: `DeploymentAsset`, `DeploymentPlan`, `CloudDeployer`

### `cloud_infra_orchestrator.py`
Saleha Core: Cloud Infrastructure scaffold generator.

- **Classes**: `CloudInfraPlan`, `CloudInfraOrchestrator`

### `deployer.py`
Saleha Core: 1-Click Multi-Cloud & Kubernetes Deployment Generator

- **Classes**: `DeploymentPackage`, `CloudDeployer`

### `env_sync.py`
Saleha Core: Ephemeral Vault Secret & Env Sync Bridge

- **Classes**: `EnvSyncBridge`

### `infra_generator.py`
Saleha Core: Full-Stack Docker, K8s & Terraform IaC Generator (InfraGenerator)

- **Classes**: `InfrastructureBundle`, `InfraGenerator`

### `load_tester.py`
Saleha Core: High-Concurrency API Load & Stress Tester

- **Classes**: `LoadTestResult`, `LoadTester`

### `mock_server.py`
Saleha Core: Synthetic Mock API & Sandbox Server

- **Classes**: `MockRoute`, `SyntheticMockServer`

### `sre_responder.py`
Saleha Core: Incident Log Parser & Generic Hotfix Template Picker

- **Classes**: `SREIncidentReport`, `SREResponder`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.devops` and registered in the centralized lazy loader `saleha/core/__init__.py`.
