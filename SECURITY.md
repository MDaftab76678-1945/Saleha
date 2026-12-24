# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 2.6.x   | :white_check_mark: |
| 2.5.x   | :white_check_mark: |
| 2.0.x   | :white_check_mark: |
| < 2.0   | :x:                |

## Reporting a Vulnerability

We take the security of Saleha AI extremely seriously. If you discover a vulnerability or security issue:

1. **Do not disclose publicly** in GitHub issues.
2. Email the maintainer directly at `alamaftab76678@gmail.com` with detailed steps to reproduce.
3. Include code snippets, proof-of-concept, and your environment setup.
4. We will respond within 48 hours and work with you to release a patch.

## Built-in security tooling

Saleha includes a few security-relevant modules, described plainly (see ARCHITECTURE.md for details):

- **Rule-based code audit** (`saleha constitutional-check <path>`, `saleha/core/security/constitutional_guard.py`): static checks against a fixed set of rules (e.g. flags obviously destructive or exfiltration-shaped patterns). It is a heuristic linter, not a runtime sandbox enforcement mechanism.
- **Static security scanner** (`saleha sast <path>`, `saleha/core/verification/security_scanner.py`): AST-level checks for common Python issues (`shell=True`, bare `except`, hardcoded secrets, string-built SQL), with limited Verilog/SystemVerilog pattern checks.
- **Bounded code execution** (`saleha sandbox <file>`, `saleha/core/harness/sandbox_runner.py` / `saleha/core/sandbox/hardened_sandbox.py` / `docker_sandbox.py`): runs generated or untrusted code in a timeout- and memory-bounded local subprocess (Windows Job Objects / POSIX rlimits, sanitized environment) or a Docker container when one is available/requested. Untrusted execution defaults to Docker-required and fails closed if Docker is unavailable. Only explicit `SALEHA_SANDBOX=local` permits host subprocess execution for trusted development code. Docker is a containment layer, not a complete hostile-code boundary.
- **Execution audit log** (`saleha audit`, `saleha/core/telemetry/audit_log.py`): appends JSONL records of permitted/blocked code-execution attempts. It is append-only with one rotated backup, not a hash chain.
- **In-memory Merkle ledger** (`saleha merkle-audit`, `saleha/core/security/merkle_provenance.py`): verifies SHA-256 Merkle provenance leaves recorded during swarm stages in the current process. It is an in-memory singleton, not persisted, and is not the on-disk audit log.

None of the above is a substitute for an independent security review of your own deployment.
