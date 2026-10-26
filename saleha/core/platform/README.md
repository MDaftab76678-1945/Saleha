# `saleha/core/platform`

Local Ollama model management, LSP language server integration, MCP runtime, and hybrid routing.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `agent_profile_loader.py`
Saleha Core: Agent Profile Loader & Registry

- **Classes**: `AgentProfile`, `AgentProfileRegistry`, `ProfileAgent`, `ProfileWork`

### `agent_store.py`
Make, edit, delete and install agents.

- **Classes**: `AgentStoreError`, `AgentStore`
- **Key Functions**: `normalise_id()`, `to_markdown()`, `to_skill_markdown()`, `parse_skill_markdown()`, `profile_detail()`, `markdown_of()`

### `async_ollama.py`
Async Ollama client for fan-out: one pooled set of connections, a bulkhead on

- **Classes**: `ResultKind`, `GenerateRequest`, `GenerateResult`, `ClientConfig`, `Exchange`, `_BodyTooLarge`, +1 more
- **Key Functions**: `interpret_answer()`

### `browser.py`
A real browser for agents: pages rendered with JavaScript, not raw HTML.

- **Classes**: `BrowserError`
- **Key Functions**: `open_page()`, `shoot_page()`, `register_browser_tools()`

### `bytecode_execution_engine.py`
Saleha Core: Low-Level Machine Bytecode & Virtual Machine Execution Engine

- **Classes**: `BytecodeInstruction`, `BytecodeAnalysisReport`, `BytecodeExecutionEngine`

### `circuit_breaker.py`
Circuit breaker, retry policy and HTTP failure classification for calls to a

- **Classes**: `CircuitState`, `Health`, `BreakerPolicy`, `BreakerSnapshot`, `Admission`, `BreakerStore`, +4 more
- **Key Functions**: `admit_call()`, `record_result()`, `next_delay()`, `classify_status()`, `parse_retry_after()`, `shared_breaker()`, +1 more

### `collab.py`
Saleha Core: Collaborative Editing Rooms.

- **Classes**: `Participant`, `Room`, `CollabError`, `CollabStore`

### `computer.py`
Desktop control for agents (Computer Use): see windows as text, click buttons

- **Classes**: `ComputerError`
- **Key Functions**: `list_windows()`, `list_controls()`, `click()`, `click_at()`, `type_text()`, `press_key()`, +3 more

### `context_budget.py`
Saleha Core: Context Budget Guard

- **Classes**: `BudgetCheck`
- **Key Functions**: `context_window_for()`, `estimate_tokens()`, `token_budget()`, `chars_budget_for()`, `check()`, `fit()`, +1 more

### `fast_inference.py`
Saleha Core: Fast Inference Layer

- **Classes**: `InferenceRequest`, `InferenceResult`, `PromptCache`, `FastInference`

### `files.py`
File and code tools the agents were promised: every built-in agent profile

- **Classes**: `FileToolError`
- **Key Functions**: `read_file()`, `write_file()`, `list_dir()`, `search_repo()`, `run_code()`, `register_file_tools()`

### `git_native.py`
Saleha Core: Git-Native Autonomous Commit & History Reversal Engine

- **Classes**: `GitCommitResult`, `GitAutomationEngine`

### `hybrid_gateway.py`
Saleha Core: Hybrid Multi-Model Cloud Gateway

- **Classes**: `GatewayResponse`, `HybridModelGateway`

### `ide_environment.py`
Antigravity IDE & Host Environment Introspection Engine.

- **Classes**: `DockerEnvironmentInfo`, `IDEEnvironmentReport`, `IDEEnvironmentInspector`

### `inference_router_bridge.py`
Saleha Rust Inference Router Bridge.

- **Classes**: `RustInferenceRouterUnavailable`, `RustInferenceRouterBridge`
- **Key Functions**: `build_instructions()`

### `intent_kernel.py`
Saleha Core: bridge to the Rust Intent Kernel (`ik`, rust/intent-kernel).

- **Key Functions**: `default_anchor_path()`, `find_ik()`, `append_event()`, `verify_ledger()`, `read_events()`, `is_available()`, +6 more

### `local_inference_engine.py`
LocalInferenceEngine: High-Throughput Sub-20ms Native Local LLM & GGUF Inference Engine.

- **Classes**: `LocalInferenceResult`, `LocalInferenceEngine`

### `lora_adapter_hot_swapper.py`
Saleha Core: Dynamic LoRA Adapter Hot-Swapper & Runtime Switcher.

- **Classes**: `AdapterMetadata`, `HotSwapResult`, `LoRAAdapterValidator`, `DynamicLoRAHotSwapper`

### `lsp_engine.py`
Saleha Core: Compiler-Grade LSP & Type-Checking Diagnostic Engine

- **Classes**: `LSPDiagnostic`, `DiagnosticReport`, `LSPEngine`

### `lsp_navigation.py`
Saleha Core: Real LSP Navigation Engine & AST Symbol Intelligence.

- **Classes**: `LSPLocation`, `LSPReference`, `LSPSymbolDetail`, `LSPDocumentSymbol`, `_FileSymbols`, `LSPNavigationEngine`, +1 more

### `lsp_server.py`
Saleha Core: Standard JSON-RPC Language Server Protocol (LSP) Daemon

- **Classes**: `SalehaLSPServer`

### `mcp_engine.py`
Saleha Core: Dual MCP (Model Context Protocol) Engine

- **Classes**: `MCPToolDefinition`, `MCPServer`, `MCPClient`
- **Key Functions**: `main()`

### `mcp_hub.py`
Saleha Core: Universal Model Context Protocol (MCP) Multi-Platform Hub

- **Classes**: `MCPServerConfig`, `UniversalMCPHub`

### `mcp_registry.py`
Search the official MCP Registry (registry.modelcontextprotocol.io) and turn an

- **Key Functions**: `normalize()`, `search()`, `build_config()`, `local_name_for()`, `latest()`, `check_updates()`

### `mcp_runtime.py`
A real Model Context Protocol client: starts MCP servers, talks JSON-RPC 2.0 to

- **Classes**: `MCPError`, `ServerConfig`, `_StdioConnection`, `_HttpConnection`, `MCPSession`, `MCPManager`
- **Key Functions**: `result_text()`

### `mcp_server.py`
SalehaMCPServer: Universal JSON-RPC 2.0 Model Context Protocol (MCP) Server for IDE Integrations.

- **Classes**: `MCPToolDefinition`, `SalehaMCPServer`

### `model_manager.py`
Saleha Core: Model Manager & Local Inference Profiler

- **Classes**: `BenchmarkResult`, `ModelManager`

### `model_provider.py`
Saleha Core: Model Provider Abstraction (v4.0 - Universal Multi-Provider Engine)

- **Classes**: `ProviderResponse`, `ModelProvider`, `OllamaProvider`, `OpenAICompatibleProvider`, `ClaudeCodeProvider`, `GeminiProvider`, +3 more
- **Key Functions**: `is_reasoning_model()`, `budget_for_model()`, `local_only()`, `user_env()`, `cloud_provider_for()`, `get_cloud_settings()`, +2 more

### `ollama_endpoint.py`
Where to reach Ollama, from `SALEHA_OLLAMA_URL` / `OLLAMA_HOST`.

- **Key Functions**: `normalize_ollama_url()`, `ollama_base_url()`

### `path_utils.py`
Saleha Core: Cross-platform Path Helpers

- **Key Functions**: `safe_relpath()`, `posix_basename()`, `get_saleha_home()`, `get_saleha_projects_dir()`

### `sandboxed_mcp_client.py`
Saleha Sandboxed Native MCP Client & Security Bridge.

- **Classes**: `DiscoveredMCPTool`, `MCPExecutionResult`, `SandboxedMCPClient`

### `self_healer.py`
Saleha Core: Autonomous Self-Healing & Auto-Fix Compiler Engine

- **Classes**: `StackFrame`, `ErrorDiagnostics`, `HealResult`, `SelfHealingEngine`

### `shadow_worktree.py`
Saleha Core: Shadow Worktree & Execution Isolation Engine (2026 Frontier Standard)

- **Classes**: `ShadowWorkspace`, `ShadowPromotionResult`, `ShadowWorkspaceManager`

### `smart_router.py`
Saleha Core: Smart Model Router -- catalog + runtime Ollama probing.

- **Classes**: `ModelProfile`, `TaskResult`, `SmartRouter`
- **Key Functions**: `get_installed_ollama_models()`, `get_default_history_path()`

### `speculative_accelerator.py`
Saleha Core: Speculative Decoding Demo (NOT a real accelerator)

- **Classes**: `SpeculativeMetrics`, `SpeculativeAccelerator`

### `user_store.py`
Saleha user accounts and sessions.

- **Classes**: `UserStoreError`, `AuthenticationError`, `User`, `Session`, `_Throttle`, `UserStore`
- **Key Functions**: `hash_password()`

### `websocket_bridge.py`
Saleha Core: Live WebSocket Streaming Bridge (WebSocketBridge)

- **Classes**: `StreamEvent`, `WebSocketBridge`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.platform` and registered in the centralized lazy loader `saleha/core/__init__.py`.
