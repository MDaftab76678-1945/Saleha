# `saleha/core/cognitive`

Neuro-symbolic AST analysis, Lossless Semantic Trees (LST), Syntax-Code Graphs (SCG), and CPG context slicing.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `active_inference.py`
Saleha Core: Active Inference Gate (ask before guessing)

- **Classes**: `Uncertainty`, `ActiveInferenceGate`
- **Key Functions**: `assess_goal()`

### `atomic_ast_tokenizer.py`
Saleha Core: Atomic AST Micro-Tokenizer & State Transition Engine.

- **Classes**: `Opcode`, `MicroToken`, `AtomicASTMicroTokenizer`

### `causal_trace.py`
Saleha Core: Causal Context Tracing

- **Classes**: `ContextPiece`, `Influence`, `CausalTrace`, `CausalTracer`
- **Key Functions**: `answer_distance()`

### `causal_world_model.py`
Saleha Core: a small structural causal model over a hand-written graph.

- **Classes**: `CausalVariable`, `CausalEdge`, `CausalEvaluationReport`, `CausalWorldModel`

### `cognitive_engine.py`
Saleha Core: 4D Cognitive State & Ethics Engine (CognitiveEngine)

- **Classes**: `CognitiveDimensionScore`, `CognitiveStateReport`, `CognitiveEngine`

### `cpg_context_slicer.py`
Saleha Core: Code Property Graph (CPG) & AST Context Window Slicer.

- **Classes**: `SlicedContextResult`, `HierarchicalContextSlice`, `SymbolReferenceCollector`, `CPGContextSlicer`

### `digital_twin_world_model.py`
Counterfactual Digital Twin World Model Simulation Engine (2026-2027 Frontier Moat).

- **Classes**: `CounterfactualTrajectory`, `DigitalTwinSimulationReport`, `DigitalTwinWorldModel`

### `dual_timescale_reasoner.py`
Dual-Timescale Hierarchical Reasoning Core (HRM & TRM).

- **Classes**: `DualTimescaleConfig`, `DualTimescaleOutput`, `PurePythonDualTimescaleSimulator`
- **Key Functions**: `is_torch_available()`, `build_pytorch_dual_timescale_core()`

### `grammar_constrained_engine.py`
Saleha Core: Grammar-Constrained Engine & AST State Machine (SynCode Standard)

- **Classes**: `SyntaxViolation`, `GrammarValidationResult`, `ASTGrammarStateMachine`

### `hnet_byte_chunker.py`
H-Net: Tokenizer-Free Dynamic Byte-to-Concept Chunker Engine.

- **Classes**: `HNetChunkingOutput`, `PurePythonByteChunker`
- **Key Functions**: `is_torch_available()`, `build_pytorch_hnet_router()`

### `lossless_semantic_tree.py`
Saleha Core: Lossless Semantic Tree (LST) & Concrete Syntax Tree (CST) Engine.

- **Classes**: `LSTTrivia`, `LSTNode`, `QueryCapture`, `LosslessSemanticTree`, `LSTParser`

### `neuro_symbolic_engine.py`
Saleha Core: Neuro-Symbolic Invariant Scoring Engine (RLIF)

- **Classes**: `InvariantFitnessScore`, `NeuroSymbolicEngine`

### `neuro_symbolic_substrate.py`
Saleha Core: Non-Autoregressive Neuro-Symbolic Cognitive Substrate.

- **Classes**: `LatentState`, `TopologicalEncoder`, `ContinuousWorldModel`, `SafeProjectionResult`, `SymbolicConstraintProjector`, `DualWeightPlasticityEngine`, +2 more
- **Key Functions**: `get_native_substrate_dll()`

### `padic_ultrametric.py`
Non-Archimedean p-Adic Ultrametric Quantization & Clopen Compartment Validator.

- **Classes**: `PadicValuationNode`, `PadicIsolationValidator`
- **Key Functions**: `p_adic_valuation()`

### `persona_debate.py`
Saleha Core: Multi-Persona Adversarial Debate Engine

- **Classes**: `PersonaTurn`, `DebateRound`, `HardenedContract`, `PersonaDebateEngine`

### `prompt_cache_hierarchy.py`
Saleha Core: Hierarchical KV Prompt-Cache Optimization Engine.

- **Classes**: `PromptCacheTier`, `CacheBlock`, `CacheMetrics`, `PromptAssembly`, `PromptCacheHierarchy`

### `repo_dynamic_slicer.py`
Saleha Core: Cross-File Dynamic Program Slicing Engine (RepoReason Slicer).

- **Classes**: `SliceHop`, `RepoSliceResult`, `RepoDynamicSlicer`

### `snn_bridge.py`
Saleha Spiking Neural Network (SNN) Native Bridge.

- **Classes**: `SNNBridge`
- **Key Functions**: `get_native_snn_dll()`, `is_native_snn_available()`

### `soul_engine.py`
Saleha Soul Engine - SoulSpec v1.0 Persona & Cognitive Archetype Manager

- **Classes**: `SoulPackage`, `SoulEngine`

### `speculative_trie.py`
Saleha Core: AST-Guided Speculative Prefix Trie (AgSpec Engine).

- **Classes**: `SpeculativeDraft`, `TrieNode`, `ASTSpeculativeTrie`

### `syntax_code_graph.py`
Saleha Core: Syntax-Code Graph (SCG) Engine.

- **Classes**: `SCGNode`, `SCGEdge`, `SCGGraph`, `SCGParser`

### `transformer_state_engine.py`
Saleha Core: Transformer Architecture & Low-Level Neural Mechanics Engine

- **Classes**: `TransformerConfig`, `AttentionOutput`, `TransformerForwardResult`, `LayerNorm`, `RMSNorm`, `MultiHeadAttention`, +3 more

## Usage & Contracts

Modules in this package are exposed via `saleha.core.cognitive` and registered in the centralized lazy loader `saleha/core/__init__.py`.
