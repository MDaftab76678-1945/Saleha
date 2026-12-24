---
trigger: model_decision
description: Stop retry loops when repeated identical edits or errors occur.
---

# Loop Stability

- Stop repeating the same call or edit when the same error appears twice in a row.
- Pivot strategy: inspect the failing traceback, narrow the target function, or decompose the change instead of re-prompting identically.
- Cap tight micro-repair loops before escalating or stopping with the real failure trace.
