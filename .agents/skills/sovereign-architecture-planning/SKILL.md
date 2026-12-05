---
name: sovereign-architecture-planning
description: Pre-implementation architecture planning with RepoMap context, formal boundary contracts, and phased verification.
---

# Sovereign Architecture Planning

## Workflow
1. Generate a compressed `repo_map` for the goal to identify existing modules and avoid duplicating built capabilities.
2. Define explicit inputs, failure modes (empty, null, offline, timeout), and verification invariants before writing code.
3. Break changes into small, independently testable phases ordered by dependency risk.
4. Verify each phase with real subprocess or unit checks before moving to the next.
