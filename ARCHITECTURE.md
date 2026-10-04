# Saleha: System Architecture

This document describes what the codebase actually contains and how the pieces fit together. Forward-looking design ideas that are not implemented yet are called out explicitly as such, or left to the roadmap.

---

## High-level layout

```text
saleha-0.1/
├── apps/
│   ├── desktop/          # Tauri desktop shell; launches the Python backend as a sidecar
│   ├── web/              # Next.js web app; calls the Python backend over HTTP
│   └── landing/           # Astro marketing/landing site
├── packages/
│   ├── ui/               # Shared React/Tailwind components used by web + desktop
│   ├── db/               # Prisma schema (used by the web app's own data, not the Python core)
│   ├── api/               # tRPC routers for the web app's own endpoints
│   ├── auth/              # Session/auth helpers for the web app
│   └── core/              # Shared TypeScript utilities for the JS apps
├── saleha/               # Python package: the actual agent runtime
│   ├── agents/            # PlannerAgent, CoderAgent, TesterAgent, DebuggerAgent, base classes
│   ├── cli/                # Click CLI, TUI, REPL, dashboards
│   ├── core/               # Agentic loop, indexing, sandboxing, memory, routing, souls, etc.
│   ├── server/             # Dependency-light HTTP/SSE REST API + browser UI
│   └── tests/               # The suite; run it for the current count
├── souls/                # SoulSpec persona packages (soul.json + SOUL.md/IDENTITY.md/STYLE.md per persona)
├── rust/                 # Experimental Rust crates (zkVM/blockchain research) — separate subsystem
├── contracts/             # Solidity contracts — separate subsystem
├── pyproject.toml
└── package.json           # JS monorepo workspace root (apps/, packages/)
```

The Python package under `saleha/` is the core product: the CLI, the agent loop, and the web server. `apps/web` and `apps/desktop` are thin clients that talk to it over HTTP — they do not re-implement agent logic in TypeScript. `packages/db`, `packages/api`, and `packages/auth` back the web app's own concerns (e.g. any account/session data it stores), not the Python core's state.

`rust/` and `contracts/` are separate, self-contained experiments (a zkVM/blockchain research area and a set of Solidity contracts, respectively). As of this writing they are not wired into the agent runtime described below; treat any diagram or claim elsewhere suggesting otherwise as aspirational.

---

## Core subsystems (Python, `saleha/core/`)

### Agentic loop and orchestration

`saleha/core/loop/agentic_loop.py` drives the plan → edit → test → repeat cycle used by `saleha run`/`saleha agent`. `saleha/agents/` defines role-specific agents (planner, coder, tester, debugger); `saleha/core/swarm/team_orchestrator.py` and `SalehaOrchestrator` coordinate multiple roles for `saleha team`/`saleha project`. `saleha/core/workflow/dag_engine.py` provides a task-dependency DAG for parallelizable multi-step goals (`saleha dag`).

### Codebase understanding

`saleha/core/graph/codebase_indexer.py` builds an AST-based symbol index and generates/applies unified diffs (`SmartPatcher`). `saleha/core/rag/fast_search.py` provides local code search. `saleha/core/rag/graph_rag.py` and `saleha/core/graph/graph_memory.py` implement a lightweight retrieval/graph-memory layer over indexed code and prior interactions. `saleha/core/graph/dependency_graph.py` and `saleha/core/graph/change_impact.py` build import/call graphs and estimate blast radius of a change.

### Execution and safety

`saleha/core/harness/sandbox_runner.py` runs code in a restricted subprocess (timeouts, resource limits); `saleha/core/sandbox/docker_sandbox.py` does the same inside a Docker container when available. `saleha/core/verification/security_scanner.py` is an AST-based static analyzer flagging patterns like `shell=True`, bare `except:`, string-built SQL, and hardcoded secrets (`saleha sast`). `saleha/core/harness/approval_gate.py` and `saleha/core/sandbox/execution_policy.py` implement a human-in-the-loop gate for risky operations. `saleha/core/telemetry/audit_log.py` and `saleha/core/security/merkle_provenance.py` keep an append-only, hash-chained log of actions (`saleha merkle-audit` verifies the hash chain — this is a straightforward Merkle/hash-chain integrity check, not a blockchain).

### Model access

`saleha/core/platform/model_provider.py` and `saleha/core/platform/smart_router.py` route requests to configured backends — local Ollama models by default, with optional cloud providers. `saleha/core/training/dynamic_lora_router.py` and `saleha/core/training/lora_tuner.py` are experimental hooks for routing to/training LoRA adapters; treat these as in-progress rather than production-hardened.

### Coordination modules ("swarm" naming)

Several modules use "swarm" and consensus-related terminology in their names and docstrings. Concretely:

- **`saleha/core/swarm/swarm_consensus.py`** — a propose/prepare/commit voting scheme among named agent roles (e.g. `ArchitectAgent`, `CoderAgent`, `SecurityAgent`, `TesterAgent`), used to gate whether a proposed patch is accepted. It runs in-process; there is no networked quorum of independent nodes, and it has not been validated against formal Byzantine fault-tolerance properties. `saleha consensus` prints its current validator/proposal state.
- **`saleha/core/swarm/quadratic_voting.py`** — a quadratic-cost voting/allocation mechanism for weighing competing proposals (`saleha quadratic-vote`). This is a real, working scoring algorithm.
- **`saleha/core/research/hyperbolic_engine.py`** — computes distances and attractor-basin assignments in a 16-dimensional Poincaré ball, used as a heuristic to route a task to one of ten labeled "departments" (kernel, security, reasoning, etc.). It's real, tested vector math used for routing/classification — not a claim about spatial reasoning or emergent cognition.
- **`saleha/core/swarm/emergence_detector.py`** — heuristics for detecting circular message patterns or inequality in agent workload (Gini-coefficient-style metrics) across logged agent interactions.

These are genuine pieces of logic worth describing plainly. Framing them as "PBFT Byzantine consensus" or "sovereign swarm intelligence" overstates what a single-process voting/scoring function does.

### Subsystems added 2026-09-22 (audited 2026-09-23)

AgentPC (`saleha/core/sandbox/agent_pc.py`: per-agent workspace, job-object sandbox, hash-chained
flight log), alignment rewards (`alignment/`: sandboxed test reward that only
counts when the tests ran to the end, plus heuristic AST rubrics), a heuristic
PRM-guided search (`saleha/core/alignment/prm_mcts_engine.py`), self-correction (`saleha/core/loop/self_correction.py`:
three canned AST transforms plus an optional external patcher, each strategy
named in the result), the SalehaFlow DAG engine (`workflow/`: code nodes run in a
job-object subprocess), and arm agents for TypeScript contracts (regex-based,
`polyglot/`), inline-style HTML layout (`vision/`, no real browser), SQLite
migration checks (`db/`), and conflict merging (`git/`). Each was audited and its
fabrications fixed; the limits above are what remains true.

### Formal verification (one real prover, one scaffold)

`saleha/core/verification/formal_smt_verifier.py` genuinely calls Z3 (`z3.Solver()`): division-by-zero
safety and guarded-index obligations are checked for real, extended to linear
expressions (passes 39/67). Only `saleha/core/verification/formal_verifier.py`'s Lean 4 output is still
an unverified scaffold (`lean_verified=False` by construction) -- real Lean
checking needs a toolchain not installed here. If that changes, it belongs in
the roadmap until it exists.

### The orchestrator family, audited 2026-09-07

All 8 orchestrator classes were read end-to-end and probed with two unrelated
goals each, to see whether the output actually depends on the request.

**Real (fixed in earlier passes):**

- `SalehaOrchestrator` (`saleha/orchestrator.py`), `TeamOrchestrator`,
  `DebateConsensusOrchestrator`, `ToTOrchestrator` — real model calls, real
  sandboxed execution. The hardcoded-score defects in these were fixed in the
  sixth pass; `team_orchestrator` additionally records swarm handoffs as of the
  eleventh.

**Templates — zero model calls, output independent of the request:**

- **`AutonomousRepoOrchestrator`** (`saleha/core/project/repo_orchestrator.py`, `/autopr`) —
  **fixed 2026-09-07.** Was the most dangerous of the group: it returned
  `tests_passed=True` unconditionally with no test ever run, invented two
  `files_modified` paths from the goal slug that did not exist on disk, and
  emitted a PR body asserting "5/5 PASSED", "0 CWE vulnerabilities" and
  "verified inside Ephemeral Container Sandbox". The chat command printed
  "Branch Created" and "100% Invariants Passed" for a branch never created. It
  now reads real `git status`, reports `tests_passed=None` unless a caller
  supplies a real run, and lists unrun checks as unrun. Branch creation is
  opt-in.
- **`CloudInfraOrchestrator`** (`saleha/core/devops/cloud_infra_orchestrator.py`, `cloud-plan`) —
  **template; relabelled honestly 2026-09-07.** Measured: "Design a
  multi-region Postgres cluster" and "Write a haiku about frogs" produce
  byte-identical Kubernetes manifests, Helm values, IAM policy and CI/CD
  workflow; the Terraform differs on exactly 3 lines, all the echoed goal
  string. Reading it in full also found that the provider option only
  substitutes a name — ask for `gcp` and you get AWS with `hashicorp/gcp` in
  required_providers, not a real provider address, so it cannot
  `terraform init` — and that the "least-privilege" IAM policy grants its
  actions on `"Resource": "*"`. `security_score` is `None` now (no analysis
  ran), the cost is labelled a constant, `is_template` and `caveats` travel
  on the result, a non-AWS request prepends a warning into the Terraform
  itself, and `--output-dir` writes a `README-SALEHA.md` listing every caveat
  beside the files.
- **`SiliconCircuitOrchestrator`** (`saleha/core/research/silicon_circuit_orchestrator.py`,
  `silicon-build`) — **template; relabelled honestly 2026-09-07.** "4-bit
  ripple carry adder" and "UART receiver with parity check" differ by one
  comment line; the same fixed ALU is emitted for both. The invented figures
  are gone: `estimated_lut_count=184` and `estimated_max_freq_mhz=450.0` were
  literals with no synthesis behind them, and the 450 contradicted the
  400 MHz the SDC file emitted by that same function asks for. LUT count and
  `is_synthesizable` are `None`, the frequency is reported as
  `sdc_target_freq_mhz`, and the "self-checking UVM testbench" claim is
  dropped — it is plain Verilog with one hardcoded vector.
- **`MultiRepoOrchestrator`** (`saleha/core/project/multirepo_orchestrator.py`, `multirepo`) —
  **template; relabelled honestly 2026-09-07.** No repository is ever read.
  The PR body used to end with three ticked checkboxes — "AST compatibility
  verified", "End-to-end integration tests passing" — for checks that exist
  nowhere in the module: the same fabricated-green defect as `/autopr`, but
  once per repository. They are unticked now and labelled as work for the
  person doing the migration. `is_atomic=True` is removed (nothing here can
  make cross-repo changes atomic), `files_changed` is renamed `likely_files`
  and `diff_content` to `example_diff` since both are guesses from the repo
  name, and `breaking_changes_identified` is now `likely_contract_repos` — a
  heuristic on the name, not an inspection.

### More grandiosely-named commands, audited 2026-09-06

Following the same pattern as the two sections above, 8 more CLI commands with research-sounding names were read end-to-end (CLI wiring through to the real `saleha/core/` implementation) to check what they actually do:

- **`silicon-build`** — see `SiliconCircuitOrchestrator` above; relabelled honestly 2026-09-07.
- **`causal-eval`** (`saleha/core/cognitive/causal_world_model.py`) — **partially real as of 2026-09-07.** It used Pearl-hierarchy vocabulary while `simulate_l2_intervention` called the identical code path as the association layer — measured, both returned 120.0. `graph_surgery()` now implements the do-operator: intervening on a variable severs its incoming edges. Verified — `do(latency_ms)` cuts both `use_async_io -> latency_ms` and `has_memory_cache -> latency_ms`, moving the answer from 120.0 to 150.0, which the old code could not do for any input. Where surgery severs nothing the report says so via `differs_from_association`. Still true: the graph is hand-written and not derived from the codebase being evaluated, the weights are judgement calls, and L3 does no abduction — now recorded as `abduction_performed=False`.
- **`explain-code`** (`saleha/core/research/mech_interp.py`) — **was a template; rebuilt 2026-09-07 and renamed in substance.** It previously classified lines with four `substring in line` buckets at a fixed score each, so `x = "raise the roof"` was a "defensive error guard circuit" at 0.95 confidence, and across a 305-line file the only distinct scores were the four bucket constants. It imported `ast` and `re` and called neither. It now parses the file: classification comes from the AST node type, and the report adds per-function cyclomatic complexity, annotation/docstring coverage, enclosing scope, and bare-`except` detection. Complexity is cross-checked against `radon` over all of `saleha/core/` — 472 functions, 0 mismatches. The "mechanistic interpretability" claim is dropped rather than faked: that needs model activations Ollama does not expose. `MechInterpEngine` remains an alias of `CodeStructureEngine` for existing callers.
- **`emergence-check`** (CLI wiring only; `saleha/core/swarm/emergence_detector.py` itself is real, see above) — **was a template in this wiring; fixed 2026-09-07.** The CLI called the real detector's `evaluate_swarm_health()` with zero data ever fed to it (nothing in the repo called the singleton's `record_message()`), so it deterministically printed "Swarm communication is idle and healthy" every time, regardless of agent activity. Two things were missing and both are now in place: `TeamOrchestrator.run_team_workflow` records its real handoffs (PM → Designer → Coder → Security → QA, plus both directions of the Verifier↔Debugger healing loop), and events persist to `~/.saleha/swarm_messages.jsonl` because the CLI runs in a different process from the workflow it asks about. An empty history now reports that there is nothing to judge (`has_data=False`) instead of calling an empty graph healthy. Verified end-to-end across processes: a stuck healing loop recorded in one process is detected and reported as an anomaly by `emergence-check` in another.
- **`quantum-sim`** (`saleha/core/research/quantum_compiler.py`) — **real; renamed and a live bug fixed 2026-09-07.** The single-qubit maths was always correct. Two problems were not: it was marketed as an "M-theory Tensor Simulator" with "11-dimensional" state and entanglement (there is one qubit, no tensor product, and `dimensions=11` was referenced by nothing), and **unsupported gates were silently skipped** — `["H"]` and `["H","Z","S","T","CNOT","Y"]` returned identical distributions while the summary still listed all six. Z, S, T and Y are implemented now (verified against the identities `HZH = X` and `T·T = S`), the state is complex, and two-qubit gates are rejected by name with a reason rather than ignored. This module had no tests at all, which is how the no-op survived; it has 19 now.
- **`recursive`** (`saleha/core/loop/recursive_solver.py`) — **real, but misnamed; the hardcoded half was fixed 2026-09-07.** Real LLM calls (via `BaseAgent.think()`) and real sandboxed self-healing execution genuinely happen. The advertised "7-node network" is still one class making a linear sequence of ~5 method calls (not recursive, not a network) — the name still overstates the shape. But the centerpiece "multi-path reasoning" step no longer returns 3 hardcoded `ReasoningPath` objects with fixed scores: the three framings are now prompt inputs, each path is analysed against the actual goal and scores its own suitability, and a tie at the top is reported as a tie rather than silently resolved. Previously `path_b`'s hardcoded 9.0 won for every input ever submitted.
- **`cognitive`** (`saleha/core/cognitive/cognitive_engine.py`) — **four text heuristics; the dangerous claim removed 2026-09-07.** It scored a "Temporal/Spatial/Ethical/Reasoning Vector", each one regex, with `ast` imported and never called (the `saleha/core/research/mech_interp.py` defect again). The real problem was the **positive claim**: a regex matching nothing was reported as an assurance. Measured — code POSTing a user's private keys to a remote host scored **100/EXCELLENT** with "Zero unconsented telemetry or surveillance mechanisms found", while the literal string `x = "telemetry"` in a comment scored 75. Every "nothing found" message now states what was actually searched, and the summary says the score is four text patterns with arbitrary weights, not a measurement.
- **`constitutional-check`** (`saleha/core/security/constitutional_guard.py`) — **a four-pattern regex screen; the compliance verdict removed 2026-09-07.** Its docstring claimed five rules including "No unauthorized network sockets" and "No obfuscated payload execution"; there were four rules and neither of those had a pattern. `is_compliant` was True whenever no regex matched, so code that walks `/` deleting every file, ships `/etc/passwd` to a remote socket and execs a downloaded payload was reported **COMPLIANT**. `is_compliant` is gone, replaced by `matched_rules`; the summary names the four patterns checked, says a miss is not a safety verdict, and points at `saleha sast` for the real AST scanner. It still has nothing to do with Constitutional AI as the term is used — no model, no self-critique, no revision.

None of these are disqualifying on their own — same conclusion as the swarm/consensus and formal-verification sections above — but as a set they show the same naming pattern recurring across a large fraction of the CLI's more exotic commands. Treat any command name here as "at least worth reading the real implementation before repeating the claim," not as ARCHITECTURE.md having already cleared it.

### Souls (persona) system

`saleha/core/cognitive/soul_engine.py` loads persona packages from `souls/<name>/`, each with a `soul.json` (name, archetype, cognitive params like temperature/top_p, allowed tool list) validated against a schema in `souls/schema/v1/`, plus `SOUL.md`/`IDENTITY.md`/`STYLE.md` prose files. `SoulPackage.render_system_prompt()` assembles these into a system prompt injected into an agent's context. Ten soul packages ship today: `architect`, `artisan`, `auditor`, `sage`, `sentinel`, `sovereign`, `speedrunner`, `sre`, `alchemist`, `minimalist`. This is a real and reasonably well-structured prompt-engineering layer for giving agents a consistent voice/constraint set — it changes what gets put in the system prompt, not the model's underlying capabilities.

### Other notable modules

`saleha/core/loop/agentic_loop.py` (the ReAct loop behind `saleha agent`/`saleha run`: eight repo-sandboxed tools -- `list_dir`, `read_file` with optional line ranges, `get_file_outline`, `find_symbols`, `search_repo`, `run_code`, plus `patch_file`/`write_file` under `--write` and the approval gate. Completion is gated on evidence, not on the model's word: a crashed call, a duplicate call, and a policy-blocked write all license nothing, and a run whose every patch attempt failed is refused rather than reported green -- see `NOTEBOOK_IMPORT.md` pass 53 for the measured defects behind each gate), `saleha/core/vision/browser_agent.py`/`saleha/core/vision/browser_runner.py` (headless browser DOM/console checks), `saleha/core/harness/real_task_bench.py` (**the honest measurement path** — twelve self-contained problems, each carrying a deliberately wrong implementation that the test must fail against before any run starts; exposed as `saleha benchmark-local`), `saleha/core/harness/swe_bench_harness.py` (a sandbox self-check — it executes pre-written correct code to confirm the executor observes its output; it is **not** SWE-bench and invokes no model, see its own docstring), `saleha/core/harness/swe_bench_runner.py` (real SWE-bench `predictions.jsonl` generation against an actual repo checkout, for when scored-SWE-bench infrastructure is available), `saleha/core/platform/mcp_engine.py`/`saleha/core/platform/mcp_hub.py` (Model Context Protocol client/server support), `saleha/core/github/pr_generator.py` (PR body/diff generation), `saleha/core/docs/changelog_generator.py`, `saleha/core/devops/chaos_engine.py`/`saleha/core/devops/load_tester.py` (basic fault-injection and load-testing helpers), `saleha/core/voice/voice_engine.py`/`saleha/core/voice/full_duplex_voice.py` (local STT/TTS wiring, hardware/driver-dependent). Not all modules in `saleha/core/` are equally exercised by tests or CLI commands; the test suite (`saleha/tests/`) is the most reliable signal for what's actively maintained.

---

## Interfaces

### CLI (`saleha/cli/`)

Built on Click, the `saleha/cli/commands/` package registers the CLI surface, from core workflow commands (`run`, `agent`, `team`, `plan`, `scan`, `refactor`) to diagnostics (`status`, `doctor`), memory (`memory list/search/stats`), and the coordination-module commands described above. `saleha tui` launches a full-screen terminal UI (`saleha/cli/tui_app.py`, `saleha/cli/tui_canvas.py`); `saleha repl`/`saleha chat` provide REPL-style sessions.

### Web server (`saleha/server/web_server.py`)

A dependency-light HTTP/SSE server exposing REST endpoints for the core engines above (status, agents, scan/diff/patch, sandbox exec, memory, RAG, security scan, etc.) plus a browser-based UI. Some endpoints listed in the server's own module docstring (e.g. WASM, P2P fuzzing, spatial UI generation, post-quantum crypto, native compilation) are placeholders/stubs for future work, not implemented features — see the server module docstring and treat anything not backed by a corresponding `saleha/core/` module as aspirational.

Read in full and audited 2026-09-11 (pass 43, `NOTEBOOK_IMPORT.md`): eight endpoint-level fabrications found and fixed (`/api/workflow/dag`, `/api/hardware/accel`, `/api/vault/ticker`, `/api/voice/dispatch`, `/api/ast/merge`, `/api/db/seed`, `/api/git/pr/generate` — each previously returned hardcoded or misrepresented results regardless of input). `saleha/server/admin_metrics.py` (the `/api/admin/*` panel) was already honestly audited in an earlier pass and needed no logic change. `saleha/server/swarm_stream_hub.py` is a separate, optional FastAPI app (the `[realtime]` extra) providing a genuine WebSocket push channel for swarm telemetry — not started by default, not the same process as `saleha/server/web_server.py`'s zero-dependency `http.server` core, and does not duplicate `/api/v2/swarm/execute` (the one real implementation of that endpoint lives in `saleha/server/web_server.py`).

### Web app (`apps/web`)

A Next.js (App Router) application. Confirmed working integration: it calls the Python backend directly over HTTP (e.g. `fetch("http://127.0.0.1:8000/api/v2/swarm/execute")` in `src/app/page.tsx`) for code execution and agent/swarm requests.

### Desktop app (`apps/desktop`)

A Tauri v2 application. It launches the Python backend as a bundled sidecar process on startup and polls until it's ready, then talks to it over the same HTTP API used by the web app (`src/App.tsx`). This wiring was completed recently as part of ongoing integration work.

The Rust side (`src-tauri/src/main.rs`) was read and audited in full: it manages the sidecar's whole lifecycle for real -- picks a free port to avoid clashing with anything already bound to 8000, kills the entire PyInstaller-bootloader process tree (not just the handle it holds) on window close, guards spawn/respawn behind a `start_lock` mutex specifically because React StrictMode's double-mount in development reproduced two live Python servers, and respawns with capped backoff on an unexpected exit. `cargo check` is clean (0 warnings).

To build the desktop app locally, `pip install -e ".[desktop]"` (or `.[all]`, which also includes it) is required first -- the build shells out to `scripts/build_desktop_sidecar.py`, which needs PyInstaller to bundle the Python backend into the sidecar binary Tauri launches. Without it, the build fails immediately with "No module named PyInstaller"; this was undocumented and untested until it was found and fixed here.

Build-command ownership is split deliberately and must stay that way: `package.json`'s `build`/`dev` scripts are *only* `tauri build` / `tauri dev`, and `tauri.conf.json`'s `beforeBuildCommand`/`beforeDevCommand` do the pre-work (sidecar build, then `vite build` or `vite`). Previously both files assumed the other was the outer step -- `pnpm build` ran `tauri build`, which ran `beforeBuildCommand: "pnpm build"` again -- so the build recursed, rebuilding the 2.5GB sidecar each pass, until Windows rejected the command line after `NODE_PATH` had been appended ~70 times. A verified full build now takes about 2m35s and produces `src-tauri/target/release/saleha-desktop.exe`. Note it produces a raw `.exe`, not an installer: no `bundle.active`/`bundle.targets` is configured, which looks deliberate given the sidecar's size.

The frontend previously rendered a "Chain-of-Thought Reasoning" panel with hardcoded text (fixed pipeline stage names, a literal "PBFT Quorum: 16/19 agents reached 98.1% consensus" string) that never reflected an actual run -- fixed to render the real per-stage data (`agent_role`, `status`, `duration_ms`, `output_summary`) `/api/v2/swarm/execute` already returns.

### rust/ and contracts/

`rust/` contains multiple Cargo crates (a zkVM guest, an "intent kernel," experimental cores) exploring zkVM/blockchain ideas; `contracts/` contains Solidity contracts (escrow, marketplace, a DAO, bridging). Both are self-contained experiments today, developed and tested independently of the Python agent runtime and the web/desktop clients. If/when real integration lands, it should be documented here as a fact, not assumed in advance.

---

## Testing

```bash
PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/ -q
```

`saleha/tests/` covers CLI commands, core modules, and the web server's REST surface. Run `python -m pytest saleha/tests/ -q` for the current pass/skip counts rather than quoting them here, since they move with every change. Some tests are environment-dependent (Docker, a running Ollama instance, browser drivers); check locally for current pass/fail status.
