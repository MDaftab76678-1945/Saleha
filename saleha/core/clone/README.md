# `saleha/core/clone`

Type-1 to Type-4 code clone detection and semantic duplicate consolidation.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `clone_pipeline.py`
`saleha clone` pipeline: evidence -> feature spec -> gap diff -> build.

- **Key Functions**: `run_clone()`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.clone` and registered in the centralized lazy loader `saleha/core/__init__.py`.
