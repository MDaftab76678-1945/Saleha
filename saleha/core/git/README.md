# `saleha/core/git`

Semantic merge conflict resolution, git time machine snapshots, and shadow workspace management.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `conflict_resolver.py`
Saleha Core: Autonomous Git Merge-Conflict Auto-Resolver

- **Classes**: `ConflictHunk`, `FileConflictResult`, `ConflictResolver`

### `git_hooks.py`
Saleha Core: Git Pre-Commit Hook & Security Guardrail Engine

- **Classes**: `GitHookManager`

### `semantic_merge_arbiter.py`
Saleha Core: Semantic 3-Way Git Merge Conflict Arbiter.

- **Classes**: `ConflictHunk`, `SemanticMergeResult`, `SemanticMergeArbiter`

### `shadow_workspace.py`
Saleha Core: Git-Backed Shadow Workspace & Anti-Anchor Rollback Engine.

- **Classes**: `ShadowCheckpoint`, `RollbackResult`, `GitShadowWorkspace`

### `time_machine.py`
Saleha Core: Codebase Snapshot & Time-Machine Rollback (TimeMachine)

- **Classes**: `CodebaseSnapshot`, `TimeMachine`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.git` and registered in the centralized lazy loader `saleha/core/__init__.py`.
