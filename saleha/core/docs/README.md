# `saleha/core/docs`

Automated codebase documentation, API changelog tracking, and multi-language doc researcher.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `autodoc_generator.py`
Saleha Core: Auto-Documentation & Mermaid Diagram Generator

- **Classes**: `AutoDocResult`, `AutoDocGenerator`

### `changelog_generator.py`
Saleha Core: Automated SemVer Changelog & Release Notes Generator

- **Classes**: `ReleaseSection`, `ChangelogGenerator`

### `doc_researcher.py`
Saleha Core: Offline API Documentation Cache & Research Engine

- **Classes**: `APISignature`, `DocResearcher`

### `docs_generator.py`
Saleha Core: Static Documentation Site Generator

- **Classes**: `DocSection`, `DocsGenerator`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.docs` and registered in the centralized lazy loader `saleha/core/__init__.py`.
