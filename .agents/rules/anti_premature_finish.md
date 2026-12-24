---
trigger: always_on
description: Require at least one real tool action and exit-0 verification before finishing.
---

# Anti-Premature Finish

- Never finish at step 0 without running at least one real inspection or execution tool.
- Never claim a fix works without running the relevant compile/lint/test command and observing exit code `0`.
- Before finishing, confirm no unrelated files were modified and existing adjacent tests still pass.
