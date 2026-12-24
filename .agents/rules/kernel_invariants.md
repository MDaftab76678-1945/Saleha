---
trigger: model_decision
description: Closed-loop verification rules when modifying the autonomous kernel.
---

# Kernel Change Rules

- Run blast-radius inspection and real sandbox/test verification before committing kernel mutations.
- Abort and revert only the loop's own scratch changes on verification failure; never revert unrelated user edits.
- Record real execution outcomes (never fabricated status) in logs/audit output.
