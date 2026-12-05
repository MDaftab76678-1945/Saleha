# Saleha: System Architecture

What the repository actually contains, folder by folder. Every count here comes
from `git ls-files` and every "what it does" is read from the code, not from a
docstring alone -- where a docstring disagreed with the code, the code won and
the disagreement is noted.

Regenerate the counts after any structural change:

    git ls-files | cut -d/ -f1 | sort | uniq -c

Directory counts are `<n> files (git ls-files)`. The "Public" column under
`saleha/core/` is different: it counts names a subpackage re-exports, measured by
importing it and reading `dir()`. Regenerate that with:

    python -c "import importlib,sys; [print(n, len([x for x in dir(importlib.import_module('saleha.core.'+n)) if not x.startswith('_')])) for n in sys.argv[1:]]" loop swarm workflow platform

If a number here disagrees with the command, the command is right and the line
below is stale.

---

## Top level

    saleha/       991   Python package -- the product
    apps/         321   TypeScript clients (4 apps)
    rust/         203   Rust workspace, 45 members
    souls/         52   SoulSpec persona packages
    scripts/       48   Training, build and CI scripts
    .agents/       39   Agent rules, skills and the pre-commit gate
    packages/      37   Shared TypeScript libraries
    contracts/     37   Smart contracts -- CosmWasm + Solidity, see below
    docs/          27   Reference docs and a generated doc site
    .claude/        8   Claude Code rules (a pointer to AGENTS.md)
    templates/      8   `saleha new` project templates
    examples/       8   Runnable examples
    .github/        7   CI workflows
    editors/        3   VS Code extension
    bench/          2   Benchmark harness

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

    tests/         402   The suite
    core/          366   33 subpackages, the bulk of the system
    cli/            53   Click CLI, TUI, REPL, dashboards
    skills/         43   `agent_*.md` persona specs + a few .py skills
    specs/          43   Markdown specs PAIRED with skills/ (one per persona)
    server/          9   REST/SSE HTTP API
    tools/           6   ToolForge output registry (see note below)
    harness/         5   Thin re-export layer over core/harness/
    sandbox/         5   Thin re-export layer over core/sandbox/
    experimental/   16   aionx/ and jarvis/ -- unwired experimental engines
    ci/              2   CI bot
    desktop/         2   Python side of the desktop integration
    agents/         34   Executable agent classes
    orchestrator.py  1   The plan -> code -> test -> review pipeline
    main.py          1   Entry point
    STRUCTURE.md     1   Older structure doc, partly superseded by this one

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

## `saleha/core/` -- 33 subpackages

Grouped by what they do. "Public" is the number of names a subpackage's
`__init__.py` re-exports; `0` means the package is a namespace only and its
members are imported by module path -- which is normal, not a defect.

### Running the work

| Package | Public | What it is |
| --- | --- | --- |
| `loop/` | 23 | The agentic loop: self-healing, MCTS search, recursive solving, deliberation, repair search |
| `swarm/` | 65 | Octopus coordinator, PBFT consensus, GNN bridge, worker pool, quadratic voting, self-play arena |
| `workflow/` | 33 | SalehaFlow DAG engine -- multi-step task graphs |
| `research/` | 1 | Experimental engines outside the main pipeline (quantum compiler, webgpu, mech-interp) |

### Deciding what to do

| Package | Public | What it is |
| --- | --- | --- |
| `platform/` | 31 | Model providers, fallback chain, smart router, MCP, browser, LSP, LoRA swapping |
| `cognitive/` | 28 | Active inference, persona debate, soul engine, neuro-symbolic substrate |
| `alignment/` | 14 | PRM and reward-model machinery |
| `governance/` | 0 | Saleha measuring and improving its own security framework |
| `graph/` | 35 | Knowledge graph and Poincaré embeddings |

### Knowing and checking

| Package | Public | What it is |
| --- | --- | --- |
| `verification/` | 20 | Formal SMT, mutation pinning, proof receipts, oracle checks, cross-checking |
| `harness/` | 25 | Benchmarks (SWE-bench shape, real-task bench), `verdict`, `code_executor`, and `self_audit` |
| `telemetry/` | 28 | Metrics, traces, cost tracking |
| `review/` | 0 | Code review and technical-debt analysis |

### Remembering and reading

| Package | Public | What it is |
| --- | --- | --- |
| `memory/` | 22 | Episodic memory, project memory, knowledge graph |
| `rag/` | 38 | Vector store, graph RAG, semantic cache, BM25, repo context packing |
| `docs/` | 0 | Doc, changelog and API-doc generation |

### Doing it safely

| Package | Public | What it is |
| --- | --- | --- |
| `sandbox/` | 7 | Docker, Windows job objects, WASM, pre-warmed pools, execution policy |
| `security/` | 1 | Constitutional guard, red team, PQC guard, threat modeler, secrets vault |
| `harness/approval_gate.py` | -- | The human-in-the-loop gate; see its docstring before changing action names |
| `devops/` | 0 | Deployment, infra, load and chaos testing, incident response |
| `ipc/` | 4 | Inter-process communication (the only subpackage no CLI/agent/orchestrator path references) |

### Extending

| Package | Public | What it is |
| --- | --- | --- |
| `skills/` | 2 | The skill catalog, personas, tested handlers, evidence, cost governor, discovery, capability probe |
| `tools/` | -- | See `saleha/tools/` above |
| `plugins/` | 0 | Plugin discovery, loading and manifests |
| `polyglot/` | 0 | Multi-language subsystem |
| `project/` | 0 | Scaffolding and multi-repo orchestration |

### The rest

`db/` (schema safety), `daemons/` (background autonomous work), `editing/`
(multi-file edits and diffs), `git/` (merge conflict resolution), `github/`
(issues and PRs), `training/` (datasets, LoRA, GRPO, DPO, distillation),
`vision/` (multimodal), `voice/` (speech), `ui/` (dashboards), plus loop
modules: `saleha/core/loop/decide.py` (bug-or-feature
classification by real reproduction) and `saleha/core/loop/self_loop.py`.

---

## `apps/` and `packages/` -- the TypeScript side

    apps/marketplace   235   Agent marketplace: browse, checkout, dashboard, evals
    apps/desktop        52   Tauri shell; launches the Python backend as a sidecar
    apps/web            24   Next.js app, calls the Python backend over HTTP
    apps/landing        10   Astro marketing site

    packages/ui         13   Shared React/Tailwind components
    packages/api         7   tRPC routers for the web app's own endpoints
    packages/core        7   Shared TypeScript utilities
    packages/db          4   Prisma schema, for the web app's own data
    packages/auth        3   Session helpers
    packages/cli         3   TS CLI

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
- The 33 `core/` subpackages were identified and their first-line docstrings read;
  they have not each been audited. Where a docstring was absent or hedged, that
  is recorded in `ORCHESTRATOR.md` section 8, not here.
- `saleha/experimental/` (16 files) has been read in earlier passes -- several
  were deleted as fabrications, the rest annotated -- but the audio/C++ files in
  that tree were never read.
- No claim is made here about whether any subsystem is *good*. It is only
  documented. `saleha selfaudit` measures what actually runs.
