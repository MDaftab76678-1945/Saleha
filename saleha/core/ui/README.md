# `saleha/core/ui`

Streaming terminal canvas, web dashboard, repository file watcher, and notebook execution engines.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `ag_ui_a2ui.py`
AG-UI & A2UI Protocol Engine for Saleha.

- **Classes**: `AGUIEventType`, `AGUIEvent`, `PendingHumanApproval`, `CollaborativeWorkspaceState`, `A2UIStateStore`

### `graph_visualizer.py`
Saleha Core: Live Interactive Architecture Graph Visualizer

- **Classes**: `ArchitectureGraphVisualizer`

### `inline_suggester.py`
Saleha Core: Real-Time Inline Code Suggestion Engine

- **Classes**: `InlineSuggestion`, `InlineSuggester`

### `notebook_engine.py`
Saleha Notebook Engine: Reactive Multi-Modal Notebooks, AST Dependency DAGs & Self-Healing Execution.

- **Classes**: `NotebookCell`, `NotebookDocument`, `SalehaNotebookEngine`

### `realtime_watcher.py`
Saleha Core: Real-Time File Watcher with Inline AI Suggestions

- **Classes**: `FileChangeEvent`, `RealtimeWatcher`

### `repo_watcher.py`
Saleha Core: Autonomous Repository File Watcher & Incremental AST Indexer

- **Classes**: `RepoChangeEvent`, `RepoWatcher`

### `streaming_ui.py`
Saleha Core: Real-Time Token Streaming & Live Syntax UI

- **Classes**: `StreamRenderer`

### `web_dashboard.py`
Saleha Core: Interactive Web Browser Dashboard Server

- **Classes**: `_DashboardHandler`, `WebDashboardServer`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.ui` and registered in the centralized lazy loader `saleha/core/__init__.py`.
