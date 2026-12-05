---
name: sovereign-release-verification
description: Final pre-commit and pre-release verification gate enforcing clean diffs, preflight lint, and full test passes.
---

# Sovereign Release Verification

## Workflow
1. Inspect `git status` and `git diff` to verify only intended files were modified and no scratch artifacts remain.
2. Run `PYTHONIOENCODING=utf-8 python .agents/scripts/preflight_lint.py` and confirm 0 errors across all changed files and docs.
3. Run the relevant `pytest` suites (and `npx turbo run typecheck` when TypeScript files changed) after the final edit.
4. Stage exact file paths only (`git add <paths>`) and never bypass hooks or claim unverified pass counts.
