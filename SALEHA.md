# SALEHA.md

Saleha's own agent loop reads this file every run and inserts it into the LLM
prompt (`saleha/core/loop/agentic_loop.py`). Not a replacement for `AGENTS.md`:
that is for coding agents, this is for the loop. The loop truncates at 1500
characters, so keep only what a small model needs immediately.

## Commands

    PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/ -q
    python .agents/scripts/preflight_lint.py

The encoding flag is required: this console is cp1252. Use `.venv` (3.14);
`.venv_train` is 3.11, below the required floor.

## Layout

`core/` = engines, one domain per subpackage. `cli/commands/` = CLI,
`server/web_server.py` = REST/SSE. `agents/`, `souls/`, `skills/agent_*.md` =
personas. `tests/` = suite. `contracts/` = on-chain, not wired to the loop.
`ARCHITECTURE.md` = folder map.

## Rules

1. Reproduce before editing: run the failing assert and read it first.
2. If a step did not run, say so. A fabricated green is the worst failure: a
   wrong answer gets caught by the next reader, a fake pass is built not to be.
3. Prove a claim by running it; check where its ground truth came from.
4. Run `preflight_lint.py` after editing -- it is the commit gate.
5. Non-Python work: the loop already receives that language's core semantics
   (`core/knowledge/data/languages.json`). `saleha lang brief <file>` prints it;
   a version there without a source URL is a bug, never a guess.
