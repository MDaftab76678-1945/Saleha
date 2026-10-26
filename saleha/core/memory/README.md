# `saleha/core/memory`

Tri-tier memory architecture (working, project, episodic), session checkpoints, and gated DeltaNet caches.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `gated_deltanet_memory.py`
Gated DeltaNet & Householder Reflection Matrix Memory Engine.

- **Classes**: `GatedDeltaMemoryConfig`, `PurePythonHouseholderMemorySimulator`
- **Key Functions**: `is_torch_available()`, `build_pytorch_deltanet_kernel()`

### `lesson_ledger.py`
Saleha Core: lessons that must earn their place in the prompt.

- **Classes**: `Lesson`, `Evidence`, `ProvenLesson`, `Outcomes`, `Solver`, `HarvestReport`, +4 more
- **Key Functions**: `lesson_block()`, `harvest_lessons()`, `screen_lessons()`, `sign_test()`, `trial()`, `run_protocol()`, +1 more

### `memory_journal.py`
Saleha Core: Agent Decision Journal

- **Classes**: `JournalEntry`, `MemoryJournal`

### `memory_store.py`
Saleha Core: Memory Store (Long-Term Solution & Knowledge Base)

- **Classes**: `MemoryEntry`, `MemoryStore`

### `project_memory.py`
Saleha Core: Per-Project Persistent Agent Memory

- **Classes**: `MemoryEntry`, `ProjectMemory`
- **Key Functions**: `get_project_memory()`

### `semantic_memory_cache.py`
Saleha Core: Semantic Memory Vector Cache & Episodic Recall Engine

- **Classes**: `MemoryEntry`, `SemanticMemoryCache`

### `session_store.py`
Saleha Core: Session Persistence (A4 -- crash/interrupt recovery)

- **Classes**: `SessionState`, `SessionStore`

### `task_history.py`
Saleha Core: Task History (New file)

- **Classes**: `TaskRecord`, `TaskHistory`

### `tri_tier_memory.py`
Tri-Tier Persistent Memory System for Saleha Platform.

- **Classes**: `WorkingMemoryTurn`, `EpisodicRecord`, `GraphTriple`, `WorkingMemory`, `EpisodicMemory`, `SemanticKnowledgeGraph`, +1 more

## Usage & Contracts

Modules in this package are exposed via `saleha.core.memory` and registered in the centralized lazy loader `saleha/core/__init__.py`.
