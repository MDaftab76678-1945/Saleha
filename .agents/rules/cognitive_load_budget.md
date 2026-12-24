---
trigger: model_decision
description: Context window reality and local Ollama model routing guidance.
---

# Context Budget & Local Model Routing

- Real context windows live in `saleha/core/platform/context_budget.py` (`KNOWN_CONTEXT_WINDOWS`) -- do not hardcode stale 2K/4K limits.
- Keep generation prompts concise for speed and attention quality on small local models; slice large files instead of dumping entire repositories.
- Working local pair (per `AGENTS.md`): `qwen2.5-coder:3b` (fast surgical edits) and `qwen3.5:4b` (planning/reasoning, pass `--no-think` when needed per `EVALS.md`).
- Deterministic work (AST parsing, syntax checks, symbol lookup) belongs in Python tools, not LLM tokens.
