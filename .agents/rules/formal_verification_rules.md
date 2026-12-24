---
trigger: always_on
description: Lean non-fabrication, platform sandbox, and verification rules.
---

# Verification & Sandbox Rules

- **No fabricated passes:** Never report `PASSED` or `success=True` without a real subprocess exit code `0`. Report real stderr/tracebacks on failure.
- **No fake tests:** Assertions must fail on deliberately broken code (no stub constants).
- **Platform-accurate sandboxing:**
  - **Windows:** `saleha/core/sandbox/windows_job_sandbox.py` (or `saleha/core/sandbox/command_runner.py` for workspace-confined shell commands).
  - **POSIX (Linux/macOS):** `saleha/sandbox/sandbox_jail.py` enforces resource ceilings only (no filesystem/network isolation); screen code first with `ast_security_verifier`.
- **SMT verification:** Use `saleha/core/verification/formal_smt_verifier.py` (Z3) where formal bounds matter; treat counterexamples as regression tests.
