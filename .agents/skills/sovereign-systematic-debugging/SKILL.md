---
name: sovereign-systematic-debugging
description: Root-cause debugging using reproducible failing commands, RepoGraph dependency tracing, and sibling-bug sweeps.
---

# Sovereign Systematic Debugging

## Workflow
1. Reproduce the failure with the exact command and record the real stderr, traceback, and exit code.
2. Trace the failing symbol's callers and dependencies using `repo_graph_importers` and targeted `rg` searches.
3. Isolate where bad state is born rather than masking the symptom with `try/except` or default fallbacks.
4. Fix the root cause and any sibling occurrences in the same file, then re-run the failing probe and adjacent tests.
