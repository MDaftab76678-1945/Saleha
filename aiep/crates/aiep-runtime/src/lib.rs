//! AOR minimal runtime for AIEP v0.1.
//!
//! Owns the task lifecycle, agent registry, scheduler, leases, cancellation and
//! the verification gate. Completion is impossible unless an independent
//! verification report passed for the produced artifact.

use aiep_core::{
    new_id, sha256_hex, utc_now, AgentId, AiepError, AiepResult, ArtifactId, ArtifactRef,
    AttemptId, Authorization, CapabilityId, EvidenceId, LeaseId, Metric, ResourceBudget, TaskId,
    TaskSpec, TaskStatus,
};
use aiep_experiment::AcceptanceCriterion;
use aiep_harness::{HarnessContext, HarnessCore, PermissionSet, Workspace};
use aiep_ledger::{AiepLedger, AuditRecord, EvidenceRecord, VerificationStatus};
use aiep_protocol::{event_type_for_transition, transition, EventType, SystemEvent};
use aiep_verifier::{IndependentVerifier, VerificationReport, VerificationSpec};
use async_trait::async_trait;
use chrono::{DateTime, Duration as ChronoDuration, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::HashMap;
#[cfg(unix)]
use std::fs::File;
use std::fs::OpenOptions;
use std::io::Write;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Duration;
use tempfile::TempDir;
use tokio::sync::{Mutex, RwLock};
use tokio_util::sync::CancellationToken;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct AgentDescriptor {
    pub id: AgentId,
    pub name: String,
    pub version: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub capabilities: Vec<CapabilityId>,
    pub resource_limits: ResourceBudget,
}

impl AgentDescriptor {
    pub fn new(
        name: impl Into<String>,
        version: impl Into<String>,
        resource_limits: ResourceBudget,
    ) -> Self {
        Self {
            id: new_id(),
            name: name.into(),
            version: version.into(),
            description: String::new(),
            capabilities: Vec::new(),
            resource_limits,
        }
    }

    pub fn with_capabilities(mut self, capabilities: Vec<CapabilityId>) -> Self {
        self.capabilities = capabilities;
        self
    }

    pub fn with_description(mut self, description: impl Into<String>) -> Self {
        self.description = description.into();
        self
    }

    pub fn validate(&self) -> AiepResult<()> {
        if self.name.trim().is_empty() {
            return Err(AiepError::Validation("agent name must not be empty".into()));
        }
        if self.version.trim().is_empty() {
            return Err(AiepError::Validation(
                "agent version must not be empty".into(),
            ));
        }
        self.resource_limits.validate()
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum AgentState {
    Registered,
    Ready,
    Busy,
    Unhealthy,
    Stopped,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct AgentHealth {
    pub healthy: bool,
    pub detail: String,
}

impl AgentHealth {
    pub fn healthy(detail: impl Into<String>) -> Self {
        Self {
            healthy: true,
            detail: detail.into(),
        }
    }

    pub fn unhealthy(detail: impl Into<String>) -> Self {
        Self {
            healthy: false,
            detail: detail.into(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct AgentInfo {
    pub descriptor: AgentDescriptor,
    pub state: AgentState,
    pub permissions: PermissionSet,
    pub health: Option<AgentHealth>,
}

#[derive(Clone)]
pub struct AgentContext {
    pub task_id: TaskId,
    pub agent_id: AgentId,
    pub correlation_id: Uuid,
    pub attempt_id: AttemptId,
    pub lease_id: LeaseId,
    pub task: TaskSpec,
    pub harness: Arc<HarnessCore>,
    pub harness_context: HarnessContext,
    pub workspace: Arc<Workspace>,
    pub cancellation: CancellationToken,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct AgentOutput {
    pub success: bool,
    #[serde(default)]
    pub artifacts: Vec<ArtifactRef>,
    #[serde(default)]
    pub metrics: Vec<Metric>,
    #[serde(default)]
    pub logs: Vec<String>,
    #[serde(default)]
    pub evidence: Vec<EvidenceRecord>,
    #[serde(default)]
    pub detail: Option<String>,
}

impl AgentOutput {
    pub fn success(artifacts: Vec<ArtifactRef>) -> Self {
        Self {
            success: true,
            artifacts,
            metrics: Vec::new(),
            logs: Vec::new(),
            evidence: Vec::new(),
            detail: None,
        }
    }
}

#[async_trait]
pub trait Agent: Send + Sync {
    fn descriptor(&self) -> AgentDescriptor;
    async fn initialize(&self) -> AiepResult<()>;
    async fn execute(&self, context: AgentContext) -> AiepResult<AgentOutput>;
    async fn health_check(&self) -> AiepResult<AgentHealth>;
    async fn shutdown(&self) -> AiepResult<()>;
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum AttemptStatus {
    Scheduled,
    Running,
    Verifying,
    Completed,
    RevisionRequired,
    Suspended,
    Failed,
    Cancelled,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TaskAttempt {
    pub id: AttemptId,
    pub task_id: TaskId,
    pub attempt_number: u32,
    pub agent_id: AgentId,
    pub status: AttemptStatus,
    pub lease_id: Option<LeaseId>,
    pub started_at: Option<DateTime<Utc>>,
    pub ended_at: Option<DateTime<Utc>>,
    pub error: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct VerificationSummary {
    pub report_id: Uuid,
    pub passed: bool,
    pub verifier_version: String,
    pub checks: usize,
    pub evidence: Vec<EvidenceId>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TaskRecord {
    pub spec: TaskSpec,
    pub status: TaskStatus,
    pub history: Vec<TaskStatus>,
    pub authorization: Option<Authorization>,
    pub assigned_agent: Option<AgentId>,
    pub active_lease: Option<LeaseId>,
    pub attempts: Vec<TaskAttempt>,
    pub output: Option<ArtifactRef>,
    pub metrics: Vec<Metric>,
    pub verification: Option<VerificationSummary>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
    pub last_error: Option<String>,
}

impl TaskRecord {
    fn new(spec: TaskSpec) -> Self {
        let now = utc_now();
        Self {
            spec,
            status: TaskStatus::Created,
            history: vec![TaskStatus::Created],
            authorization: None,
            assigned_agent: None,
            active_lease: None,
            attempts: Vec::new(),
            output: None,
            metrics: Vec::new(),
            verification: None,
            created_at: now,
            updated_at: now,
            last_error: None,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Lease {
    pub id: LeaseId,
    pub task_id: TaskId,
    pub agent_id: AgentId,
    pub issued_at: DateTime<Utc>,
    pub expires_at: DateTime<Utc>,
    pub released_at: Option<DateTime<Utc>>,
}

impl Lease {
    pub fn is_active(&self) -> bool {
        self.released_at.is_none()
    }

    pub fn is_expired(&self, now: DateTime<Utc>) -> bool {
        self.is_active() && self.expires_at <= now
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SchedulerWeights {
    pub priority: f64,
    pub aging: f64,
    pub capability: f64,
    pub resource: f64,
}

impl Default for SchedulerWeights {
    fn default() -> Self {
        Self {
            priority: 100.0,
            aging: 50.0,
            capability: 25.0,
            resource: 10.0,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SchedulerScore {
    pub score: f64,
    pub priority_component: f64,
    pub aging_component: f64,
    pub capability_component: f64,
    pub resource_component: f64,
    pub waited_seconds: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ScheduledTask {
    pub task_id: TaskId,
    pub agent_id: AgentId,
    pub lease_id: LeaseId,
    pub attempt_id: AttemptId,
    pub attempt_number: u32,
    pub score: SchedulerScore,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExecutionOutcome {
    pub task_id: TaskId,
    pub status: TaskStatus,
    pub artifact: Option<ArtifactRef>,
    pub artifacts: Vec<ArtifactRef>,
    pub metrics: Vec<Metric>,
    pub logs: Vec<String>,
    pub evidence_ids: Vec<EvidenceId>,
}

/// Pure scheduling score for one eligible task/agent pair.
///
/// Priority is normalized over 0..=255. Aging adds up to the full aging weight
/// after one hour of waiting. Capability and resource terms reward tighter fit
/// among pairs that already satisfy eligibility.
pub fn score_assignment(
    weights: &SchedulerWeights,
    task: &TaskSpec,
    agent: &AgentDescriptor,
    now: DateTime<Utc>,
    enqueued_at: DateTime<Utc>,
) -> SchedulerScore {
    let waited_seconds = (now - enqueued_at).num_milliseconds().max(0) as f64 / 1000.0;
    let age_fraction = (waited_seconds / 3600.0).clamp(0.0, 1.0);
    let priority_fraction = (task.priority as f64 / 255.0).clamp(0.0, 1.0);

    let capability_fraction = if task.required_capabilities.is_empty() {
        1.0
    } else {
        let matched = task
            .required_capabilities
            .iter()
            .filter(|capability| agent.capabilities.contains(capability))
            .count();
        matched as f64 / task.required_capabilities.len() as f64
    };

    let cost_fraction = if agent.resource_limits.max_cost_units > 0.0 {
        (task.resource_budget.max_cost_units / agent.resource_limits.max_cost_units).clamp(0.0, 1.0)
    } else {
        1.0
    };
    let token_fraction = if agent.resource_limits.max_tokens > 0 {
        (task.resource_budget.max_tokens as f64 / agent.resource_limits.max_tokens as f64)
            .clamp(0.0, 1.0)
    } else {
        1.0
    };
    let resource_fraction = 1.0 - ((cost_fraction + token_fraction) / 2.0);

    let priority_component = priority_fraction * weights.priority;
    let aging_component = age_fraction * weights.aging;
    let capability_component = capability_fraction * weights.capability;
    let resource_component = resource_fraction * weights.resource;
    let score = priority_component + aging_component + capability_component + resource_component;

    SchedulerScore {
        score,
        priority_component,
        aging_component,
        capability_component,
        resource_component,
        waited_seconds,
    }
}

fn metadata_merge(payload: Value, detail: Value) -> Value {
    let mut base = match payload {
        Value::Object(map) => map,
        _ => serde_json::Map::new(),
    };
    if let Value::Object(extra) = detail {
        for (key, value) in extra {
            base.insert(key, value);
        }
    }
    Value::Object(base)
}

struct RegisteredAgent {
    descriptor: AgentDescriptor,
    agent: Arc<dyn Agent>,
    permissions: PermissionSet,
    state: AgentState,
    health: Option<AgentHealth>,
}

struct RuntimeState {
    tasks: HashMap<TaskId, TaskRecord>,
    agents: HashMap<AgentId, RegisteredAgent>,
    leases: HashMap<LeaseId, Lease>,
    cancellations: HashMap<TaskId, CancellationToken>,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
struct RuntimeSnapshot {
    #[serde(default)]
    tasks: HashMap<TaskId, TaskRecord>,
    #[serde(default)]
    leases: HashMap<LeaseId, Lease>,
}

pub struct Runtime {
    ledger: Arc<dyn AiepLedger>,
    harness: Arc<HarnessCore>,
    verifier: Arc<IndependentVerifier>,
    artifact_dir: PathBuf,
    _artifact_tempdir: Option<TempDir>,
    weights: SchedulerWeights,
    lease_duration: ChronoDuration,
    // Serialize snapshot capture + durable event commit. Without this gate,
    // concurrent emitters can commit snapshots out of order and let an older
    // snapshot overwrite a newer durable runtime state.
    persistence_gate: Mutex<()>,
    // Once a durable commit fails after an in-memory mutation, stop accepting
    // further writes until restart/recovery reloads the committed snapshot.
    persistence_fault: AtomicBool,
    state: RwLock<RuntimeState>,
}

impl Runtime {
    pub fn new(
        ledger: Arc<dyn AiepLedger>,
        harness: Arc<HarnessCore>,
        verifier: Arc<IndependentVerifier>,
    ) -> AiepResult<Self> {
        let (artifact_dir, artifact_tempdir) = match std::env::var("AIEP_ARTIFACT_DIR") {
            Ok(path) if !path.trim().is_empty() => {
                let path = PathBuf::from(path);
                std::fs::create_dir_all(&path)?;
                (path, None)
            }
            _ => {
                let temp = tempfile::Builder::new()
                    .prefix("aiep-artifacts-")
                    .tempdir()?;
                (temp.path().to_path_buf(), Some(temp))
            }
        };
        Ok(Self {
            ledger,
            harness,
            verifier,
            artifact_dir,
            _artifact_tempdir: artifact_tempdir,
            weights: SchedulerWeights::default(),
            lease_duration: ChronoDuration::seconds(60),
            persistence_gate: Mutex::new(()),
            persistence_fault: AtomicBool::new(false),
            state: RwLock::new(RuntimeState {
                tasks: HashMap::new(),
                agents: HashMap::new(),
                leases: HashMap::new(),
                cancellations: HashMap::new(),
            }),
        })
    }

    /// Construct a runtime and restore its last transactionally persisted state.
    /// Any in-flight lease is fenced off and its task becomes retry-pending; a
    /// worker from the previous process is never silently treated as current.
    pub async fn new_recovered(
        ledger: Arc<dyn AiepLedger>,
        harness: Arc<HarnessCore>,
        verifier: Arc<IndependentVerifier>,
    ) -> AiepResult<Self> {
        let runtime = Self::new(ledger, harness, verifier)?;
        if let Some(snapshot) = runtime.ledger.load_runtime_snapshot().await? {
            let mut restored: RuntimeSnapshot = serde_json::from_value(snapshot)
                .map_err(|error| AiepError::Ledger(format!("invalid runtime snapshot: {error}")))?;
            let now = utc_now();

            let mut recovered_task_ids = Vec::new();
            for (task_id, task) in restored.tasks.iter_mut() {
                let has_in_flight_state = task.active_lease.is_some()
                    || matches!(
                        task.status,
                        aiep_core::TaskStatus::Scheduled
                            | aiep_core::TaskStatus::Running
                            | aiep_core::TaskStatus::Verifying
                    );
                if !has_in_flight_state {
                    continue;
                }
                recovered_task_ids.push(*task_id);

                let restart_reason = "worker lease invalidated during runtime restart; task requires a fresh scheduling attempt";
                task.active_lease = None;
                task.assigned_agent = None;

                if let Some(attempt) = task.attempts.last_mut() {
                    if matches!(
                        attempt.status,
                        AttemptStatus::Scheduled
                            | AttemptStatus::Running
                            | AttemptStatus::Verifying
                    ) {
                        attempt.status = AttemptStatus::Failed;
                        attempt.ended_at = Some(now);
                        attempt.lease_id = None;
                        attempt.error = Some(restart_reason.into());
                    }
                }

                if !task.status.is_terminal() {
                    task.status = aiep_core::TaskStatus::RetryPending;
                    if task.history.last() != Some(&aiep_core::TaskStatus::RetryPending) {
                        task.history.push(aiep_core::TaskStatus::RetryPending);
                    }
                }
                task.last_error = Some(restart_reason.into());
                task.updated_at = now;
            }

            restored.leases.clear();
            {
                let mut state = runtime.state.write().await;
                state.tasks = restored.tasks;
                state.leases.clear();
            }

            for task_id in recovered_task_ids {
                runtime
                    .emit(
                        EventType::TaskRetryPending,
                        task_id,
                        json!({"reason": "runtime_restart_recovery"}),
                        Vec::new(),
                    )
                    .await?;
            }

            let reconciled = {
                let state = runtime.state.read().await;
                serde_json::to_value(RuntimeSnapshot {
                    tasks: state.tasks.clone(),
                    leases: HashMap::new(),
                })
                .map_err(|error| {
                    AiepError::Ledger(format!("could not encode recovered runtime state: {error}"))
                })?
            };
            runtime.ledger.save_runtime_snapshot(&reconciled).await?;
        }
        Ok(runtime)
    }

    pub fn with_weights(mut self, weights: SchedulerWeights) -> Self {
        self.weights = weights;
        self
    }

    pub fn with_lease_duration(mut self, duration: ChronoDuration) -> Self {
        self.lease_duration = duration;
        self
    }

    pub fn ledger(&self) -> &Arc<dyn AiepLedger> {
        &self.ledger
    }

    pub fn harness(&self) -> &Arc<HarnessCore> {
        &self.harness
    }

    pub fn verifier(&self) -> &Arc<IndependentVerifier> {
        &self.verifier
    }

    fn artifact_path(&self, id: ArtifactId) -> PathBuf {
        self.artifact_dir.join(format!("{id}.bin"))
    }

    pub fn artifact_bytes(&self, id: ArtifactId) -> AiepResult<Vec<u8>> {
        let path = self.artifact_path(id);
        if !path.is_file() {
            return Err(AiepError::NotFound(format!(
                "artifact content for {id} is not stored"
            )));
        }
        std::fs::read(path).map_err(AiepError::from)
    }

    fn ensure_writable(&self) -> AiepResult<()> {
        if self.persistence_fault.load(Ordering::Acquire) {
            return Err(AiepError::Ledger(
                "runtime is fail-stopped after a persistence error; restart to recover durable state".into(),
            ));
        }
        Ok(())
    }

    /// Persist an event and snapshot while the caller already owns the
    /// persistence gate. Mutating callers must acquire that gate before
    /// changing RuntimeState, then keep it until this method returns.
    async fn emit_internal_guarded(
        &self,
        event_type: EventType,
        correlation_id: Uuid,
        payload: Value,
        evidence_refs: Vec<EvidenceId>,
        audit: Option<AuditRecord>,
    ) -> AiepResult<()> {
        self.ensure_writable()?;
        let event = SystemEvent::new(event_type, "aiep-runtime", correlation_id, payload)
            .with_evidence(evidence_refs);
        let snapshot = {
            let state = self.state.read().await;
            match serde_json::to_value(RuntimeSnapshot {
                tasks: state.tasks.clone(),
                leases: state.leases.clone(),
            }) {
                Ok(snapshot) => snapshot,
                Err(error) => {
                    self.persistence_fault.store(true, Ordering::Release);
                    return Err(AiepError::Ledger(format!("could not encode runtime snapshot: {error}")));
                }
            }
        };
        let persistence = match audit.as_ref() {
            Some(audit) => self
                .ledger
                .append_with_snapshot_and_audit(&event, &snapshot, audit)
                .await,
            None => self.ledger.append_with_snapshot(&event, &snapshot).await,
        };
        match persistence {
            Ok(()) => Ok(()),
            Err(error) => {
                self.persistence_fault.store(true, Ordering::Release);
                Err(error)
            }
        }
    }

    /// Atomically publish multiple lifecycle events with one final snapshot.
    /// The caller must already hold persistence_gate and must have applied all
    /// corresponding in-memory mutations before invoking this method.
    async fn emit_batch_with_snapshot_guarded(
        &self,
        emissions: Vec<(EventType, Uuid, Value)>,
    ) -> AiepResult<()> {
        self.ensure_writable()?;
        let events: Vec<SystemEvent> = emissions
            .into_iter()
            .map(|(event_type, correlation_id, payload)| {
                SystemEvent::new(event_type, "aiep-runtime", correlation_id, payload)
            })
            .collect();
        let snapshot = {
            let state = self.state.read().await;
            match serde_json::to_value(RuntimeSnapshot {
                tasks: state.tasks.clone(),
                leases: state.leases.clone(),
            }) {
                Ok(snapshot) => snapshot,
                Err(error) => {
                    self.persistence_fault.store(true, Ordering::Release);
                    return Err(AiepError::Ledger(format!(
                        "could not encode runtime snapshot: {error}"
                    )));
                }
            }
        };
        match self.ledger.append_batch_with_snapshot(&events, &snapshot).await {
            Ok(()) => Ok(()),
            Err(error) => {
                self.persistence_fault.store(true, Ordering::Release);
                Err(error)
            }
        }
    }

    // -----------------------------------------------------------------------
    // Task lifecycle
    // -----------------------------------------------------------------------

    pub async fn create_task(&self, spec: TaskSpec) -> AiepResult<TaskRecord> {
        // Serialize the mutation with its durable event + snapshot commit.
        let _persistence_guard = self.persistence_gate.lock().await;
        self.ensure_writable()?;
        spec.validate()?;
        let record = TaskRecord::new(spec);
        {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            if state.tasks.contains_key(&record.spec.id) {
                return Err(AiepError::Validation(format!(
                    "task {} already exists",
                    record.spec.id
                )));
            }
            state.tasks.insert(record.spec.id, record.clone());
        }
        let payload = json!({
            "task_id": record.spec.id,
            "title": record.spec.title,
            "objective": record.spec.objective,
            "priority": record.spec.priority,
            "resource_budget": record.spec.resource_budget,
            "dependencies": record.spec.dependencies,
            "required_capabilities": record.spec.required_capabilities,
        });
        self.emit_internal_guarded(
            EventType::TaskCreated,
            record.spec.id,
            payload,
            Vec::new(),
            None,
        )
        .await?;
        Ok(record)
    }

    async fn transition_task(
        &self,
        task_id: TaskId,
        to: TaskStatus,
        detail: Value,
    ) -> AiepResult<TaskRecord> {
        // The gate must precede the state write lock so another operation
        // cannot snapshot this transition before its event is committed.
        let _persistence_guard = self.persistence_gate.lock().await;
        let (record, from) = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let record = state
                .tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let from = record.status;
            let next = transition(from, to)?;
            record.status = next;
            if record.history.last() != Some(&next) {
                record.history.push(next);
            }
            record.updated_at = utc_now();
            (record.clone(), from)
        };
        let payload = metadata_merge(
            json!({
                "task_id": task_id,
                "from": from.as_str(),
                "to": to.as_str(),
            }),
            detail,
        );
        self.emit_internal_guarded(
            event_type_for_transition(to),
            task_id,
            payload,
            Vec::new(),
            None,
        )
        .await?;
        Ok(record)
    }

    pub async fn formalize(&self, task_id: TaskId) -> AiepResult<TaskRecord> {
        self.transition_task(task_id, TaskStatus::Formalized, json!({"formalized": true}))
            .await
    }

    pub async fn plan(&self, task_id: TaskId) -> AiepResult<TaskRecord> {
        self.transition_task(task_id, TaskStatus::Planned, json!({"planned": true}))
            .await
    }

    pub async fn authorize(
        &self,
        task_id: TaskId,
        authorization: Authorization,
    ) -> AiepResult<TaskRecord> {
        // Authorization state and its audit record are one serialized commit.
        let _persistence_guard = self.persistence_gate.lock().await;
        authorization.validate()?;
        let record = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let record = state
                .tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let prior = record.status;
            let next = transition(prior, TaskStatus::Authorized)?;
            record.status = next;
            record.history.push(next);
            record.authorization = Some(authorization.clone());
            record.updated_at = utc_now();
            record.clone()
        };
        let audit = AuditRecord::new(
            authorization.authorized_by.clone(),
            "task.authorize",
            format!("task:{task_id}"),
            json!({"reason": authorization.reason}),
        );
        self.emit_internal_guarded(
            EventType::TaskAuthorized,
            task_id,
            json!({
                "task_id": task_id,
                "from": TaskStatus::Planned.as_str(),
                "to": TaskStatus::Authorized.as_str(),
                "authorized_by": authorization.authorized_by,
                "reason": authorization.reason,
            }),
            Vec::new(),
            Some(audit),
        )
        .await?;
        Ok(record)
    }

    pub async fn request_retry(&self, task_id: TaskId) -> AiepResult<TaskRecord> {
        self.transition_task(task_id, TaskStatus::RetryPending, json!({}))
            .await
    }

    pub async fn suspend_task(&self, task_id: TaskId, reason: &str) -> AiepResult<TaskRecord> {
        let _persistence_guard = self.persistence_gate.lock().await;
        let (record, released_lease) = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let RuntimeState {
                tasks,
                agents,
                leases,
                cancellations,
            } = &mut *state;
            let record = tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let prior = record.status;
            let next = transition(prior, TaskStatus::Suspended)?;
            let now = utc_now();
            record.status = next;
            record.history.push(next);
            record.updated_at = now;
            record.last_error = Some(reason.to_string());
            if let Some(attempt) = record.attempts.last_mut() {
                if matches!(
                    attempt.status,
                    AttemptStatus::Scheduled | AttemptStatus::Running | AttemptStatus::Verifying
                ) {
                    attempt.status = AttemptStatus::Suspended;
                    attempt.ended_at = Some(now);
                }
            }
            if let Some(token) = cancellations.get(&task_id) {
                token.cancel();
            }
            let lease_id = record.active_lease.take();
            if let Some(lease_id) = lease_id {
                if let Some(lease) = leases.get_mut(&lease_id) {
                    lease.released_at = Some(now);
                }
            }
            let agent_id = record.assigned_agent;
            if let Some(agent_id) = agent_id {
                if let Some(agent) = agents.get_mut(&agent_id) {
                    if agent.state == AgentState::Busy {
                        agent.state = AgentState::Ready;
                    }
                }
            }
            (record.clone(), lease_id)
        };
        self.emit_internal_guarded(
            EventType::TaskSuspended,
            task_id,
            json!({
                "task_id": task_id,
                "reason": reason,
                "released_lease": released_lease,
            }),
            Vec::new(),
            None,
        )
        .await?;
        Ok(record)
    }

    pub async fn resume_task(&self, task_id: TaskId) -> AiepResult<TaskRecord> {
        let _persistence_guard = self.persistence_gate.lock().await;
        let record = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let record = state
                .tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let prior = record.status;
            let next = transition(prior, TaskStatus::Scheduled)?;
            record.status = next;
            record.history.push(next);
            record.assigned_agent = None;
            record.updated_at = utc_now();
            record.last_error = None;
            record.clone()
        };
        self.emit_internal_guarded(
            EventType::TaskScheduled,
            task_id,
            json!({
                "task_id": task_id,
                "requeued": true,
                "reason": "resumed",
            }),
            Vec::new(),
            None,
        )
        .await?;
        Ok(record)
    }

    pub async fn cancel_task(&self, task_id: TaskId) -> AiepResult<TaskRecord> {
        let _persistence_guard = self.persistence_gate.lock().await;
        let (record, released_lease) = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let RuntimeState {
                tasks,
                agents,
                leases,
                cancellations,
            } = &mut *state;
            let record = tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            if record.status.is_terminal() {
                return Err(AiepError::Validation(format!(
                    "task {task_id} is already terminal ({})",
                    record.status
                )));
            }
            let prior = record.status;
            let next = transition(prior, TaskStatus::Cancelled)?;
            record.status = next;
            record.history.push(next);
            record.updated_at = utc_now();
            if let Some(token) = cancellations.get(&task_id) {
                token.cancel();
            }
            let lease_id = record.active_lease.take();
            if let Some(lease_id) = lease_id {
                if let Some(lease) = leases.get_mut(&lease_id) {
                    lease.released_at = Some(utc_now());
                }
            }
            if let Some(attempt) = record.attempts.last_mut() {
                if matches!(
                    attempt.status,
                    AttemptStatus::Scheduled | AttemptStatus::Running
                ) {
                    attempt.status = AttemptStatus::Cancelled;
                    attempt.ended_at = Some(utc_now());
                    attempt.error = Some("cancelled".into());
                }
            }
            if let Some(agent_id) = record.assigned_agent {
                if let Some(agent) = agents.get_mut(&agent_id) {
                    if agent.state == AgentState::Busy {
                        agent.state = AgentState::Ready;
                    }
                }
            }
            (record.clone(), lease_id)
        };
        self.emit_internal_guarded(
            EventType::TaskCancelled,
            task_id,
            json!({
                "task_id": task_id,
                "from": record.history.iter().rev().nth(1).map(|status| status.as_str()),
                "to": TaskStatus::Cancelled.as_str(),
                "released_lease": released_lease,
            }),
            Vec::new(),
            None,
        )
        .await?;
        Ok(record)
    }

    pub async fn get_task(&self, task_id: TaskId) -> AiepResult<TaskRecord> {
        self.ensure_writable()?;
        let state = self.state.read().await;
        state
            .tasks
            .get(&task_id)
            .cloned()
            .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))
    }

    pub async fn list_tasks(&self) -> Vec<TaskRecord> {
        let state = self.state.read().await;
        let mut tasks: Vec<TaskRecord> = state.tasks.values().cloned().collect();
        tasks.sort_by(|left, right| {
            left.created_at
                .cmp(&right.created_at)
                .then_with(|| left.spec.id.cmp(&right.spec.id))
        });
        tasks
    }

    pub async fn task_events(&self, task_id: TaskId) -> AiepResult<Vec<SystemEvent>> {
        self.ensure_writable()?;
        self.ledger.list_by_correlation(task_id).await
    }

    // -----------------------------------------------------------------------
    // Agent lifecycle
    // -----------------------------------------------------------------------

    pub async fn register_agent(
        &self,
        descriptor: AgentDescriptor,
        agent: Arc<dyn Agent>,
        permissions: PermissionSet,
    ) -> AiepResult<AgentDescriptor> {
        let _persistence_guard = self.persistence_gate.lock().await;
        descriptor.validate()?;
        let own = agent.descriptor();
        if own.id != descriptor.id
            || own.name != descriptor.name
            || own.version != descriptor.version
        {
            return Err(AiepError::Validation(
                "registered descriptor does not match agent-reported identity".into(),
            ));
        }
        {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            if state.agents.contains_key(&descriptor.id) {
                return Err(AiepError::Validation(format!(
                    "agent {} is already registered",
                    descriptor.id
                )));
            }
            state.agents.insert(
                descriptor.id,
                RegisteredAgent {
                    descriptor: descriptor.clone(),
                    agent,
                    permissions: permissions.clone(),
                    state: AgentState::Registered,
                    health: None,
                },
            );
        }
        self.emit_internal_guarded(
            EventType::AgentRegistered,
            descriptor.id,
            json!({
                "agent_id": descriptor.id,
                "name": descriptor.name,
                "version": descriptor.version,
                "capabilities": descriptor.capabilities,
                "permissions": permissions.to_strings(),
            }),
            Vec::new(),
            None,
        )
        .await?;
        Ok(descriptor)
    }

    pub async fn initialize_agent(&self, agent_id: AgentId) -> AiepResult<AgentInfo> {
        let agent = {
            let state = self.state.read().await;
            state
                .agents
                .get(&agent_id)
                .ok_or_else(|| AiepError::NotFound(format!("agent {agent_id}")))?
                .agent
                .clone()
        };
        if let Err(error) = agent.initialize().await {
            let _persistence_guard = self.persistence_gate.lock().await;
            self.ensure_writable()?;
            let health = AgentHealth::unhealthy(error.to_string());
            {
                let mut state = self.state.write().await;
                if let Some(entry) = state.agents.get_mut(&agent_id) {
                    entry.state = AgentState::Unhealthy;
                    entry.health = Some(health.clone());
                }
            }
            self.emit_internal_guarded(
                EventType::AgentHealthChecked,
                agent_id,
                json!({"agent_id": agent_id, "healthy": false, "message": health.detail}),
                Vec::new(),
                None,
            )
            .await?;
            return Err(error);
        }
        let _persistence_guard = self.persistence_gate.lock().await;
        let info = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let entry = state
                .agents
                .get_mut(&agent_id)
                .ok_or_else(|| AiepError::NotFound(format!("agent {agent_id}")))?;
            entry.state = AgentState::Ready;
            entry.health = Some(AgentHealth::healthy("initialized"));
            AgentInfo {
                descriptor: entry.descriptor.clone(),
                state: entry.state,
                permissions: entry.permissions.clone(),
                health: entry.health.clone(),
            }
        };
        self.emit_internal_guarded(
            EventType::AgentInitialized,
            agent_id,
            json!({"agent_id": agent_id}),
            Vec::new(),
            None,
        )
        .await?;
        Ok(info)
    }

    pub async fn health_check_agent(&self, agent_id: AgentId) -> AiepResult<AgentHealth> {
        let agent = {
            let state = self.state.read().await;
            state
                .agents
                .get(&agent_id)
                .ok_or_else(|| AiepError::NotFound(format!("agent {agent_id}")))?
                .agent
                .clone()
        };
        let health = agent.health_check().await?;
        let _persistence_guard = self.persistence_gate.lock().await;
        self.ensure_writable()?;
        {
            let mut state = self.state.write().await;
            if let Some(entry) = state.agents.get_mut(&agent_id) {
                entry.health = Some(health.clone());
                if entry.state != AgentState::Busy && entry.state != AgentState::Stopped {
                    entry.state = if health.healthy {
                        AgentState::Ready
                    } else {
                        AgentState::Unhealthy
                    };
                }
            }
        }
        self.emit_internal_guarded(
            EventType::AgentHealthChecked,
            agent_id,
            json!({"agent_id": agent_id, "healthy": health.healthy, "message": health.detail.clone()}),
            Vec::new(),
            None,
        )
        .await?;
        Ok(health)
    }

    pub async fn shutdown_agent(&self, agent_id: AgentId) -> AiepResult<()> {
        let agent = {
            let state = self.state.read().await;
            state
                .agents
                .get(&agent_id)
                .ok_or_else(|| AiepError::NotFound(format!("agent {agent_id}")))?
                .agent
                .clone()
        };
        agent.shutdown().await?;
        let _persistence_guard = self.persistence_gate.lock().await;
        {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            if let Some(entry) = state.agents.get_mut(&agent_id) {
                entry.state = AgentState::Stopped;
            }
        }
        self.emit_internal_guarded(
            EventType::AgentStopped,
            agent_id,
            json!({"agent_id": agent_id, "reason": "shutdown"}),
            Vec::new(),
            None,
        )
        .await?;
        Ok(())
    }

    pub async fn get_agent(&self, agent_id: AgentId) -> AiepResult<AgentInfo> {
        self.ensure_writable()?;
        let state = self.state.read().await;
        let entry = state
            .agents
            .get(&agent_id)
            .ok_or_else(|| AiepError::NotFound(format!("agent {agent_id}")))?;
        Ok(AgentInfo {
            descriptor: entry.descriptor.clone(),
            state: entry.state,
            permissions: entry.permissions.clone(),
            health: entry.health.clone(),
        })
    }

    pub async fn list_agents(&self) -> Vec<AgentInfo> {
        let state = self.state.read().await;
        let mut agents: Vec<AgentInfo> = state
            .agents
            .values()
            .map(|entry| AgentInfo {
                descriptor: entry.descriptor.clone(),
                state: entry.state,
                permissions: entry.permissions.clone(),
                health: entry.health.clone(),
            })
            .collect();
        agents.sort_by(|left, right| {
            left.descriptor
                .name
                .cmp(&right.descriptor.name)
                .then_with(|| left.descriptor.id.cmp(&right.descriptor.id))
        });
        agents
    }

    // -----------------------------------------------------------------------
    // Scheduling
    // -----------------------------------------------------------------------

    fn eligible_agents_for_task(
        task: &TaskSpec,
        agents: &HashMap<AgentId, RegisteredAgent>,
    ) -> Vec<AgentId> {
        let mut eligible: Vec<AgentId> = agents
            .values()
            .filter(|agent| agent.state == AgentState::Ready)
            .filter(|agent| {
                task.required_capabilities
                    .iter()
                    .all(|capability| agent.descriptor.capabilities.contains(capability))
            })
            .filter(|agent| {
                task.resource_budget
                    .fits_within(&agent.descriptor.resource_limits)
            })
            .map(|agent| agent.descriptor.id)
            .collect();
        eligible.sort();
        eligible
    }

    fn dependencies_satisfied(spec: &TaskSpec, tasks: &HashMap<TaskId, TaskRecord>) -> bool {
        spec.dependencies.iter().all(|dependency| {
            tasks
                .get(dependency)
                .map(|record| record.status == TaskStatus::Completed)
                .unwrap_or(false)
        })
    }

    fn task_is_schedulable(record: &TaskRecord, now: DateTime<Utc>) -> bool {
        let base = match record.status {
            TaskStatus::Authorized | TaskStatus::RetryPending => true,
            TaskStatus::Scheduled => record.active_lease.is_none(),
            _ => false,
        };
        if !base {
            return false;
        }
        record
            .spec
            .deadline
            .map(|deadline| deadline > now)
            .unwrap_or(true)
    }

    pub async fn schedule_next(&self) -> AiepResult<Option<ScheduledTask>> {
        self.schedule_inner(None).await
    }

    /// Schedule one specific task if it is eligible right now.
    pub async fn schedule_task(&self, task_id: TaskId) -> AiepResult<Option<ScheduledTask>> {
        self.schedule_inner(Some(task_id)).await
    }

    async fn schedule_inner(&self, only_task: Option<TaskId>) -> AiepResult<Option<ScheduledTask>> {
        let _persistence_guard = self.persistence_gate.lock().await;
        let now = utc_now();
        self.ensure_writable()?;
            let mut state = self.state.write().await;
        if let Some(task_id) = only_task {
            if !state.tasks.contains_key(&task_id) {
                return Err(AiepError::NotFound(format!("task {task_id}")));
            }
        }
        let mut best: Option<(SchedulerScore, TaskId, AgentId)> = None;

        let task_ids: Vec<TaskId> = match only_task {
            Some(task_id) => vec![task_id],
            None => state.tasks.keys().copied().collect(),
        };
        for task_id in task_ids {
            let record = match state.tasks.get(&task_id) {
                Some(record) => record,
                None => continue,
            };
            if !Self::task_is_schedulable(record, now) {
                continue;
            }
            if !Self::dependencies_satisfied(&record.spec, &state.tasks) {
                continue;
            }
            let enqueued_at = record
                .attempts
                .last()
                .and_then(|attempt| attempt.ended_at)
                .unwrap_or(record.created_at);
            let candidates = Self::eligible_agents_for_task(&record.spec, &state.agents);
            for agent_id in candidates {
                let Some(agent) = state.agents.get(&agent_id) else {
                    continue;
                };
                let score = score_assignment(
                    &self.weights,
                    &record.spec,
                    &agent.descriptor,
                    now,
                    enqueued_at,
                );
                let replace = match &best {
                    None => true,
                    Some((best_score, best_task, best_agent)) => {
                        if score.score > best_score.score + 1e-12 {
                            true
                        } else if (score.score - best_score.score).abs() <= 1e-12 {
                            let record_created = state
                                .tasks
                                .get(&task_id)
                                .map(|item| item.created_at)
                                .unwrap_or(now);
                            let best_created = state
                                .tasks
                                .get(best_task)
                                .map(|item| item.created_at)
                                .unwrap_or(now);
                            record_created < best_created
                                || (record_created == best_created
                                    && (task_id < *best_task
                                        || (task_id == *best_task && agent_id < *best_agent)))
                        } else {
                            false
                        }
                    }
                };
                if replace {
                    best = Some((score, task_id, agent_id));
                }
            }
        }

        let Some((score, task_id, agent_id)) = best else {
            return Ok(None);
        };

        let lease_id = new_id();
        let attempt_id = new_id();
        let attempt_number;
        let mut transitioned_from: Option<TaskStatus> = None;
        {
            let task = state
                .tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let prior = task.status;
            if prior != TaskStatus::Scheduled {
                let next = transition(prior, TaskStatus::Scheduled)?;
                task.status = next;
                task.history.push(next);
                transitioned_from = Some(prior);
            }
            let now = utc_now();
            task.assigned_agent = Some(agent_id);
            task.active_lease = Some(lease_id);
            task.updated_at = now;
            attempt_number = task.attempts.len() as u32 + 1;
            task.attempts.push(TaskAttempt {
                id: attempt_id,
                task_id,
                attempt_number,
                agent_id,
                status: AttemptStatus::Scheduled,
                lease_id: Some(lease_id),
                started_at: None,
                ended_at: None,
                error: None,
            });
            state
                .cancellations
                .insert(task_id, CancellationToken::new());
        }
        state.leases.insert(
            lease_id,
            Lease {
                id: lease_id,
                task_id,
                agent_id,
                issued_at: now,
                expires_at: now + self.lease_duration,
                released_at: None,
            },
        );
        if let Some(agent) = state.agents.get_mut(&agent_id) {
            agent.state = AgentState::Busy;
        }

        drop(state);

        self.emit_internal_guarded(
            EventType::TaskScheduled,
            task_id,
            json!({
                "task_id": task_id,
                "from": transitioned_from.map(|status| status.as_str()),
                "to": TaskStatus::Scheduled.as_str(),
                "agent_id": agent_id,
                "lease_id": lease_id,
                "attempt_id": attempt_id,
                "attempt_number": attempt_number,
                "lease_expires_at": now + self.lease_duration,
                "score": score,
            }),
            Vec::new(),
            None,
        )
        .await?;

        Ok(Some(ScheduledTask {
            task_id,
            agent_id,
            lease_id,
            attempt_id,
            attempt_number,
            score,
        }))
    }

    // -----------------------------------------------------------------------
    // Execution
    // -----------------------------------------------------------------------

    fn persist_artifact(
        &self,
        workspace: &Workspace,
        artifact: &ArtifactRef,
    ) -> AiepResult<ArtifactRef> {
        artifact.validate()?;
        let safe = aiep_harness::safe_relative_path(&artifact.location)?;
        let source = workspace.path().join(safe);
        if !source.is_file() {
            return Err(AiepError::Validation(format!(
                "artifact '{}' does not exist in the isolated workspace",
                artifact.location
            )));
        }
        let bytes = std::fs::read(&source)?;
        if sha256_hex(&bytes) != artifact.sha256 {
            return Err(AiepError::Validation(format!(
                "artifact '{}' content hash does not match declared sha256",
                artifact.location
            )));
        }
        if bytes.len() as u64 != artifact.size_bytes {
            return Err(AiepError::Validation(format!(
                "artifact '{}' byte size does not match declared size",
                artifact.location
            )));
        }
        let destination = self.artifact_path(artifact.artifact_id);
        // Use a unique same-directory temporary file so concurrent/retried
        // attempts cannot overwrite one another's staging bytes.
        let temporary = destination.with_extension(format!("{}.tmp", Uuid::new_v4()));
        let write_result = (|| -> AiepResult<()> {
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&temporary)?;
            file.write_all(&bytes)?;
            file.sync_all()?;
            std::fs::rename(&temporary, &destination)?;
            // Persist the directory entry as well as the file contents on
            // Unix filesystems. Windows does not expose directory fsync here.
            #[cfg(unix)]
            if let Some(parent) = destination.parent() {
                File::open(parent)?.sync_all()?;
            }
            Ok(())
        })();
        if write_result.is_err() {
            let _ = std::fs::remove_file(&temporary);
        }
        write_result?;
        Ok(ArtifactRef {
            artifact_id: artifact.artifact_id,
            kind: artifact.kind.clone(),
            location: destination.to_string_lossy().to_string(),
            sha256: artifact.sha256.clone(),
            size_bytes: artifact.size_bytes,
        })
    }

    /// Fail an execution only while it owns the current lease and attempt.
    /// Late workers from an expired/retried attempt become harmless no-ops.
    async fn fail_running_attempt(
        &self,
        task_id: TaskId,
        lease_id: LeaseId,
        attempt_id: AttemptId,
        error: &str,
    ) -> AiepResult<TaskRecord> {
        let _persistence_guard = self.persistence_gate.lock().await;
        let record = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let RuntimeState {
                tasks,
                agents,
                leases,
                cancellations,
            } = &mut *state;
            let record = tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let owns_current_attempt = record.status == TaskStatus::Running
                && record.active_lease == Some(lease_id)
                && record.attempts.last().map(|attempt| attempt.id) == Some(attempt_id)
                && leases
                    .get(&lease_id)
                    .map(|lease| lease.is_active() && !lease.is_expired(utc_now()))
                    .unwrap_or(false);
            if !owns_current_attempt {
                return Ok(record.clone());
            }
            let next = transition(record.status, TaskStatus::Failed)?;
            record.status = next;
            record.history.push(next);
            record.last_error = Some(error.to_string());
            record.updated_at = utc_now();
            record.active_lease = None;
            if let Some(lease) = leases.get_mut(&lease_id) {
                lease.released_at = Some(utc_now());
            }
            if let Some(attempt) = record.attempts.last_mut() {
                attempt.status = AttemptStatus::Failed;
                attempt.ended_at = Some(utc_now());
                attempt.error = Some(error.to_string());
            }
            if let Some(agent_id) = record.assigned_agent {
                if let Some(agent) = agents.get_mut(&agent_id) {
                    if agent.state == AgentState::Busy {
                        agent.state = AgentState::Ready;
                    }
                }
            }
            if let Some(token) = cancellations.get(&task_id) {
                token.cancel();
            }
            record.clone()
        };
        self.emit_internal_guarded(
            EventType::TaskFailed,
            task_id,
            json!({"task_id": task_id, "from": TaskStatus::Running.as_str(),
                "to": TaskStatus::Failed.as_str(), "lease_id": lease_id,
                "attempt_id": attempt_id, "error": error}),
            Vec::new(),
            None,
        )
        .await?;
        Ok(record)
    }

    pub async fn execute_scheduled(&self, task_id: TaskId) -> AiepResult<ExecutionOutcome> {
        let _persistence_guard = self.persistence_gate.lock().await;
        let now = utc_now();
        let prepared = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let RuntimeState {
                tasks,
                agents,
                leases,
                cancellations,
            } = &mut *state;
            let record = tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            if record.status != TaskStatus::Scheduled {
                return Err(AiepError::InvalidTransition {
                    from: record.status.as_str().to_string(),
                    to: TaskStatus::Running.as_str().to_string(),
                });
            }
            let lease_id = record.active_lease.ok_or_else(|| {
                AiepError::Validation(format!("task {task_id} has no active lease"))
            })?;
            let lease = leases
                .get(&lease_id)
                .ok_or_else(|| AiepError::NotFound(format!("lease {lease_id}")))?;
            if !lease.is_active() {
                return Err(AiepError::Validation(format!(
                    "lease {lease_id} is no longer active"
                )));
            }
            if lease.is_expired(now) {
                return Err(AiepError::BudgetExceeded(format!(
                    "lease {lease_id} expired before execution"
                )));
            }
            let agent_id = record.assigned_agent.ok_or_else(|| {
                AiepError::Validation(format!("task {task_id} has no assigned agent"))
            })?;
            let next = transition(record.status, TaskStatus::Running)?;
            record.status = next;
            record.history.push(next);
            record.updated_at = now;
            let attempt_id = record
                .attempts
                .last()
                .map(|attempt| attempt.id)
                .ok_or_else(|| {
                    AiepError::Validation(format!("task {task_id} has no scheduled attempt"))
                })?;
            if let Some(attempt) = record.attempts.last_mut() {
                attempt.status = AttemptStatus::Running;
                attempt.started_at = Some(now);
            }
            let agent_entry = agents
                .get(&agent_id)
                .ok_or_else(|| AiepError::NotFound(format!("agent {agent_id}")))?;
            let agent = agent_entry.agent.clone();
            let permissions = agent_entry.permissions.clone();
            let descriptor = agent_entry.descriptor.clone();
            let token = cancellations
                .entry(task_id)
                .or_insert_with(CancellationToken::new)
                .clone();
            (
                record.spec.clone(),
                agent_id,
                attempt_id,
                lease_id,
                agent,
                permissions,
                descriptor,
                token,
            )
        };

        let (spec, agent_id, attempt_id, lease_id, agent, permissions, descriptor, token) =
            prepared;

        self.emit_internal_guarded(
            EventType::TaskStarted,
            task_id,
            json!({
                "task_id": task_id,
                "from": TaskStatus::Scheduled.as_str(),
                "to": TaskStatus::Running.as_str(),
                "agent_id": agent_id,
                "agent_name": descriptor.name,
                "attempt_id": attempt_id,
                "lease_id": lease_id,
            }),
            Vec::new(),
            None,
        )
        .await?;
        self.emit_internal_guarded(
            EventType::AgentStarted,
            agent_id,
            json!({"agent_id": agent_id, "task_id": task_id, "attempt_id": attempt_id}),
            Vec::new(),
            None,
        )
        .await?;
        drop(_persistence_guard);

        let mut harness_context =
            HarnessContext::new(task_id, agent_id, permissions, spec.resource_budget.clone())
                .with_cancellation(token.clone());
        harness_context.correlation_id = task_id;
        if let Some(deadline) = spec.deadline {
            harness_context = harness_context.with_deadline(deadline);
        }

        let workspace = match self.harness.prepare_workspace(&harness_context) {
            Ok(workspace) => Arc::new(workspace),
            Err(error) => {
                let message = error.to_string();
                let _ = self
                    .fail_running_attempt(task_id, lease_id, attempt_id, &message)
                    .await;
                return Err(error);
            }
        };

        let context = AgentContext {
            task_id,
            agent_id,
            correlation_id: task_id,
            attempt_id,
            lease_id,
            task: spec.clone(),
            harness: self.harness.clone(),
            harness_context,
            workspace: workspace.clone(),
            cancellation: token.clone(),
        };

        let timeout_ms = {
            let budget_ms = spec.resource_budget.max_ms.max(1);
            match spec.deadline {
                Some(deadline) => {
                    let remaining = (deadline - utc_now()).num_milliseconds();
                    if remaining <= 0 {
                        0
                    } else {
                        (remaining as u64).min(budget_ms)
                    }
                }
                None => budget_ms,
            }
        };
        if timeout_ms == 0 {
            let _ = self
                .fail_running_attempt(task_id, lease_id, attempt_id, "task deadline has passed")
                .await;
            let _ = self
                .emit(
                    EventType::AgentStopped,
                    agent_id,
                    json!({"agent_id": agent_id, "task_id": task_id}),
                    Vec::new(),
                )
                .await;
            return Err(AiepError::BudgetExceeded("task deadline has passed".into()));
        }

        let result = tokio::select! {
            _ = token.cancelled() => Err(AiepError::Agent("task cancelled during execution".into())),
            timed = tokio::time::timeout(Duration::from_millis(timeout_ms), agent.execute(context)) => {
                match timed {
                    Ok(inner) => inner,
                    Err(_) => Err(AiepError::BudgetExceeded(format!(
                        "agent execution exceeded {} ms budget", timeout_ms
                    ))),
                }
            }
        };

        let stopped_payload =
            json!({"agent_id": agent_id, "task_id": task_id, "attempt_id": attempt_id});

        // A cancellation or suspension request updates the task state before
        // the select arm runs.
        {
            let state = self.state.read().await;
            if let Some(record) = state.tasks.get(&task_id) {
                let interrupted = record.status;
                if interrupted == TaskStatus::Cancelled {
                    drop(state);
                    // cancel_task already released the old lease and agent.
                    // Do not mutate shared state here: the task may already have
                    // been retried and assigned a fresh lease while this
                    // cancellation notification was waiting to be processed.
                    let _ = self
                        .emit(
                            EventType::AgentStopped,
                            agent_id,
                            stopped_payload,
                            Vec::new(),
                        )
                        .await;
                    return Err(AiepError::Agent("task cancelled".into()));
                }
                if interrupted == TaskStatus::Suspended {
                    drop(state);
                    // State and agent ownership were already updated by
                    // `suspend_task`; do not overwrite a newer assignment.
                    let _ = self
                        .emit(
                            EventType::AgentStopped,
                            agent_id,
                            stopped_payload,
                            Vec::new(),
                        )
                        .await;
                    return Err(AiepError::Agent("task suspended".into()));
                }
            }
        }

        // A worker may ignore cancellation and return after its lease was
        // revoked and a replacement attempt started. Fence it before accepting
        // output or persisting artifacts/evidence.
        {
            let state = self.state.read().await;
            let current = state
                .tasks
                .get(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let owns_current_attempt = current.status == TaskStatus::Running
                && current.active_lease == Some(lease_id)
                && current.attempts.last().map(|attempt| attempt.id) == Some(attempt_id)
                && state
                    .leases
                    .get(&lease_id)
                    .map(|lease| lease.is_active() && !lease.is_expired(utc_now()))
                    .unwrap_or(false);
            if !owns_current_attempt {
                drop(state);
                let _ = self
                    .emit(
                        EventType::AgentStopped,
                        agent_id,
                        json!({"agent_id": agent_id, "task_id": task_id,
                        "attempt_id": attempt_id, "stale_lease": true}),
                        Vec::new(),
                    )
                    .await;
                return Err(AiepError::Agent(
                    "stale execution lease; output discarded".into(),
                ));
            }
        }

        let output = match result {
            Ok(output) if output.success => output,
            Ok(output) => {
                let message = output
                    .detail
                    .unwrap_or_else(|| "agent reported failure".into());
                let _ = self
                    .fail_running_attempt(task_id, lease_id, attempt_id, &message)
                    .await;
                let _ = self
                    .emit(
                        EventType::AgentStopped,
                        agent_id,
                        stopped_payload,
                        Vec::new(),
                    )
                    .await;
                return Err(AiepError::Agent(message));
            }
            Err(error) => {
                let message = error.to_string();
                let _ = self
                    .fail_running_attempt(task_id, lease_id, attempt_id, &message)
                    .await;
                let _ = self
                    .emit(
                        EventType::AgentStopped,
                        agent_id,
                        stopped_payload,
                        Vec::new(),
                    )
                    .await;
                return Err(error);
            }
        };

        // Persist produced artifacts outside the ephemeral workspace.
        let mut persisted_artifacts = Vec::new();
        for artifact in &output.artifacts {
            match self.persist_artifact(&workspace, artifact) {
                Ok(persisted) => persisted_artifacts.push(persisted),
                Err(error) => {
                    let message = format!("artifact persistence failed: {error}");
                    let _ = self
                        .fail_running_attempt(task_id, lease_id, attempt_id, &message)
                        .await;
                    let _ = self
                        .emit(
                            EventType::AgentStopped,
                            agent_id,
                            stopped_payload,
                            Vec::new(),
                        )
                        .await;
                    return Err(error);
                }
            }
        }

        let mut evidence_ids = Vec::new();
        for record in &output.evidence {
            if let Err(error) = self.ledger.append_evidence(record).await {
                let message = format!("evidence persistence failed: {error}");
                let _ = self
                    .fail_running_attempt(task_id, lease_id, attempt_id, &message)
                    .await;
                let _ = self
                    .emit(
                        EventType::AgentStopped,
                        agent_id,
                        stopped_payload,
                        Vec::new(),
                    )
                    .await;
                return Err(error);
            }
            evidence_ids.push(record.id);
        }
        for artifact in &persisted_artifacts {
            let mut record = EvidenceRecord::new(
                format!(
                    "artifact {} produced by task {task_id}",
                    artifact.artifact_id
                ),
                "aiep-runtime",
                "artifact",
                artifact.sha256.clone(),
                VerificationStatus::Proposed,
            )
            .with_artifact(artifact.clone())
            .with_correlation(task_id);
            record.metadata = json!({
                "task_id": task_id,
                "agent_id": agent_id,
                "attempt_id": attempt_id,
                "kind": artifact.kind,
                "size_bytes": artifact.size_bytes,
            });
            if let Err(error) = self.ledger.append_evidence(&record).await {
                let message = format!("artifact evidence persistence failed: {error}");
                let _ = self
                    .fail_running_attempt(task_id, lease_id, attempt_id, &message)
                    .await;
                let _ = self
                    .emit(
                        EventType::AgentStopped,
                        agent_id,
                        stopped_payload,
                        Vec::new(),
                    )
                    .await;
                return Err(error);
            }
            evidence_ids.push(record.id);
        }

        let outcome_artifact = persisted_artifacts.first().cloned();
        let _persistence_guard = self.persistence_gate.lock().await;
        {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let RuntimeState {
                tasks,
                agents: _,
                leases,
                cancellations: _,
            } = &mut *state;
            let record = tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let prior = record.status;
            let owns_current_attempt = prior == TaskStatus::Running
                && record.active_lease == Some(lease_id)
                && record.attempts.last().map(|attempt| attempt.id) == Some(attempt_id)
                && leases
                    .get(&lease_id)
                    .map(|lease| lease.is_active() && !lease.is_expired(utc_now()))
                    .unwrap_or(false);
            if !owns_current_attempt {
                return Err(AiepError::Agent(
                    "execution lease was fenced before verification".into(),
                ));
            }
            let next = transition(prior, TaskStatus::Verifying)?;
            record.status = next;
            record.history.push(next);
            record.output = outcome_artifact.clone();
            record.metrics = output.metrics.clone();
            record.updated_at = utc_now();
            if let Some(attempt) = record.attempts.last_mut() {
                attempt.status = AttemptStatus::Verifying;
                attempt.ended_at = Some(utc_now());
            }
            if let Some(lease_id) = record.active_lease.take() {
                if let Some(lease) = leases.get_mut(&lease_id) {
                    lease.released_at = Some(utc_now());
                }
            }
            // The agent stays Busy through Verification, and is only released
            // once an independent verification report decides the task.
        }

        self.emit_internal_guarded(
            EventType::TaskVerifying,
            task_id,
            json!({
                "task_id": task_id,
                "from": TaskStatus::Running.as_str(),
                "to": TaskStatus::Verifying.as_str(),
                "attempt_id": attempt_id,
                "artifact_id": outcome_artifact.as_ref().map(|artifact| artifact.artifact_id),
                "evidence_refs": evidence_ids,
            }),
            evidence_ids.clone(),
            None,
        )
        .await?;
        self.emit_internal_guarded(
            EventType::AgentStopped,
            agent_id,
            stopped_payload,
            Vec::new(),
            None,
        )
        .await?;
        drop(_persistence_guard);

        // Keep the workspace alive until after persistence and then release it.
        drop(workspace);

        Ok(ExecutionOutcome {
            task_id,
            status: TaskStatus::Verifying,
            artifact: outcome_artifact,
            artifacts: persisted_artifacts,
            metrics: output.metrics,
            logs: output.logs,
            evidence_ids,
        })
    }

    // -----------------------------------------------------------------------
    // Verification gate
    // -----------------------------------------------------------------------

    pub async fn apply_verification(
        &self,
        task_id: TaskId,
        report: &VerificationReport,
    ) -> AiepResult<TaskRecord> {
        let summary = VerificationSummary {
            report_id: report.id,
            passed: report.passed,
            verifier_version: report.verifier_version.clone(),
            checks: report.checks.len(),
            evidence: report.evidence.clone(),
        };

        let failed_report = {
            let state = self.state.read().await;
            let record = state
                .tasks
                .get(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            if record.status != TaskStatus::Verifying {
                return Err(AiepError::InvalidTransition {
                    from: record.status.as_str().to_string(),
                    to: if report.passed {
                        TaskStatus::Completed.as_str().to_string()
                    } else {
                        TaskStatus::RevisionRequired.as_str().to_string()
                    },
                });
            }
            if let Some(output) = &record.output {
                if output.artifact_id != report.subject.artifact_id {
                    return Err(AiepError::Verification(format!(
                        "report {} verifies artifact {}, but task output is {}",
                        report.id, report.subject.artifact_id, output.artifact_id
                    )));
                }
            }
            !report.passed
        };

        if failed_report {
            let _persistence_guard = self.persistence_gate.lock().await;
            {
                self.ensure_writable()?;
            let mut state = self.state.write().await;
                let RuntimeState { tasks, agents, .. } = &mut *state;
                let record = tasks
                    .get_mut(&task_id)
                    .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
                let next = transition(record.status, TaskStatus::RevisionRequired)?;
                record.status = next;
                record.history.push(next);
                record.verification = Some(summary);
                record.last_error = Some(format!(
                    "independent verification report {} failed",
                    report.id
                ));
                record.updated_at = utc_now();
                if let Some(attempt) = record.attempts.last_mut() {
                    attempt.status = AttemptStatus::RevisionRequired;
                }
                if let Some(agent_id) = record.assigned_agent {
                    if let Some(agent) = agents.get_mut(&agent_id) {
                        if agent.state == AgentState::Busy {
                            agent.state = AgentState::Ready;
                        }
                    }
                }
            }
            let audit = AuditRecord::new(
                "aiep-verifier",
                "task.verification_rejected",
                format!("task:{task_id}"),
                json!({"report_id": report.id}),
            );
            self.emit_internal_guarded(
                EventType::TaskRevisionRequired,
                task_id,
                json!({
                    "task_id": task_id,
                    "from": TaskStatus::Verifying.as_str(),
                    "to": TaskStatus::RevisionRequired.as_str(),
                    "report_id": report.id,
                    "failed_checks": report
                        .checks
                        .iter()
                        .filter(|check| !check.passed)
                        .map(|check| check.name.clone())
                        .collect::<Vec<_>>(),
                }),
                report.evidence.clone(),
                Some(audit),
            )
            .await?;
            return Err(AiepError::Verification(format!(
                "independent verification report {} failed for task {task_id}",
                report.id
            )));
        }

        let _persistence_guard = self.persistence_gate.lock().await;
        let record = {
            self.ensure_writable()?;
            let mut state = self.state.write().await;
            let RuntimeState { tasks, agents, .. } = &mut *state;
            let record = tasks
                .get_mut(&task_id)
                .ok_or_else(|| AiepError::NotFound(format!("task {task_id}")))?;
            let next = transition(record.status, TaskStatus::Completed)?;
            record.status = next;
            record.history.push(next);
            record.verification = Some(summary);
            record.last_error = None;
            record.updated_at = utc_now();
            if let Some(attempt) = record.attempts.last_mut() {
                attempt.status = AttemptStatus::Completed;
            }
            if let Some(agent_id) = record.assigned_agent {
                if let Some(agent) = agents.get_mut(&agent_id) {
                    if agent.state == AgentState::Busy {
                        agent.state = AgentState::Ready;
                    }
                }
            }
            record.clone()
        };
        let audit = AuditRecord::new(
            "aiep-verifier",
            "task.completed",
            format!("task:{task_id}"),
            json!({"report_id": report.id, "artifact_id": report.subject.artifact_id}),
        );
        self.emit_internal_guarded(
            EventType::TaskCompleted,
            task_id,
            json!({
                "task_id": task_id,
                "from": TaskStatus::Verifying.as_str(),
                "to": TaskStatus::Completed.as_str(),
                "report_id": report.id,
                "verifier_version": report.verifier_version,
                "checks": report.checks.len(),
            }),
            report.evidence.clone(),
            Some(audit),
        )
        .await?;
        Ok(record)
    }

    /// Run the independent verifier and apply its report to the task gate.
    pub async fn verify_and_complete(
        &self,
        task_id: TaskId,
        spec: &VerificationSpec,
    ) -> AiepResult<VerificationReport> {
        let record = self.get_task(task_id).await?;
        let mut spec = spec.clone();
        if spec.correlation_id.is_none() {
            spec.correlation_id = Some(task_id);
        }
        if let Some(output) = &record.output {
            if spec.artifact.artifact_id != output.artifact_id {
                return Err(AiepError::Validation(format!(
                    "verification spec artifact {} does not match task output {}",
                    spec.artifact.artifact_id, output.artifact_id
                )));
            }
        }
        let report = self.verifier.verify(&spec).await?;
        self.apply_verification(task_id, &report).await?;
        Ok(report)
    }

    /// Build a verifier spec for the task output using stored artifact bytes.
    pub async fn verification_spec_for_output(
        &self,
        task_id: TaskId,
        acceptance_criteria: Vec<AcceptanceCriterion>,
    ) -> AiepResult<VerificationSpec> {
        let record = self.get_task(task_id).await?;
        let output = record.output.ok_or_else(|| {
            AiepError::NotFound(format!("task {task_id} has no produced artifact"))
        })?;
        let bytes = self.artifact_bytes(output.artifact_id)?;
        let mut spec = VerificationSpec::new(output, bytes);
        spec.acceptance_criteria = acceptance_criteria;
        spec.correlation_id = Some(task_id);
        Ok(spec)
    }

    // -----------------------------------------------------------------------
    // Leases
    // -----------------------------------------------------------------------

    pub async fn get_lease(&self, lease_id: LeaseId) -> AiepResult<Lease> {
        self.ensure_writable()?;
        let state = self.state.read().await;
        state
            .leases
            .get(&lease_id)
            .cloned()
            .ok_or_else(|| AiepError::NotFound(format!("lease {lease_id}")))
    }

    pub async fn list_leases(&self) -> Vec<Lease> {
        let state = self.state.read().await;
        let mut leases: Vec<Lease> = state.leases.values().cloned().collect();
        leases.sort_by_key(|lease| lease.issued_at);
        leases
    }

    /// Release expired leases. Running tasks fail and can be retried; queued
    /// scheduled tasks lose their reservation and become schedulable again.
    pub async fn expire_leases(&self, now: DateTime<Utc>) -> AiepResult<Vec<LeaseId>> {
        let _persistence_guard = self.persistence_gate.lock().await;
        let mut expired_ids = Vec::new();
        let mut emissions: Vec<(EventType, TaskId, Value)> = Vec::new();
        self.ensure_writable()?;
            let mut state = self.state.write().await;
        let RuntimeState {
            tasks,
            agents,
            leases,
            cancellations,
        } = &mut *state;

        let mut ids: Vec<LeaseId> = leases.keys().copied().collect();
        ids.sort_unstable();
        for lease_id in ids {
            let Some(lease) = leases.get(&lease_id).cloned() else {
                continue;
            };
            if !lease.is_expired(now) {
                continue;
            }
            if let Some(entry) = leases.get_mut(&lease_id) {
                entry.released_at = Some(now);
            }
            expired_ids.push(lease_id);
            let Some(record) = tasks.get_mut(&lease.task_id) else {
                continue;
            };
            if record.active_lease == Some(lease_id) {
                record.active_lease = None;
            }
            match record.status {
                TaskStatus::Running => {
                    let next = transition(record.status, TaskStatus::Failed)?;
                    record.status = next;
                    record.history.push(next);
                    record.last_error = Some(format!("lease {lease_id} expired"));
                    record.updated_at = now;
                    if let Some(attempt) = record.attempts.last_mut() {
                        attempt.status = AttemptStatus::Failed;
                        attempt.ended_at = Some(now);
                        attempt.error = Some("lease expired".into());
                    }
                    if let Some(token) = cancellations.get(&record.spec.id) {
                        token.cancel();
                    }
                    if let Some(agent) = agents.get_mut(&lease.agent_id) {
                        if agent.state == AgentState::Busy {
                            agent.state = AgentState::Ready;
                        }
                    }
                    emissions.push((
                        EventType::TaskFailed,
                        lease.task_id,
                        json!({
                            "task_id": lease.task_id,
                            "from": TaskStatus::Running.as_str(),
                            "to": TaskStatus::Failed.as_str(),
                            "reason": "lease_expired",
                            "lease_id": lease_id,
                        }),
                    ));
                }
                TaskStatus::Scheduled => {
                    record.assigned_agent = None;
                    record.updated_at = now;
                    if let Some(attempt) = record.attempts.last_mut() {
                        if attempt.status == AttemptStatus::Scheduled {
                            attempt.status = AttemptStatus::Failed;
                            attempt.ended_at = Some(now);
                            attempt.error = Some("lease expired before execution".into());
                        }
                    }
                    if let Some(agent) = agents.get_mut(&lease.agent_id) {
                        if agent.state == AgentState::Busy {
                            agent.state = AgentState::Ready;
                        }
                    }
                    emissions.push((
                        EventType::TaskWaiting,
                        lease.task_id,
                        json!({
                            "task_id": lease.task_id,
                            "reason": "lease_expired_requeued",
                            "lease_id": lease_id,
                            "status": TaskStatus::Scheduled.as_str(),
                        }),
                    ));
                }
                _ => {}
            }
        }
        drop(state);

        self.emit_batch_with_snapshot_guarded(
            emissions
                .into_iter()
                .map(|(event_type, task_id, payload)| (event_type, task_id, payload))
                .collect(),
        )
        .await?;
        Ok(expired_ids)
    }

    pub async fn audit_records(&self) -> AiepResult<Vec<AuditRecord>> {
        self.ensure_writable()?;
        self.ledger.list_audit().await
    }
}

#[cfg(test)]
mod fencing_tests {
    use super::*;
    use aiep_harness::HarnessCore;
    use aiep_ledger::{EventLedger, InMemoryLedger};
    use aiep_verifier::IndependentVerifier;

    #[tokio::test]
    async fn stale_attempt_failure_cannot_mutate_replacement_attempt() {
        let ledger = Arc::new(InMemoryLedger::new());
        let runtime = Runtime::new(
            ledger.clone(),
            Arc::new(HarnessCore::new()),
            Arc::new(IndependentVerifier::new(ledger.clone())),
        )
        .unwrap();

        let task_id = new_id();
        let agent_id = new_id();
        let old_lease_id = new_id();
        let old_attempt_id = new_id();
        let current_lease_id = new_id();
        let current_attempt_id = new_id();
        let now = utc_now();

        let mut task = TaskRecord::new(TaskSpec::new("fencing test", "preserve new attempt"));
        task.status = TaskStatus::Running;
        task.active_lease = Some(current_lease_id);
        task.assigned_agent = Some(agent_id);
        task.attempts.push(TaskAttempt {
            id: current_attempt_id,
            task_id,
            attempt_number: 2,
            agent_id,
            status: AttemptStatus::Running,
            lease_id: Some(current_lease_id),
            started_at: Some(now),
            ended_at: None,
            error: None,
        });

        {
            let mut state = runtime.state.write().await;
            state.tasks.insert(task_id, task);
            state.leases.insert(
                current_lease_id,
                Lease {
                    id: current_lease_id,
                    task_id,
                    agent_id,
                    issued_at: now,
                    expires_at: now + ChronoDuration::seconds(60),
                    released_at: None,
                },
            );
        }

        runtime
            .fail_running_attempt(
                task_id,
                old_lease_id,
                old_attempt_id,
                "late failure from previous worker",
            )
            .await
            .unwrap();

        let current = runtime.get_task(task_id).await.unwrap();
        assert_eq!(current.status, TaskStatus::Running);
        assert_eq!(current.active_lease, Some(current_lease_id));
        assert_eq!(current.attempts.last().unwrap().id, current_attempt_id);
        assert_eq!(
            current.attempts.last().unwrap().status,
            AttemptStatus::Running
        );
        assert!(ledger.list_all().await.unwrap().is_empty());
    }
    #[tokio::test]
    async fn task_creation_waits_for_persistence_gate_before_mutating_state() {
        let ledger = Arc::new(InMemoryLedger::new());
        let runtime = Arc::new(
            Runtime::new(
                ledger.clone(),
                Arc::new(HarnessCore::new()),
                Arc::new(IndependentVerifier::new(ledger.clone())),
            )
            .unwrap(),
        );

        let spec = TaskSpec::new("serialized create", "state must not lead its durable event");
        let task_id = spec.id;
        let gate = runtime.persistence_gate.lock().await;
        let runtime_for_task = runtime.clone();
        let mut create = tokio::spawn(async move { runtime_for_task.create_task(spec).await });

        // The task is blocked on the gate; it must not publish an in-memory
        // mutation while another transaction owns the persistence boundary.
        assert!(
            tokio::time::timeout(std::time::Duration::from_millis(25), &mut create)
                .await
                .is_err()
        );
        assert!(matches!(
            runtime.get_task(task_id).await,
            Err(AiepError::NotFound(_))
        ));

        drop(gate);
        let created = create.await.unwrap().unwrap();
        assert_eq!(created.spec.id, task_id);

        let snapshot = ledger.load_runtime_snapshot().await.unwrap().unwrap();
        assert!(snapshot["tasks"].get(&task_id.to_string()).is_some());
        let events = ledger.list_all().await.unwrap();
        assert_eq!(events.len(), 1);
        assert_eq!(events[0].event_type, EventType::TaskCreated.as_str());
    }

    #[tokio::test]
    async fn lease_expiry_commits_all_events_and_final_snapshot_as_one_batch() {
        let ledger = Arc::new(InMemoryLedger::new());
        let runtime = Runtime::new(
            ledger.clone(),
            Arc::new(HarnessCore::new()),
            Arc::new(IndependentVerifier::new(ledger.clone())),
        )
        .unwrap();
        let now = utc_now();
        let task_ids = [new_id(), new_id()];
        let lease_ids = [new_id(), new_id()];

        {
            let mut state = runtime.state.write().await;
            for index in 0..2 {
                let task_id = task_ids[index];
                let lease_id = lease_ids[index];
                let mut spec = TaskSpec::new(
                    format!("expiry-{index}"),
                    "batch persistence",
                );
                spec.id = task_id;
                let mut task = TaskRecord::new(spec);
                task.status = TaskStatus::Running;
                task.active_lease = Some(lease_id);
                state.tasks.insert(task_id, task);
                state.leases.insert(
                    lease_id,
                    Lease {
                        id: lease_id,
                        task_id,
                        agent_id: new_id(),
                        issued_at: now - ChronoDuration::seconds(120),
                        expires_at: now - ChronoDuration::seconds(60),
                        released_at: None,
                    },
                );
            }
        }

        let expired = runtime
            .expire_leases(now)
            .await
            .expect("lease expiry batch should commit");
        assert_eq!(expired.len(), 2);

        let events = ledger.list_all().await.unwrap();
        assert_eq!(events.len(), 2);
        assert!(events.iter().all(|event| event.event_type == EventType::TaskFailed.as_str()));
        let snapshot = ledger.load_runtime_snapshot().await.unwrap().unwrap();
        for task_id in task_ids {
            assert_eq!(
                snapshot["tasks"]
                    .get(task_id.to_string().as_str())
                    .unwrap()["status"]
                    .as_str(),
                Some(TaskStatus::Failed.as_str())
            );
        }
    }

    #[tokio::test]
    async fn lease_expiry_without_task_event_still_persists_released_lease_snapshot() {
        let ledger = Arc::new(InMemoryLedger::new());
        let runtime = Runtime::new(
            ledger.clone(),
            Arc::new(HarnessCore::new()),
            Arc::new(IndependentVerifier::new(ledger.clone())),
        )
        .unwrap();
        let now = utc_now();
        let lease_id = new_id();
        let task_id = new_id();

        {
            let mut state = runtime.state.write().await;
            state.leases.insert(
                lease_id,
                Lease {
                    id: lease_id,
                    task_id,
                    agent_id: new_id(),
                    issued_at: now - ChronoDuration::seconds(120),
                    expires_at: now - ChronoDuration::seconds(60),
                    released_at: None,
                },
            );
        }

        assert_eq!(runtime.expire_leases(now).await.unwrap(), vec![lease_id]);
        assert!(ledger.list_all().await.unwrap().is_empty());
        let snapshot = ledger.load_runtime_snapshot().await.unwrap().unwrap();
        assert!(snapshot["leases"]
            .get(lease_id.to_string().as_str())
            .unwrap()["released_at"]
            .is_string());
    }

    #[tokio::test]
    async fn persistence_fault_fail_stops_new_task_mutations() {
        let ledger = Arc::new(InMemoryLedger::new());
        let runtime = Runtime::new(
            ledger.clone(),
            Arc::new(HarnessCore::new()),
            Arc::new(IndependentVerifier::new(ledger.clone())),
        )
        .unwrap();
        runtime.persistence_fault.store(true, Ordering::Release);

        let spec = TaskSpec::new("must not persist", "fail closed after ledger error");
        let task_id = spec.id;
        let result = runtime.create_task(spec).await;

        assert!(matches!(result, Err(AiepError::Ledger(message)) if message.contains("fail-stopped")));
        assert!(matches!(runtime.get_task(task_id).await, Err(AiepError::Ledger(message)) if message.contains("fail-stopped")));
    }

}
