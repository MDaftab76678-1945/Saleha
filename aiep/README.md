# AIEP Native Workspace (Rust, v0.1)

Local-first Rust implementation of the AIEP task execution core: explicit task
state machine, capability-constrained scheduling, isolated harness operations,
append-only evidence/event/audit ledgers, independent verification, reproducible
baseline-vs-candidate experiments, and an HTTP API.

This workspace is standalone and does not replace the Python AIEP modules in
`saleha/core/aiep/`. Nothing here reports a task as completed without an
independent verification report.

## Crates

| Crate | Responsibility |
| --- | --- |
| `aiep-core` | Shared IDs, errors, task/budget/artifact types, hashing |
| `aiep-protocol` | Versioned system events and legal task state transitions |
| `aiep-genome` | Versioned capability definitions, JSON Schema subset, immutable release rules |
| `aiep-ledger` | In-memory and PostgreSQL ledgers for events, evidence, outbox, audit, artifacts |
| `aiep-harness` | Permission scopes, budget tracking, isolated workspaces, operation execution |
| `aiep-verifier` | Independent verification checks (artifact integrity, schema, commands, security policy, reproducibility) |
| `aiep-experiment` | Reproducible baseline-vs-candidate experiment runs with acceptance criteria |
| `aiep-runtime` | Task and agent lifecycle, scoring scheduler, leases, cancellation, suspension, verification gate |
| `aiep-server` | Axum HTTP API over `Runtime` and server binary |

## Lifecycle guarantees

- Task states: `Created`, `Formalized`, `Planned`, `Authorized`, `Scheduled`,
  `Running`, `Verifying`, `Completed`, `RevisionRequired`, `Failed`,
  `RetryPending`, `Suspended`, `Cancelled`. Only transitions allowed by
  `aiep-protocol` are accepted.
- An agent remains `Busy` through `Verifying` and is released only by
  `apply_verification` (both pass and revision outcomes), cancellation, failure,
  suspension, or lease expiry.
- Execution persists artifact bytes after checking the declared SHA-256 hash,
  never writing unverified artifact claims as verified evidence.
- Leases bound execution ownership; expiry releases the agent and either fails a
  running task or makes a queued scheduled task eligible again.
- Suspension interrupts in-flight agent execution through its cancellation
  token, marks the active attempt `Suspended`, releases the lease and agent, and
  resumes as a fresh attempt.
- The verifier records its limitations in every report. A passing report is
  evidence about the executed checks, not a universal correctness proof.

## Commands

Run from `aiep/` with the Windows MSVC toolchain available:

```powershell
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
cargo build --workspace
```

The PostgreSQL ledger test is ignored by default. To run it, set
`AIEP_TEST_DATABASE_URL` to a disposable PostgreSQL database; the test applies
`migrations/0001_init.sql` and checks append-only enforcement.

Python-side inspection and test invocation use `AIEPNativeWorkspaceBridge` in
`saleha/core/aiep/rust_runtime_bridge.py` (or `saleha rsi rust-check --json`);
the bridge runs `cargo test --workspace` only when a Rust linker is present.

## HTTP server

```powershell
$env:AIEP_BIND = "127.0.0.1:8787"
cargo run -p aiep-server
```

The server requires `AIEP_API_TOKEN`, `AIEP_DATABASE_URL`, and `AIEP_ARTIFACT_DIR` in normal mode. It refuses to start without persistent PostgreSQL and artifact storage. For local tests only, set `AIEP_DEV_EPHEMERAL=1` to use an in-memory ledger and a temporary artifact directory; this mode is not for production.

All routes except `/health` require `Authorization: Bearer $AIEP_API_TOKEN`. The server derives the audit actor from the authenticated token; clients cannot select `authorized_by`. Request bodies are capped at 1 MiB. A non-loopback bind additionally requires a token of at least 48 characters and `AIEP_TLS_TERMINATED=1` (an operator assertion that a trusted reverse proxy terminates TLS).

Routes:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness |
| GET, POST | `/tasks` | List tasks, create task |
| GET | `/tasks/:id` | Fetch task record |
| POST | `/tasks/:id/formalize` | Formalize task |
| POST | `/tasks/:id/plan` | Plan task |
| POST | `/tasks/:id/authorize` | Authorize task; actor comes from authenticated token |
| POST | `/tasks/:id/schedule` | Schedule this task if eligible |
| POST | `/tasks/:id/execute` | Execute a scheduled task |
| POST | `/tasks/:id/verify` | Run independent verification and apply the gate |
| POST | `/tasks/:id/cancel` | Cancel task |
| POST | `/tasks/:id/suspend` | Suspend task with `reason` |
| POST | `/tasks/:id/resume` | Resume a suspended task |
| POST | `/tasks/:id/retry` | Move a failed task to retry-pending |
| GET | `/tasks/:id/events` | Task event stream |
| POST | `/schedule/next` | Schedule the highest-scoring eligible task |
| GET, POST | `/agents` | List agents, register built-in workspace agent |
| GET | `/agents/:id` | Agent info and state |
| POST | `/agents/:id/health` | Health check |
| POST | `/agents/:id/shutdown` | Shut down agent |
| GET | `/leases` | Lease history |
| POST | `/leases/expire` | Expire due leases |
| GET | `/audit` | Audit records |

Errors use `{"error": {"code": "...", "message": "..."}}` with HTTP status
mapped from the runtime error class.
