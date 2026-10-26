# `saleha/core/polyglot`

Multi-language AST parsers, native C/Rust/WASM compilers, and TypeScript type propagators.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `native_compiler.py`
Saleha Native Standalone Binary & LLVM JIT Compiler.

- **Classes**: `NativeCompilationResult`, `NativeBinaryCompiler`

### `polyglot_ast_engine.py`
Saleha Core: Native Polyglot AST & Concrete Syntax Tree Engine

- **Classes**: `PolyglotSymbol`, `PolyglotASTEngine`

### `polyglot_executor.py`
Saleha Core: Polyglot Multi-Language Code Execution Sandbox

- **Classes**: `PolyglotExecutionResult`, `PolyglotExecutor`

### `polyglot_indexer.py`
Saleha Core: Polyglot Multi-Language Codebase Indexer

- **Classes**: `CodeSymbol`, `PolyglotFileSummary`, `PolyglotIndexer`

### `ts_interface_propagator.py`
Saleha Core: TypeScript Monorepo AST Call-Graph & Interface Propagator.

- **Classes**: `TSProperty`, `TSInterface`, `TSFunctionSignature`, `TSImport`, `TSContractMismatch`, `TSASTAnalyzer`, +3 more

## Usage & Contracts

Modules in this package are exposed via `saleha.core.polyglot` and registered in the centralized lazy loader `saleha/core/__init__.py`.
