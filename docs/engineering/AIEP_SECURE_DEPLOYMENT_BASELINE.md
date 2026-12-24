# AIEP Secure Deployment Baseline

This document describes the security gates currently introduced by the Saleha v3 foundation work. It is not a claim that AIEP is fully production-secure.

## Required server configuration

The AIEP server binary now refuses to start unless all of the following are configured:

- `AIEP_API_TOKEN`: a bearer token with at least 32 non-whitespace characters. Use a randomly generated secret, not a human password.
- `AIEP_DATABASE_URL`: PostgreSQL connection URL. The in-memory ledger is no longer accepted by the server binary.
- `AIEP_ARTIFACT_DIR`: persistent directory for artifact bytes. Ensure it is writable only by the AIEP service account and is backed up.
- Development-only exception: `AIEP_DEV_EPHEMERAL=1` uses an in-memory ledger and temporary artifact directory. It still requires an API token and must never be used for production or durable workloads.
- `AIEP_BIND`: defaults to `127.0.0.1:8787`. A non-loopback bind requires a token of at least 48 characters and `AIEP_TLS_TERMINATED=1`, which is an operator assertion that TLS is terminated by a trusted reverse proxy.

The Python native-runtime bridge launches the server with a fresh random token and `AIEP_DEV_EPHEMERAL=1` for local integration tests. External server connections require the caller to provide `AIEP_API_TOKEN`.

All routes except `/health` require `Authorization: Bearer <AIEP_API_TOKEN>`. The server applies a 1 MiB request-body limit. The authenticated principal is currently the single shared identity `aiep-api-token`; the request body cannot choose `authorized_by`.

## Python execution policy

- Unset, invalid, `auto`, `docker`, and `require-docker` modes require Docker.
- If Docker is unavailable, command construction refuses execution. It never returns a host subprocess command as a fallback.
- Only explicit `SALEHA_SANDBOX=local` selects host subprocess execution. Treat this as a trusted developer mode, not an untrusted-agent sandbox.
- The Docker command disables networking, uses a read-only root filesystem, a non-root UID, drops Linux capabilities, applies memory/CPU/PID limits, mounts only the selected script read-only, and provides disposable tmpfs scratch space.

Direct `SandboxRunner`, `UniversalSandbox`, `HardenedSandboxEngine`, and `PolyglotExecutor` host paths are also gated behind explicit trusted-local mode; Docker fallback to host or polyglot execution has been removed. Container network access remains disabled unless `SALEHA_ALLOW_SANDBOX_NETWORK=1` is explicitly set. This is a coarse operator switch, not yet a per-task capability broker.

## Approval policy

`SALEHA_APPROVAL` defaults to `dangerous`. Invalid values also resolve to `dangerous`. Dangerous actions require interactive confirmation; in a non-TTY environment they are denied. `SALEHA_APPROVAL=off` remains an explicit compatibility override and disables this gate. Do not set it in unattended or production deployments.

## Rust AIEP process execution

The current in-process harness is not an OS sandbox. `ExecuteTest` is denied unless `AIEP_ALLOW_TRUSTED_LOCAL_EXECUTION=1` is explicitly set. This opt-in still executes with host authority and is only for trusted development workloads. A permission grant alone does not enable it.

Verifier-supplied command checks are similarly disabled unless `AIEP_ALLOW_TRUSTED_LOCAL_VERIFIER=1` is set. Without an isolated verifier runner, these checks report as not executed/failing; they do not run on the server host by default.

## Important remaining gaps

The current work is a security baseline, not completion of the full v3 specification:

1. Task and lease snapshots are persisted atomically with lifecycle events in PostgreSQL and are restored on startup. Live agent registrations, worker processes, and cancellation tokens remain process-local and must be re-established after restart. The development-only in-memory ledger does not provide durable recovery.
2. Artifact bytes can now use `AIEP_ARTIFACT_DIR`; writes use a unique same-directory staging file, `fsync` the file before atomic rename, and `fsync` the containing directory on Unix. Artifact retention, garbage collection, backup verification, and multi-node consistency are not implemented.
3. API authentication is a single shared bearer token. Per-user identity, roles, task-level ownership, token rotation, revocation, rate limiting, and audit attribution to distinct principals remain to be implemented.
4. The Rust harness and verifier do not yet call a shared isolated execution broker. Their legacy host execution paths are disabled by default rather than falsely described as sandboxed.
5. Snapshot capture and event commits are serialized within one Runtime instance to prevent out-of-order snapshot overwrites. Execution completion/failure is fenced by the current lease ID and attempt ID, and delayed cancellation cleanup cannot clear a replacement attempt's lease. This is process-local fencing only: it does not make in-memory mutation + PostgreSQL commit atomic. The runtime now enters a process-wide fail-stop state after snapshot/event persistence or snapshot-encoding failure: subsequent mutations and fallible reads are rejected until restart/recovery reloads the last committed snapshot. This prevents continued operation on a known-divergent in-memory projection, but does not roll back the mutation that preceded the failed commit; the failed call may therefore have changed volatile memory until the process is restarted. Non-fallible list APIs still require a future API-contract change to report this state explicitly. Database-backed multi-instance lease fencing and distributed concurrency control remain open; operate the runtime as a single writer. Outbox delivery/inbox deduplication and artifact hash verification during recovery also need dedicated hardening.
6. A Docker container is a useful containment layer, not a complete boundary against hostile workloads. Stronger isolation (for example, a VM/microVM runner) and adversarial escape testing remain necessary.

Do not remove the trusted-local execution gates until the isolated broker and its security regression suite are implemented and independently reviewed.
