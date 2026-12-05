---
name: sovereign-code-review
description: Cross-file code review grounded in RepoGraph blast radius, AST quality checks, and physical test evidence.
---

# Sovereign Code Review

## Workflow
1. Inspect the exact diff (`git diff`) and read surrounding context in every modified file to catch sibling bugs.
2. Query `repo_graph_importers` / `repo_map` to identify all callers, dependents, and tests in the blast radius.
3. Check for silent fallbacks, fabricated passes, uninitialized variables, missing edge-case guards (empty/null/error), and cp1252-unsafe characters.
4. Run `python .agents/scripts/preflight_lint.py` and the affected `pytest` targets; never approve without observed exit code 0.
