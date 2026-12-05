# AGENTS.md -- Sovereign Specification & Contract for Saleha

Saleha is an independent, sovereign, local-first multi-agent AI coding and software engineering operating system. It does not depend on or subordinate itself to any third-party agent framework (Claude Code, Gemini, Cursor). All autonomous loops, orchestrators, and internal agents follow this contract. `.agents/rules/` points here. A shared rule lives **only here** -- if another file disagrees, this file wins.

**Architecture: Quad-Language Sovereign Core**
- **Python**: High-level reasoning, multi-agent orchestration (`saleha/orchestrator.py`), MCTS search, AST verification, and local Ollama model loops.
- **Rust**: Native execution kernel (`rust/intent-kernel/`, `rust/saleha-executor/`), bounded sandbox isolation, memory CRDT, and cryptographic proof logging.
- **C++**: Ultra-low-latency compute, lock-free IPC ring buffers (`rust/cpp-native/`), native tensor operations, and streaming audio DSP.
- **TypeScript**: Full-stack developer surface, cross-platform Tauri desktop application (`apps/desktop/`), and reactive UI monorepo (`packages/`).

Local-first by design via Ollama models (`qwen2.5-coder:3b`, `qwen3.5:4b`). No mandatory cloud subscriptions or external agent dependencies. `SALEHA_LOCAL_ONLY=1` strictly enforces offline execution across every subsystem.

## Core Verification & Non-Fabrication Invariants

A fabricated pass is worse than a wrong answer. A fake green is designed not to be caught. When a step cannot run, it must say so -- never return a reassuring default.

1. **Execution Reality**: Never report `success=True`, `PASSED`, or a completion verdict without physical subprocess execution and exit code 0.
2. **Ground-Truth Testing**: Every assertion must test physical ground truth, never self-generated or circular stubs. Tests must fail when code is mutated.
3. **No Suppress-and-Heal**: Never wrap unexpected crashes in empty try/except or fill missing values with `None` and report it as "healed". If an operation fails, log the genuine exception.
4. **No Synthetic Consensus**: Multi-agent quorum or BFT votes must evaluate physical AST blast-radius and test outputs, never hardcoded agreements.
5. **Side-Effect Verification**: Never claim a state mutation (e.g. database migration, model switch) occurred unless the physical side-effect was confirmed.

## Commands

```bash
# Tests. PYTHONIOENCODING is required -- this console is cp1252.
PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/ -q

# Commit gate (also runs automatically on commit). Never bypass it.
python .agents/scripts/preflight_lint.py

# TypeScript workspace -- every workspace must pass
npx turbo run typecheck
```

Never quote a pass/fail count from memory or from a doc. Run the suite.

## Code rules

1. **English only** in code, comments, docstrings and log strings. The user
   writes in Hindi; the code does not. Exception: non-English strings that are
   *data the feature needs* (detection patterns, keyword lists, test fixtures)
   stay -- removing those has broken real features twice.
2. **Leave zero editor diagnostics behind.** Do not dismiss one as
   "pre-existing". If a diagnostic is genuinely wrong, say why.
3. **No decorative emoji anywhere.** They raise `UnicodeEncodeError` on this
   machine's cp1252 console. This is a live crash, not a style preference.
4. **Initialise a variable before the branches that assign it.**
5. **Read the whole surrounding area before editing**, not just the line you are
   fixing. The same bug usually has siblings in the same file.
6. **Think before writing, not after.** Name the inputs that can reach the code
   -- empty, null, duplicate, malformed, "the step did not run" -- and decide what
   each should do *before* writing it. Tests confirm; they are not how the edge
   cases get discovered.
7. **Windows first.** `pathlib.Path` for paths; no POSIX-only modules
   (`resource`, `fcntl`) or signals without a guard.

## What you may do without asking

- **"Check karo" means check**: read whole files, run read-only probes and the
  tests to prove each finding, report, stop. No edits, no commits.
- **Edit only when asked to fix or build. Commit only when asked to commit.**
  Never push unless asked.
- Stage exact paths only -- never `git add .`, `git add -A` or `git commit -a`.
- Never run destructive git (`reset --hard`, `checkout .`, `clean`,
  `branch -D`) or discard uncommitted work without an explicit ask.

## Environment

- **Python: use `.venv` (3.14).** `.venv_train` is 3.11, below the
  `requires-python = ">=3.12"` floor -- training scripts only, never the suite.
- `PYTHONIOENCODING=utf-8` on every test run (cp1252 console).
- `OLLAMA_HOST` is set scheme-less (`0.0.0.0:11434`). urllib cannot open that,
  and `0.0.0.0` is a bind address, not a client address. Normalise both.
- `pip install -e ".[dev]"` alone is not enough: Z3 lives in `[formal]`.
- Local models: run `ollama list` for what is installed now. `qwen2.5-coder:3b`
  and `qwen3.5:4b` are the working pair; 3B/4B context is small, so never feed
  whole multi-file dumps into one prompt.
- `saleha-asi:latest` does not exist. It scored 0/5 and was deleted
  (commit `a464b68`). Do not assume it is there.

## Multi-Agent Workspace Coordination

- Autonomous development agents share the main worktree. Check `git status` and
  `COORDINATION.md` (gitignored) before claiming or reverting anything.
- Do not edit a file another agent is mid-way through. Record results and
  measured numbers in `COORDINATION.md` when you finish.
- Record every audit pass, with evidence, in `NOTEBOOK_IMPORT.md`.

## Where things are

| Path | What |
| --- | --- |
| `saleha/core/` | Python cognitive engines & category subpackages |
| `rust/` | Rust performance kernel (`intent-kernel`, `saleha-executor`) |
| `rust/cpp-native/` | C++ native compute & lock-free IPC ring buffer |
| `apps/desktop/` & `packages/` | TypeScript / Tauri cross-platform studio & UI monorepo |
| `saleha/cli/commands/` | CLI command implementations |
| `saleha/agents/` | Agent personas |
| `saleha/tests/` | The test suite |
| `.agents/scripts/preflight_lint.py` | The commit gate |
| `NOTEBOOK_IMPORT.md` | Audit ledger -- one section per pass, with evidence |
| `EVALS.md` | Measured model benchmark scores, each with its reproduce command |
| `SALEHA.md` | Read by Saleha's own agent loop into its LLM prompt; keep short, it is truncated |
| `ORCHESTRATOR.md` | Architecture; section 8 indexes unaudited files |
| `COORDINATION.md` | Multi-agent notes (gitignored) |

## What the user is building toward

Not instructions -- direction. Keep it in view when choosing an approach.

- **The octopus.** Many independent agents, one coordinating mind.
- **Self-building.** The system should improve its own design, write its own
  functions, build its own tools.
- **Small beating large.** Local-first is a constraint to win inside, not a
  limitation to apologise for.
- **Do not play it safe.** When asked for options, include the ambitious one.

The honesty work serves this: a system that fabricates its own results cannot
improve itself, because it cannot tell what actually worked.

## Working with this user

- **Reply in Hindi/Hinglish, in one line, in simple words.** Answer first. No
  headers, bullet lists or tables unless asked; detail goes in commit messages.
- **Never say a file is "done" or "clear."** Say what was examined and what was
  found. A green test count is not proof -- the tests may be asserting the bug.
- **Prove claims by running them.** Show the before/after of a real probe.
- **When told to choose, choose.** Do not hand the decision back.
- **Complete means complete.** One pass done properly beats five partial ones.
- **Be terse and cheap.** Minimal subagents, no over-testing, no narration.

## Keeping these files honest

Every session loads this contract in full, so its length is a cost paid on every
task. Keep rules lean, authoritative, and strictly focused on sovereign execution invariants.

- **Target: under 200 lines.**
- **No counts** -- module totals, test totals, command totals, pass numbers.
  They go stale silently. Write the command that produces the number instead.
- **No line-number references** into this or any file. They rot on the next edit.
- **No code snippets.** Point at a file instead; copies go out of date.
- Before adding a line, ask: *would removing this cause a real mistake?* If not,
  it belongs in a skill, a path-scoped rule, or nowhere.
