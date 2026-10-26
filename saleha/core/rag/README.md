# `saleha/core/rag`

Dense semantic vector retrieval, BM25 keyword search, and repo context packing.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `bm25.py`
Saleha Core: BM25 (Okapi BM25 ranking)

- **Classes**: `BM25Result`, `BM25Index`
- **Key Functions**: `tokenize()`, `reciprocal_rank_fusion()`, `hybrid_search()`

### `embedding_backends.py`
Saleha Core: Embedding Backends (Dense Semantic Vector Search)

- **Classes**: `OllamaEmbedder`
- **Key Functions**: `dense_dot()`

### `fast_search.py`
Saleha Core: Zero-Latency Local Inverted Code Search (FastSearchEngine)

- **Classes**: `SearchMatch`, `FastSearchEngine`

### `graph_rag.py`
Saleha Core: Graph-augmented Codebase Q&A Engine

- **Classes**: `GraphRAGAnswer`, `GraphRAGEngine`

### `repo_context_packer.py`
Saleha Core: Repo Context Packer (Aider-style Repository Map)

- **Classes**: `ScoredFile`, `RepoContextPacker`

### `semantic_cache.py`
Saleha Core: Semantic Prompt Cache

- **Classes**: `CacheEntry`, `SemanticHit`, `SemanticCache`
- **Key Functions**: `literals()`, `cosine()`

### `semantic_search.py`
Saleha Core: Hybrid BM25 + Vector Semantic Code Search Engine

- **Classes**: `SearchResult`, `SemanticSearchEngine`

### `tree_context_ranker.py`
Saleha Core: Tree-sitter Context Ranker (Structural Symbol & Popularity Ranking)

- **Classes**: `FileFacts`, `TreeContextRanker`

### `vector_store.py`
Saleha Core: Semantic Vector Store & Local RAG Engine

- **Classes**: `VectorDocument`, `VectorSearchResult`, `SparseVectorEmbedder`, `VectorStore`
- **Key Functions**: `cosine_similarity()`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.rag` and registered in the centralized lazy loader `saleha/core/__init__.py`.
