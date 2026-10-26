# `saleha/core/db`

Database schema migration safety verification, query plan optimization, and SQL connection pools.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `db_optimizer.py`
Saleha Core: Autonomous Database Migration & Schema Optimizer

- **Classes**: `SchemaAnalysis`, `DBOptimizer`

### `migration_safety_verifier.py`
Saleha Core: Database Schema Migration Safety Verifier.

- **Classes**: `MigrationHazard`, `MigrationAuditReport`, `StaticMigrationScanner`, `ShadowDatabaseVerifier`, `MigrationSafetyVerifier`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.db` and registered in the centralized lazy loader `saleha/core/__init__.py`.
