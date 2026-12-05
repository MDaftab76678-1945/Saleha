---
name: sovereign-refactoring
description: Safe multi-file refactoring guarded by RepoGraph importer analysis, helper extraction, and regression verification.
---

# Sovereign Refactoring

## Workflow
1. Map all importers and callers of the target module using `repo_graph_importers` and `repo_map` before changing signatures.
2. Extract shared helpers or data-driven tables to eliminate duplicated branches while preserving public interfaces.
3. Keep functions single-purpose with shallow nesting, explicit initialization, and early returns.
4. Run all tests across affected dependents plus `python .agents/scripts/preflight_lint.py` after the final edit.
