# `saleha/core/project`

Repository scaffolding, full-stack project building, and multi-repo workspace coordination.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `htmx_generator.py`
Saleha Core: Zero-JS HTMX Web App Generator (HTMXGenerator)

- **Classes**: `HTMXAppPackage`, `HTMXGenerator`

### `multirepo_orchestrator.py`
Saleha Core: Multi-Repo migration checklist generator.

- **Classes**: `RepoTransform`, `MultiRepoSyncPlan`, `MultiRepoOrchestrator`

### `project_builder.py`
Saleha Core: Project Builder (multi-file project support)

- **Classes**: `FileSpec`, `FileResult`, `ProjectResult`, `ProjectBuilder`

### `project_initializer.py`
Saleha Core: Interactive Project Onboarding Wizard

- **Classes**: `ProjectInitSummary`, `ProjectInitializer`

### `project_scaffolder.py`
Saleha Core: Project Scaffolder

- **Classes**: `ScaffoldResult`, `ProjectScaffolder`

### `repo_orchestrator.py`
AutonomousRepoOrchestrator: prepares a Git PR from real repository state.

- **Classes**: `AutoPRResult`, `AutonomousRepoOrchestrator`

### `workspace_coordinator.py`
Saleha Core: Multi-Repo & Monorepo Synchronized Workspace Coordinator

- **Classes**: `RepoStatus`, `WorkspaceCoordinator`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.project` and registered in the centralized lazy loader `saleha/core/__init__.py`.
