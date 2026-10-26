# `saleha/core/plugins`

Dynamic external plugin loader, capability manifest parser, and plugin event bus.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `plugin_hub.py`
Saleha Core: Community Plugin Hub & Dynamic Skill Loader (SalehaPluginHub)

- **Classes**: `CommunityPluginManifest`, `SalehaPluginHub`

### `plugin_loader.py`
Saleha Core: Dynamic Plugin & Sidecar Hook System

- **Classes**: `PluginInfo`, `PluginLoader`, `_LazyPluginLoader`

### `plugin_manifest.py`
Saleha Core: Micro-Kernel Plugin Manifest Engine

- **Classes**: `PluginAgentSpec`, `SalehaPluginManifest`, `PluginManifestEngine`, `_LazyPluginManifestEngine`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.plugins` and registered in the centralized lazy loader `saleha/core/__init__.py`.
