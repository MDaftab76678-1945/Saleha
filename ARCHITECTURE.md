# Saleha: System Architecture

What the repository actually contains, folder by folder. Every "what it does" is
read from the code, not from a docstring alone -- where a docstring disagreed
with the code, the code won and the disagreement is noted.

The count blocks below are generated regions. Regenerate them (and the core
re-export table) after any structural change:

    saleha governance docs --apply

Directory counts come from `git ls-files` (falling back to a filesystem walk
outside a git checkout). The re-export table under `saleha/core/` is different:
it counts names declared in each subpackage's `__init__.py` (`__all__` when
present, otherwise public top-level bindings), parsed without importing so it
is deterministic across processes. The pre-commit gate rejects stale generated
regions.

---

## Top level

<!-- saleha:generated:architecture-top-level -->
    saleha/       1493   Python package -- the product
    apps/          325   TypeScript clients (4 apps)
    rust/          264   Rust workspace, 46 members
    souls/          52   SoulSpec persona packages
    scripts/        55   Training, build and CI scripts
    .agents/        53   Agent rules, skills and the pre-commit gate
    packages/       38   Shared TypeScript libraries
    contracts/      43   Smart contracts -- CosmWasm + Solidity, see below
    docs/           32   Reference docs and a generated doc site
    .claude/         8   Claude Code rules (a pointer to AGENTS.md)
    templates/       8   `saleha new` project templates
    examples/        8   Runnable examples
    .github/         7   CI workflows
    editors/         3   VS Code extension
    bench/           2   Benchmark harness
    generative-art/    1   Generative-art assets
    notebooks/       2   Jupyter notebooks
    saleha_projects/   10   Sample generated projects
    tools/           1   Standalone maintenance scripts
    aiep/           25   Top-level directory
<!-- /saleha:generated:architecture-top-level -->

Root files worth knowing: `pyproject.toml` (Python package), `package.json` +
`pnpm-workspace.yaml` + `turbo.json` (JS monorepo), `mcp_config.json` (MCP server
registry), `Modelfile` (Ollama model definition), `Dockerfile`,
`docker-compose.yml`, `AGENTS.md` (the contract every agent here follows).

### `contracts/` -- smart contracts

`contracts/` holds the on-chain side: `saleha-dao/` (CosmWasm governance),
`saleha-bridge/` (CosmWasm interchain bridge), `saleha-token/`, `fee-abstraction/`
(gasless transactions) and `agent-marketplace/`, plus Solidity under `bridge/` and
`contracts/`. Each Rust crate is standalone -- no `path` dependencies between
them, so a crate builds on its own.

The three crates were formerly `mukti-dao/`, `mkt-bridge/` and `mkt-token/`; the
token symbol is now `SAL` and the Cosmos denom `usaleha`. They are *not* on the
Rust workspace in `rust/` and are not built by the Python test suite -- nothing in
`saleha/` imports them.

`contracts/M2MEscrow.sol` is the exception: its ABI is vendored at
`saleha/server/web3_contracts/M2MEscrow.abi.json` and served by
`saleha/server/web_server.py`,
so it is live in the Python system.

`rust/` is a separate Cargo workspace (`rust/crates/`, `rust/intent-kernel/`,
`rust/saleha-executor/`) and is called from Python via `saleha/core/enri/rust_bridge.py`,
`saleha/core/aft/aor_live_bridge.py`, and `saleha/core/platform/sovereign_executor.py`. `rust/Cargo.toml`'s header comment
notes that some crate directories "have no Cargo.toml yet" -- verified: three
named there (`meridian-core`, `nexus-l1`, `nexus-executor`) are indeed absent from
both the members list and the filesystem. That comment does **not** describe the
workspace as a whole; 42 of the 44 directories under `rust/crates/` do carry a
manifest.

---

## `saleha/` -- the Python package

<!-- saleha:generated:architecture-saleha -->
    tests/         608   The suite
    core/          627   subpackages, the bulk of the system (generated count below)
    cli/            73   Click CLI, TUI, REPL, dashboards
    skills/         43   `agent_*.md` persona specs + a few .py skills
    specs/          43   Markdown specs PAIRED with skills/ (one per persona)
    server/         11   REST/SSE HTTP API
    tools/          14   ToolForge output registry (see note below)
    harness/         5   Thin re-export layer over core/harness/
    sandbox/         5   Thin re-export layer over core/sandbox/
    experimental/   16   aionx/ and jarvis/ -- unwired experimental engines
    ci/              2   CI bot
    desktop/         2   Python side of the desktop integration
    agents/         34   Executable agent classes
    services/        5   Task broker service
    orchestrator.py    1   The plan -> code -> test -> review pipeline
    main.py          1   Entry point
    STRUCTURE.md     1   Older structure doc, partly superseded by this one
    __init__.py      1   Package init; version and lazy exports
    __main__.py      1   `python -m saleha` entry point
<!-- /saleha:generated:architecture-saleha -->

`saleha/harness/` and `saleha/sandbox/` are thin re-export layers over
`core/harness/` and `core/sandbox/`. Code should import from `core/`; the
top-level names exist so older imports keep working.

`saleha/tools/` is the ToolForge registry (`saleha/tools/ast_inspector.py`,
`saleha/tools/release_manager.py`, `saleha/tools/base.py`'s `tool_registry`),
consumed by
`core/skills/tool_forge.py`, `core/loop/agentic_loop.py` and
`core/swarm/octopus_coordinator.py`. It is a different thing from the root
`tools/` directory, which holds one standalone maintenance script
(`tools/code_quality_auditor.py`).

### The five agent/skill directories, and why none of them is redundant

Five directories have agent-ish names and a real loader each. They are not
duplicates and should not be merged.

| Directory | What it actually is | Loaded by |
| --- | --- | --- |
| `saleha/agents/` | Executable `BaseAgent` subclasses (planner, coder, tester) | Direct import; the orchestrator instantiates them |
| `saleha/skills/agent_*.md` | Persona specs, YAML frontmatter + prompt body | `core/platform/agent_profile_loader.py` |
| `souls/` | Persona identity, style and sampling parameters | `core/cognitive/soul_engine.py`, `cli/soul_cli.py`, `POST /api/souls/use` |
| `saleha/specs/agent_specs/*.md` | Documentation paired 1:1 with `skills/agent_*.md` | Documentation, not a code path |
| `.agents/skills/` | Repo automation (pre-commit gate, self-improve wrapper) | Not a persona system |

`saleha/core/platform/agent_profile_loader.py` hardcodes `saleha/skills/` and
`saleha/core/cognitive/soul_engine.py`
hardcodes `souls/`, so relocating either directory breaks a real runtime lookup.
The consumers of `agent_profile_loader` are `core/workflow/dag_engine.py`,
`core/loop/deliberation_engine.py` and `cli/repl.py` (default profile
`agent_sde`).

---

## `saleha/core/` -- subpackages

<!-- saleha:generated:core-subpackages -->
43 subpackages under `saleha/core/` (counted from `git ls-files`).
<!-- /saleha:generated:core-subpackages -->

Grouped by what they do. The generated table lists the public-name count
declared by each subpackage's `__init__.py`; `0` means a namespace package
whose members are imported by module path -- normal, not a defect.

<!-- saleha:generated:core-public-counts -->
| Package | Public names |
|---|---|
| `a2a/` | 14 |
| `aft/` | 45 |
| `aiep/` | 46 |
| `alignment/` | 14 |
| `architecture/` | 14 |
| `clone/` | 0 |
| `cognitive/` | 46 |
| `composer/` | 5 |
| `daemons/` | 0 |
| `db/` | 0 |
| `devops/` | 0 |
| `docs/` | 0 |
| `editing/` | 0 |
| `enri/` | 2 |
| `git/` | 0 |
| `github/` | 0 |
| `governance/` | 0 |
| `graph/` | 28 |
| `harness/` | 19 |
| `identity/` | 34 |
| `ipc/` | 7 |
| `knowledge/` | 12 |
| `loop/` | 35 |
| `memory/` | 24 |
| `platform/` | 33 |
| `plugins/` | 7 |
| `polyglot/` | 0 |
| `project/` | 0 |
| `rag/` | 28 |
| `research/` | 53 |
| `review/` | 0 |
| `rsi/` | 84 |
| `sandbox/` | 10 |
| `security/` | 13 |
| `skills/` | 5 |
| `swarm/` | 58 |
| `telemetry/` | 28 |
| `training/` | 31 |
| `ui/` | 5 |
| `verification/` | 38 |
| `vision/` | 3 |
| `voice/` | 0 |
| `workflow/` | 26 |
<!-- /saleha:generated:core-public-counts -->

### Running the work

| Package | What it is |
| --- | --- |
| `loop/` | The agentic loop: self-healing, MCTS search, recursive solving, deliberation, repair search |
| `swarm/` | Octopus coordinator, PBFT consensus, GNN bridge, worker pool, quadratic voting, self-play arena |
| `workflow/` | SalehaFlow DAG engine -- multi-step task graphs |
| `research/` | Experimental engines outside the main pipeline (quantum compiler, webgpu, mech-interp) |

### Deciding what to do

| Package | What it is |
| --- | --- |
| `platform/` | Model providers, fallback chain, smart router, MCP, browser, LSP, LoRA swapping |
| `cognitive/` | Active inference, persona debate, soul engine, neuro-symbolic substrate |
| `alignment/` | PRM and reward-model machinery |
| `governance/` | Saleha measuring and improving its own security framework |
| `graph/` | Knowledge graph and Poincaré embeddings |

### Knowing and checking

| Package | What it is |
| --- | --- |
| `verification/` | Formal SMT, mutation pinning, proof receipts, oracle checks, cross-checking |
| `harness/` | Benchmarks (SWE-bench shape, real-task bench), `verdict`, `code_executor`, and `self_audit` |
| `telemetry/` | Metrics, traces, cost tracking |
| `review/` | Code review and technical-debt analysis |

### Remembering and reading

| Package | What it is |
| --- | --- |
| `memory/` | Episodic memory, project memory, knowledge graph |
| `rag/` | Vector store, graph RAG, semantic cache, BM25, repo context packing |
| `docs/` | Doc, changelog and API-doc generation |

### Doing it safely

| Package | What it is |
| --- | --- |
| `sandbox/` | Docker, Windows job objects, WASM, pre-warmed pools, execution policy |
| `security/` | Constitutional guard, red team, PQC guard, threat modeler, secrets vault |
| `harness/approval_gate.py` | The human-in-the-loop gate; see its docstring before changing action names |
| `devops/` | Deployment, infra, load and chaos testing, incident response |
| `ipc/` | Inter-process communication |

### Extending

| Package | What it is |
| --- | --- |
| `skills/` | The skill catalog, personas, tested handlers, evidence, cost governor, discovery, capability probe |
| `plugins/` | Plugin discovery, loading and manifests |
| `polyglot/` | Multi-language subsystem |
| `project/` | Scaffolding and multi-repo orchestration |

### The rest

Other subpackages (`a2a/`, `aft/`, `clone/`, `composer/`, `daemons/`, `db/`,
`editing/`, `enri/`, `git/`, `github/`, `identity/`, `knowledge/`, `rsi/`,
`training/`, `ui/`, `vision/`, `voice/`) are listed with their counts in the
generated table above and indexed in `ORCHESTRATOR.md` section 8. Loop-specific
modules include `saleha/core/loop/decide.py` (bug-or-feature classification by
real reproduction) and `saleha/core/loop/self_loop.py`.

---

## `apps/` and `packages/` -- the TypeScript side

<!-- saleha:generated:architecture-ts-packages -->
    apps/marketplace    238   Agent marketplace: browse, checkout, dashboard, evals
    apps/desktop         52   Tauri shell; launches the Python backend as a sidecar
    apps/web             27   Next.js app, calls the Python backend over HTTP
    apps/landing          8   Astro marketing site

    packages/ui          13   Shared React/Tailwind components
    packages/api          7   tRPC routers for the web app's own endpoints
    packages/core         8   Shared TypeScript utilities
    packages/db           4   Prisma schema, for the web app's own data
    packages/auth         3   Session helpers
    packages/cli          3   TS CLI
<!-- /saleha:generated:architecture-ts-packages -->

None of these re-implement agent logic. They are clients of the Python runtime
over HTTP. `packages/db` and `packages/api` back the web app's own concerns and
hold no agent state.

---

## `souls/` -- 10 personas

Ten persona packages (`alchemist`, `architect`, `artisan`, `auditor`,
`minimalist`, `sage`, `sentinel`, `sovereign`, `speedrunner`, `sre`), each a
directory with `IDENTITY.md`, `SOUL.md`, `STYLE.md` and `soul.json`, plus a flat
`<name>.soul.md` at the top level. Loaded and validated by
`core/cognitive/soul_engine.py`.

These govern prompt *flavour* and sampling parameters. They are distinct from
`saleha/skills/agent_*.md`, which govern *role and task selection*. Root
`SOUL.md` documents only the `souls/` system and does not mention `agent_*.md` --
an omission rather than a false claim.

---

## Where the rules live

| File | Role |
| --- | --- |
| `AGENTS.md` | The shared contract every agent in this repo follows. Loads in full every session. |
| `NOTEBOOK_IMPORT.md` | The audit ledger -- one section per pass, with evidence. Long, and written by several agents; treat any single claim in it as needing its own check. |
| `ORCHESTRATOR.md` | A per-directory index of what was audited and what was not. Its file counts predate several passes; regenerate rather than trusting them. |
| `AGENTSKILLS.md` | Capability module index for the tool-calling system. Documentation only. |
| `EVALS.md` | Evaluation harness documentation. |
| `.agents/rules/` | Rules; `agents.md` is now only a pointer to `AGENTS.md`. |
| `.agents/scripts/preflight_lint.py` | The pre-commit AST gate. Never bypass it. |

---

## Known gaps in this document

Stated rather than left to be discovered:

- `apps/landing/` was counted but its contents were not read.
- The `core/` subpackages were identified and their first-line docstrings read;
  they have not each been audited. Where a docstring was absent or hedged, that
  is recorded in `ORCHESTRATOR.md` section 8, not here.
- `saleha/experimental/` has been read in earlier passes -- several were
  deleted as fabrications, the rest annotated -- but the audio/C++ files in
  that tree were never read.
- No claim is made here about whether any subsystem is *good*. It is only
  documented. `saleha selfaudit` measures what actually runs.
