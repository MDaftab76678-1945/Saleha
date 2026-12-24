# Saleha v3.0 — Secure Runtime Foundation

**Status:** Engineering specification / implementation plan  
**Baseline:** `main` at the repository revision reviewed on 2026-12-25  
**Scope:** Python execution policy and harness, AIEP API, Rust harness, runtime persistence, independent verification, CI  
**Non-goal:** This document does not claim that the controls below are implemented or that Saleha is security-certified.

## 1. Executive decision

Prioritize execution containment, identity and authorization, durable runtime state, and independent verification before increasing autonomous privileges or adding more agents.

The core invariant is:

> An agent may propose an operation, but only a trusted policy and execution broker may authorize and execute it. Failure to establish the required isolation or identity must fail closed.

Do not merge a security change solely because a new configuration flag or module exists. Require regression tests and observable evidence.

## 2. Findings from the source review

| Priority | Area | Observed behavior | Required outcome |
|---|---|---|---|
| P0 | Python execution policy | `auto` selects host subprocess; `docker` can degrade to subprocess | Untrusted execution must never fall back to host execution |
| P0 | Approval gate | Default approval mode is `off` | Unattended operation must use explicit deny-by-default policy |
| P0 | AIEP HTTP API | Control-plane routes have no visible authentication middleware; `authorized_by` is request data | Authenticated principal and resource-scoped authorization |
| P0 | Rust harness | `ExecuteTest` starts host child processes; docs explicitly say it is not an OS sandbox | Route execution through a separate isolation boundary |
| P1 | Runtime state | Tasks, agents, leases and cancellation tokens live in process memory | Durable state and restart reconciliation |
| P1 | Artifact storage | Runtime artifact directory is a temporary directory | Durable content-addressed artifact store |
| P1 | Verifier | Declared commands execute directly; required checks are not universally mandatory | Isolated verifier with task-specific acceptance profiles |
| P1 | CI | Prior Python test collection failed due to missing dependency imports | Clean-install collection and full matrix must pass |

These findings describe inspected code paths, not every execution path in the repository. Before implementation, trace every Python and Rust entry point that can execute generated code.

## 3. Target architecture

```text
CLI / REST / Desktop
        |
        v
Identity Provider ---- Authentication Context
        |                         |
        +----------> Policy Engine <---- Capability Grants
                           |
                           v
                    AOR / AIEP Runtime
                     |           |
                     v           v
               Durable State   Event Ledger
                     |
                     v
               Capability Broker
                     |
                     v
            Isolated Execution Service
             |         |          |
             v         v          v
          Workspace  Network   Resource Limits
             |
             v
       Content-addressed Artifact Store
             |
             v
      Independent Verification Service
             |
             v
       Acceptance Policy / Completion
```

Agents never receive unrestricted host authority. All process execution, filesystem access, network access, and artifact publication must pass through a broker with task-scoped policy.

## 4. Remediation specifications

### 4.1 Execution policy — P0

**Current source:** `saleha/core/sandbox/execution_policy.py`

Required behavior:

- Unset or invalid sandbox configuration must fail closed for untrusted tasks.
- `auto`, `docker`, and `require-docker` must not silently resolve to host subprocess when Docker is unavailable.
- Host subprocess execution must require an explicit trusted-local policy, not a fallback.
- The caller must know the effective backend before execution begins.
- A failed image preflight, daemon probe, or container launch must return a typed execution error; it must not retry on the host.
- Strict execution must use a task-scoped workspace mount rather than mounting an arbitrary project parent directory read-write.
- Add non-root execution, read-only root filesystem, dropped Linux capabilities, no-new-privileges, PID/CPU/memory limits, bounded output, and process-tree cleanup.
- Document that Docker is a containment layer, not a complete hostile-code security boundary. Offer a VM/microVM backend for stronger isolation.

Compatibility rule: explicit trusted-local mode may remain available for developer workflows, but it must be clearly named and unavailable to untrusted autonomous tasks unless an administrator grants it.

### 4.2 Approval and capability policy — P0

**Current source:** `saleha/core/harness/approval_gate.py`

Required behavior:

- Unattended production mode defaults to deny unless an explicit policy grants the operation.
- Replace broad string matching with typed actions and resources.
- Grants are scoped by principal, task, resource, operation, expiry, and optional use count.
- Approval binds to a canonical operation payload (including command, arguments, working directory, and relevant environment).
- A changed payload requires a new authorization decision.
- Revocation takes effect for already-created contexts; stale grants cannot continue to authorize work.
- Audit records contain the authenticated principal, policy version, decision, scope, reason, and correlation ID.
- Agents cannot approve their own privileged operations or broaden their own grants.

### 4.3 AIEP control-plane authentication — P0

**Current source:** `aiep/services/aiep-server/src/lib.rs`, `src/main.rs`

Required behavior:

- Authenticate all non-health routes.
- Derive principal identity from a verified credential, never from a client-provided `authorized_by` field.
- Enforce resource-level authorization on every task, agent, lease, and audit endpoint.
- Refuse non-loopback binding unless authentication and TLS/reverse-proxy requirements are satisfied.
- Add request body limits, rate limits, structured security logs, and safe error responses.
- Make state-changing requests idempotent where practical and protect sensitive operations against replay.
- Add negative tests for cross-tenant and cross-task access.

### 4.4 Rust harness and process isolation — P0

**Current source:** `aiep/crates/aiep-harness/src/lib.rs`

The in-process workspace and path validator are useful controls, but they are not an OS process sandbox.

Required behavior:

- Replace direct `ExecuteTest` process spawning with an execution-service request.
- Use a dedicated workspace with explicit read/write mounts.
- Pass an allowlisted environment; do not inherit the full host environment.
- Restrict network by default and grant egress only through explicit policy.
- Enforce CPU, memory, PID, disk, wall-time, and output quotas outside the child process.
- Kill the complete process tree on timeout, cancellation, or budget exhaustion.
- Test symlink traversal and mount escape attempts in addition to `..` traversal.

### 4.5 Durable task state and recovery — P1

**Current source:** `aiep/crates/aiep-runtime/src/lib.rs`

Required behavior:

- Introduce a durable state repository for tasks, attempts, agents, leases, and cancellation/recovery state.
- Persist state transitions and their corresponding events transactionally (or use an outbox/inbox protocol with idempotent consumers).
- Store artifacts by content hash in durable storage; do not rely on a `TempDir` for retained outputs.
- Persist lease owner, expiry, fencing token, and attempt identity.
- On startup, reconcile expired leases and interrupted attempts before scheduling new work.
- Use idempotency keys for external side effects and record uncertain outcomes for reconciliation.
- Define retention, backup, restore, and schema migration policies.

PostgreSQL event history alone is not sufficient unless task state and artifact bytes are also recoverable.

### 4.6 Independent verification — P1

**Current source:** `aiep/crates/aiep-verifier/src/lib.rs`

Required behavior:

- Run verification commands through the isolated execution service, not direct host process spawning.
- Define mandatory verification profiles by artifact type.
- Production completion requires declared acceptance criteria and the checks mandated by that profile.
- The producer agent cannot change verifier policy, expected outcomes, or trust roots.
- Bind reports to artifact digest, verifier version, policy version, environment identity, command set, and evidence.
- Distinguish `passed`, `failed`, and `incomplete/not-run`; missing checks must never be interpreted as success.
- Preserve the existing limitation that a passing report is evidence for declared checks, not a universal proof of correctness.

## 5. Proposed module boundaries

These are proposed boundaries; do not create empty crates just to match the names.

| Module | Responsibility |
|---|---|
| `aiep-identity` | Verified principal and authentication context |
| `aiep-policy` | RBAC, capability grants, policy evaluation and revocation |
| `aiep-execution` | Isolated execution broker and backend contract |
| `aiep-state` | Durable task, attempt, agent and lease state |
| `aiep-artifacts` | Content-addressed artifact storage and retention |
| `aiep-recovery` | Startup reconciliation and retry semantics |
| `aiep-verifier` | Independent verification profiles and evidence |
| `saleha-bridge` | Versioned Python/Rust contract and lifecycle mapping |

## 6. API contract sketches

These are conceptual contracts. Final Rust/Python types should follow the existing workspace conventions.

### Execution request

```json
{
  "task_id": "uuid",
  "attempt_id": "uuid",
  "principal_id": "verified-principal",
  "workspace_id": "uuid",
  "argv": ["python", "-m", "pytest", "-q"],
  "working_directory": "/workspace",
  "environment": {"CI": "1"},
  "network_policy": "disabled",
  "resource_limits": {
    "wall_time_ms": 120000,
    "memory_mb": 1024,
    "cpu_cores": 1,
    "pids": 64,
    "output_bytes": 1048576
  },
  "idempotency_key": "uuid"
}
```

The principal field above is an authenticated context supplied by the trusted runtime, not a value accepted as proof from an agent payload.

### Execution result

```json
{
  "execution_id": "uuid",
  "status": "succeeded",
  "exit_code": 0,
  "stdout_artifact": "sha256:...",
  "stderr_artifact": "sha256:...",
  "resource_usage": {
    "elapsed_ms": 4210,
    "peak_memory_mb": 218
  },
  "isolation_profile": "container-restricted-v1"
}
```

### Authorization decision

```json
{
  "decision_id": "uuid",
  "principal_id": "verified-principal",
  "task_id": "uuid",
  "action": "execution.start",
  "resource": "workspace:uuid",
  "decision": "allow",
  "policy_version": "sha256:...",
  "expires_at": "RFC3339 timestamp",
  "payload_digest": "sha256:..."
}
```

## 7. Acceptance tests

| ID | Scenario | Required result |
|---|---|---|
| SEC-01 | Docker unavailable in strict/auto mode | Refuse execution; never invoke host Python |
| SEC-02 | Container launch fails after preflight | Refuse execution; no host fallback |
| SEC-03 | Untrusted task reads an undeclared host path | Denied |
| SEC-04 | Symlink escapes workspace | Denied |
| SEC-05 | Task attempts network access without grant | Denied |
| SEC-06 | Task exceeds CPU/memory/PID/time/output budget | Process tree stopped and result marked limited/failed |
| AUTH-01 | Unauthenticated execution request | HTTP 401 |
| AUTH-02 | Authenticated principal lacks task permission | HTTP 403 |
| AUTH-03 | Request forges `authorized_by` | Authenticated identity remains authoritative |
| AUTH-04 | Principal accesses another task's resource | Denied |
| AUTH-05 | Approval payload changes after authorization | New approval required |
| STATE-01 | Server restarts during task execution | Attempt safely recovered or marked interrupted |
| STATE-02 | Artifact retrieved after restart | Bytes and digest match |
| STATE-03 | Two workers acquire same lease concurrently | Exactly one valid fencing token |
| STATE-04 | Duplicate idempotency key | No duplicate irreversible side effect |
| VER-01 | Required verification checks absent | Result is incomplete, not accepted |
| VER-02 | Verifier command attempts host access | Confined to verifier sandbox |
| VER-03 | Artifact digest mismatch | Verification fails |
| VER-04 | Required acceptance criterion fails | Task cannot transition to completed |
| REC-01 | Worker crashes with active lease | Lease expires and reconciliation runs |
| REC-02 | Event is delivered twice | Consumer remains idempotent |

### Property invariants

1. No task executes without a valid authorization decision.
2. Permission narrowing is monotonic; an agent cannot expand its grant.
3. Revoked grants cannot authorize subsequent operations.
4. No untrusted execution path falls back to the host.
5. A task cannot complete without the required successful verification profile.
6. A lease has at most one valid owner, enforced with fencing.
7. Artifact identity is bound to content digest.
8. A failed or interrupted operation never silently becomes successful.
9. Recovery does not blindly repeat an uncertain non-idempotent side effect.

## 8. CI and release gates

- Python: clean install from declared extras, import/collection check, full supported-version matrix.
- Rust: formatting, Clippy with warnings denied, workspace tests.
- Integration: Python-to-Rust bridge, authenticated API, capability checks, execution broker.
- Security: dependency audit, secret scanning, SAST, container configuration checks.
- Recovery: restart tests with durable database and artifact store.
- Release: reproducible package build, SBOM, pinned dependencies and migration checks.

Fix missing test dependencies at the manifest/lockfile level. Do not hide collection failures with skips or broad import guards.

## 9. Delivery sequence

1. **Inventory:** enumerate every process-spawn, shell, browser, filesystem, and network entry point; map callers and trust levels.
2. **Execution containment:** implement fail-closed policy and one broker used by Python, Rust harness, and verifier.
3. **Identity and authorization:** authenticated AIEP control plane and scoped capability grants.
4. **Durability:** task-state repository, durable artifacts, leases and recovery.
5. **Verification:** mandatory profiles, isolated commands and immutable evidence.
6. **CI and adversarial tests:** prove the above controls and prevent regression.
7. **Only then:** expand autonomous engineering and controlled recursive improvement.

## 10. Definition of done

Saleha v3.0 Secure Runtime Foundation is not complete until:

- all P0 acceptance tests pass;
- all untrusted process execution paths use the isolated broker;
- API identity and authorization tests pass;
- task state and artifacts survive restart;
- verification profiles reject incomplete evidence;
- CI is green from a clean environment;
- a threat-model review confirms that documented residual risks are explicit.

No claim of production-grade security should be made before these conditions are demonstrated.


## 11. Implementation progress (2026-12-25)

The coordinated implementation branch now includes an initial security baseline:

- Python sandbox defaults to strict Docker-required behavior; invalid/unset values fail closed, and the command builder refuses when no isolated backend is available.
- Docker command construction uses a read-only script bind mount, non-root UID, read-only root filesystem, dropped capabilities, no network, and resource limits.
- Approval defaults to `dangerous`; invalid modes no longer silently disable approval.
- AIEP control-plane routes require a bearer token (health remains public), derive the authorization actor from the authenticated context, and cap request bodies.
- The AIEP server binary requires PostgreSQL, a persistent artifact directory, a strong token, and an explicit TLS-termination assertion for non-loopback binds.
- Rust harness process execution and verifier-supplied host commands are disabled by default until an isolated execution broker exists. Explicit trusted-local environment overrides remain unsafe and are documented as development-only.
- Runtime artifact bytes can be stored under `AIEP_ARTIFACT_DIR`; temporary storage remains available for tests and local library use.

**Not complete:** durable task/agent/lease state, transactional event/state persistence, restart recovery, lease fencing, per-user RBAC and token lifecycle, a shared isolated execution broker, resource/output quotas enforced outside the child process, and the complete adversarial acceptance suite. The implementation must not be described as production-ready until these are delivered and CI passes.
