# `saleha/core/governance`

Autonomous policy enforcement, versioning locks, and codebase hygiene controls.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `controls.py`
Security controls as code, with a ratchet.

- **Classes**: `ControlResult`, `Control`, `ControlContext`
- **Key Functions**: `iter_python_files()`, `subprocess_calls()`, `find_subprocess_issues()`, `load_baseline()`, `run_controls()`, `update_baseline()`

### `doc_sync.py`
Keep Saleha's documents in step with its code, and version each of them.

- **Classes**: `DocChange`, `StaleClaim`
- **Key Functions**: `extract_region()`, `render_region()`, `render_cli_reference()`, `load_manifest()`, `managed_docs()`, `plan_sync()`, +2 more

### `improver.py`
Autonomous hardening: Saleha fixes one ratcheted finding at a time, and

- **Classes**: `ImproveResult`, `Target`, `_StripFix`
- **Key Functions**: `locate()`, `tests_for()`, `fix_encoding()`, `add_keywords()`, `timeout_already_handled()`, `fix_timeout()`, +3 more

### `versioning.py`
SemVer bumps and changelog entries computed from real commits.

- **Classes**: `Commit`, `BumpPlan`
- **Key Functions**: `write_preserving_eol()`, `read_project_version()`, `version_declarations()`, `parse_commit()`, `bump()`, `level_for()`, +3 more

## Usage & Contracts

Modules in this package are exposed via `saleha.core.governance` and registered in the centralized lazy loader `saleha/core/__init__.py`.
