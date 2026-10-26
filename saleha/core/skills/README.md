# `saleha/core/skills`

Agentic skill catalog, cost governance, deterministic tool execution, and Omni-tool registry.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `capability_engine.py`
Self-Evolving Capability Engine & Episodic Reflection (2026 Blueprint).

- **Classes**: `CapabilityBundle`, `ExecutionTrace`, `EpisodicSkillSynthesizer`

### `capability_probe.py`
Measure what a model can actually do, instead of believing its name.

- **Classes**: `ProbeCase`, `ProbeResult`, `ProbeReport`
- **Key Functions**: `probe_model()`, `installed_models()`

### `cost_governor.py`
Budget and cost accounting for skill runs.

- **Classes**: `SpendRecord`, `BudgetExceeded`, `CostGovernor`
- **Key Functions**: `price_tokens()`, `estimate_prompt_tokens()`

### `custom_tools.py`
Tools people add themselves: an HTTP API call described by a URL, a method and

- **Classes**: `CustomToolError`, `HttpToolSpec`, `CustomToolStore`
- **Key Functions**: `call_http_tool()`

### `decision_router.py`
Decision routing with a small local model instead of a generative one.

- **Classes**: `Decision`, `DecisionEngine`
- **Key Functions**: `ollama_decision_backend()`

### `deterministic_handlers.py`
Real code handlers for catalog skills whose work is a computation.

- **Key Functions**: `levenshtein_distance()`, `lcs_sequence()`, `minimum_spanning_tree()`, `binary_search()`, `dijkstra_shortest_path()`, `verified_handlers()`, +1 more

### `discovery.py`
Progressive disclosure for the skill catalog.

- **Key Functions**: `estimate_tokens()`, `entry_line()`, `build_index()`, `render_for_prompt()`, `activate()`

### `evidence.py`
What a skill found, and what it could not determine. Always both.

- **Classes**: `Evidence`
- **Key Functions**: `evidence_from_result()`, `report_gaps()`

### `experiential_synthesizer.py`
Saleha Core: Experiential Skill Synthesizer & Verification Engine.

- **Classes**: `SkillValidationError`, `ExecutionTrajectory`, `ExperientialSkill`, `ExperientialSkillSynthesizer`

### `omni_tools.py`
Saleha Core: Omni-Domain Toolset (2026 Frontier Standard)

- **Key Functions**: `generate_image()`, `silicon_synthesize()`, `planetary_orbit()`, `planetary_route()`, `harness_evolve()`, `lst_query_refactor()`, +5 more

### `persona_skills.py`
Load the bundled `agent_*.md` personas into the skill catalog.

- **Key Functions**: `split_frontmatter()`, `build_persona_prompt()`, `persona_keyword_set()`, `persona_skill_from_file()`, `load_persona_skills()`

### `skill_base.py`
Saleha Core: Skill Base (New -- plugin-style extensibility)

- **Classes**: `SkillResult`, `Skill`

### `skill_catalog.py`
Saleha Core: 1,000+ AgentSkills Engine & Universal Catalog

- **Classes**: `AgentSkillMetadata`, `SkillCatalog`

### `skill_export.py`
Export Saleha skills as standard Agent Skills directories.

- **Key Functions**: `validate_for_export()`, `skill_frontmatter()`, `skill_body()`, `export_skill()`

### `skill_registry.py`
Saleha Core: Skill Registry (New -- plugin-style extensibility)

- **Classes**: `SkillRegistry`
- **Key Functions**: `load_builtin_skills()`

### `skill_synthesizer.py`
Saleha Core: Dynamic Skill Synthesizer & Continuous Learning Engine

- **Classes**: `DynamicSynthesizedSkill`, `SynthesizedSkill`, `SkillSynthesizer`

### `tool_calling.py`
Saleha Core: Dynamic Function & Tool Calling Framework

- **Classes**: `ToolParameter`, `ToolDefinition`, `ToolCall`, `ToolResult`, `ToolRegistry`, `ToolCallingLoop`

### `tool_contracts.py`
Saleha Core: Cognitive Contracts & Tool Lifecycle Guard Architecture.

- **Classes**: `HookAction`, `PreExecutionVerdict`, `PostExecutionVerdict`, `CognitiveBudgetGuard`, `WorkspaceContainmentGuard`, `DomainScopeGuard`, +1 more

### `tool_forge.py`
Saleha Core: Autonomous Tool Creation Engine (Tool Forge).

- **Classes**: `ToolSpecification`, `ToolForgeResult`, `ToolForge`

### `verification.py`
Turn a model's answer into something that has actually been run.

- **Classes**: `Verification`
- **Key Functions**: `extract_code_blocks()`, `looks_executable()`, `verify_reply()`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.skills` and registered in the centralized lazy loader `saleha/core/__init__.py`.
