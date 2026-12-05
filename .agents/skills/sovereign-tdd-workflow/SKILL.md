---
name: sovereign-tdd-workflow
description: Strict Red-Green-Verify test-driven workflow backed by physical pytest execution and mutation checks.
---

# Sovereign TDD Workflow

## Workflow
1. Write a focused test in `saleha/tests/` that asserts real behavioral invariants (not hardcoded stub outputs).
2. Run `pytest` on the new test and verify it FAILS (exit code != 0) for the expected reason before editing production code.
3. Implement the minimal, clean fix without duplicating logic or suppressing errors.
4. Re-run `pytest` and `python .agents/scripts/preflight_lint.py` after the final edit and confirm exit code 0.
