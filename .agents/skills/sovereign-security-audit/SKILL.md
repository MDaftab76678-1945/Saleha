---
name: sovereign-security-audit
description: Local-first security audit combining OpenShell ECC SAST rules, secret-exfiltration checks, and sandbox verification.
---

# Sovereign Security Audit

## Workflow
1. Audit target code with `openshell_sandbox` (`audit_only=True`) and `audit_ecc_compliance` for command injection, unsafe `eval`/`exec`, `shell=True`, and hardcoded secrets.
2. Verify `SALEHA_LOCAL_ONLY=1` compliance and ensure subprocess environments strip `KEY`, `TOKEN`, `SECRET`, and `PASSWORD` variables.
3. Check path-handling for traversal risks (`Path.resolve()`) and ensure untrusted inputs fail closed instead of silently succeeding.
4. Confirm fixes with negative security tests that prove blocked inputs actually fail.
