# `saleha/core/graph`

Repository dependency graphs, call-graphs, Poincaré hyperbolic embeddings, and AST indexers.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `change_impact.py`
Saleha Core: AST-Based Change Impact Analyzer

- **Classes**: `ImpactReport`, `_ScopedSymbolExtractor`, `ChangeImpactAnalyzer`

### `cochange_bench.py`
Saleha Core: co-change benchmark for code-graph embeddings.

- **Classes**: `CodeGraph`, `CommitHistory`
- **Key Functions**: `build_code_graph()`, `load_cochange_commits()`, `evaluate_rankers()`, `run_benchmark()`, `format_report()`, `main()`

### `codebase_indexer.py`
Saleha Core: Codebase Intelligence & AST Symbol Graph Indexer

- **Classes**: `FunctionSymbol`, `ClassSymbol`, `FileIndex`, `CodebaseIndexer`, `SmartPatcher`

### `dependency_graph.py`
Saleha Core: Cross-File Dependency Graph & Atomic Multi-File Refactoring Engine.

- **Classes**: `SymbolLocation`, `SymbolReference`, `_ASTGraphVisitor`, `CodebaseDependencyGraph`

### `graph_memory.py`
Saleha Core: Hierarchical Semantic Graph Memory (GraphMemory)

- **Classes**: `GraphNode`, `GraphEdge`, `HierarchicalGraphMemory`

### `hypergraph_indexer.py`
Saleha Core: Multi-File AST Hypergraph Indexer & Symbol Dependency Engine

- **Classes**: `SymbolNode`, `HypergraphIndexStats`, `_HypergraphASTVisitor`, `HypergraphIndexer`

### `incremental_ast_cache.py`
Incremental AST Dependency Cache for Saleha Platform.

- **Classes**: `CachedFileEntry`, `IncrementalASTCache`

### `multi_repo_graph.py`
Saleha Core: Multi-Repository & Monorepo Cross-Graph Swarm Indexer

- **Classes**: `RepoMetadata`, `CrossRepoImpact`, `MultiRepoDependencyGraph`

### `multilang_indexer.py`
Index C++, Rust and Solidity symbols with regexes.

- **Key Functions**: `detect_language()`, `find_definitions()`

### `poincare_embedding.py`
Saleha Core: learned Poincare-ball graph embeddings (Nickel & Kiela, 2017).

- **Classes**: `EmbeddingResult`
- **Key Functions**: `get_native_poincare_dll()`, `is_native_poincare_available()`, `native_poincare_distance_16d()`, `native_mobius_add_16d()`, `poincare_distance()`, `euclidean_distance()`, +4 more

### `repo_graph.py`
Saleha Core: Real cross-file repository graph (graphify-backed)

- **Classes**: `GraphStats`, `RepoGraph`
- **Key Functions**: `graphify_available()`

### `system1_scout.py`
Saleha Core: System-1 AST Scout & Call-Chain Localizer (Zero-Token Navigation).

- **Classes**: `SymbolDossier`, `ScoutDossier`, `System1Scout`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.graph` and registered in the centralized lazy loader `saleha/core/__init__.py`.
