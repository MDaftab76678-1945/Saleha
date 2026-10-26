# `saleha/core/editing`

Multi-file refactoring, atomic diff engines, and cross-file interface repair.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `code_migrator.py`
Saleha Core: 1-Click Polyglot Codebase Migrator

- **Classes**: `MigrationResult`, `CodeMigrator`

### `diff_engine.py`
Saleha Core: Smart Surgical Diff Preview Engine

- **Classes**: `DiffHunk`, `DiffResult`, `DiffEngine`

### `multi_file_auto_repair.py`
Multi-file coordinated patcher for a narrow class of AST-detected defects.

- **Classes**: `FilePatchPlan`, `MultiFileRepairResult`, `GraphBuildStats`, `BiDirectionalDependencyGraph`, `SafeConstantPatcher`, `MultiFileAutoRepairEngine`

### `multi_file_editor.py`
Saleha Core: Multi-File Editor Agent (C1)

- **Classes**: `PlannedEdit`, `MultiEditResult`, `MultiFileEditor`

### `multi_file_interface_propagator.py`
Saleha Core: Cross-File Multi-Module Interface & Signature Propagator.

- **Classes**: `CrossFileCallSite`, `SignatureDelta`, `PropagationResult`, `MultiFileInterfacePropagator`

### `multi_file_refactorer.py`
Saleha Core: Autonomous Multi-File Atomic Refactoring Engine

- **Classes**: `FilePatchPlan`, `RefactorTransactionResult`, `MultiFileRefactorer`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.editing` and registered in the centralized lazy loader `saleha/core/__init__.py`.
