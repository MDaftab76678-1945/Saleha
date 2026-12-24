//! Harness Core: context validation, least-privilege permissions, resource
//! budgets, isolated workspaces and evidence capture for AIEP v0.1.

use aiep_core::{
    sha256_hex, utc_now, AgentId, AiepError, AiepResult, ArtifactRef, ResourceBudget, TaskId,
};
use aiep_ledger::{EvidenceRecord, VerificationStatus};
use async_trait::async_trait;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeSet, HashMap};
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};
use tempfile::TempDir;
use tokio_util::sync::CancellationToken;
use uuid::Uuid;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Permission {
    ReadArtifact,
    WriteWorkspace,
    ExecuteTest,
    ReadKnowledge,
    WriteExperiment,
    RequestNetworkAccess,
}

impl Permission {
    pub fn as_str(&self) -> &'static str {
        match self {
            Permission::ReadArtifact => "read_artifact",
            Permission::WriteWorkspace => "write_workspace",
            Permission::ExecuteTest => "execute_test",
            Permission::ReadKnowledge => "read_knowledge",
            Permission::WriteExperiment => "write_experiment",
            Permission::RequestNetworkAccess => "request_network_access",
        }
    }

    pub fn parse(value: &str) -> AiepResult<Self> {
        match value {
            "read_artifact" => Ok(Permission::ReadArtifact),
            "write_workspace" => Ok(Permission::WriteWorkspace),
            "execute_test" => Ok(Permission::ExecuteTest),
            "read_knowledge" => Ok(Permission::ReadKnowledge),
            "write_experiment" => Ok(Permission::WriteExperiment),
            "request_network_access" => Ok(Permission::RequestNetworkAccess),
            other => Err(AiepError::Validation(format!(
                "unknown permission '{other}'"
            ))),
        }
    }
}

impl std::fmt::Display for Permission {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(self.as_str())
    }
}

#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(transparent)]
pub struct PermissionSet {
    permissions: BTreeSet<Permission>,
}

impl PermissionSet {
    pub fn empty() -> Self {
        Self::default()
    }

    pub fn new<I: IntoIterator<Item = Permission>>(permissions: I) -> Self {
        Self {
            permissions: permissions.into_iter().collect(),
        }
    }

    pub fn from_strs(values: &[String]) -> AiepResult<Self> {
        let mut set = Self::empty();
        for value in values {
            set.permissions.insert(Permission::parse(value)?);
        }
        Ok(set)
    }

    pub fn contains(&self, permission: Permission) -> bool {
        self.permissions.contains(&permission)
    }

    pub fn insert(&mut self, permission: Permission) {
        self.permissions.insert(permission);
    }

    pub fn iter(&self) -> impl Iterator<Item = &Permission> {
        self.permissions.iter()
    }

    pub fn is_empty(&self) -> bool {
        self.permissions.is_empty()
    }

    pub fn len(&self) -> usize {
        self.permissions.len()
    }

    pub fn to_strings(&self) -> Vec<String> {
        self.permissions
            .iter()
            .map(|permission| permission.as_str().to_string())
            .collect()
    }

    /// Return a narrowed set only when every requested permission is already
    /// held by the parent. A requester can never widen its own privileges.
    pub fn narrow(&self, requested: &PermissionSet) -> AiepResult<PermissionSet> {
        for permission in requested.iter() {
            if !self.contains(*permission) {
                return Err(AiepError::Unauthorized(format!(
                    "cannot grant unheld permission '{permission}'"
                )));
            }
        }
        Ok(requested.clone())
    }

    pub fn intersection(&self, other: &PermissionSet) -> PermissionSet {
        PermissionSet {
            permissions: self
                .permissions
                .intersection(&other.permissions)
                .copied()
                .collect(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PermissionScope {
    pub task_id: TaskId,
    pub agent_id: AgentId,
    pub permissions: PermissionSet,
}

impl PermissionScope {
    pub fn new(task_id: TaskId, agent_id: AgentId, permissions: PermissionSet) -> Self {
        Self {
            task_id,
            agent_id,
            permissions,
        }
    }
}

/// Host-controlled permission grants, scoped per task and agent.
#[derive(Debug, Default)]
pub struct PermissionManager {
    grants: HashMap<(TaskId, AgentId), PermissionSet>,
}

impl PermissionManager {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn grant(&mut self, scope: PermissionScope) {
        self.grants
            .insert((scope.task_id, scope.agent_id), scope.permissions);
    }

    pub fn permissions_for(&self, task_id: TaskId, agent_id: AgentId) -> PermissionSet {
        self.grants
            .get(&(task_id, agent_id))
            .cloned()
            .unwrap_or_else(PermissionSet::empty)
    }

    pub fn authorize(
        &self,
        task_id: TaskId,
        agent_id: AgentId,
        permission: Permission,
    ) -> AiepResult<()> {
        if self.permissions_for(task_id, agent_id).contains(permission) {
            Ok(())
        } else {
            Err(AiepError::Unauthorized(format!(
                "agent {agent_id} lacks permission '{permission}' for task {task_id}"
            )))
        }
    }

    /// Narrow an existing task/agent grant. Never expands the grant.
    pub fn narrow(
        &mut self,
        task_id: TaskId,
        agent_id: AgentId,
        requested: &PermissionSet,
    ) -> AiepResult<PermissionSet> {
        let current = self.permissions_for(task_id, agent_id);
        let narrowed = current.narrow(requested)?;
        self.grants.insert((task_id, agent_id), narrowed.clone());
        Ok(narrowed)
    }

    pub fn revoke(&mut self, task_id: TaskId, agent_id: AgentId) {
        self.grants.remove(&(task_id, agent_id));
    }
}

#[derive(Debug, Clone)]
pub struct HarnessContext {
    pub task_id: TaskId,
    pub agent_id: AgentId,
    pub correlation_id: Uuid,
    pub permissions: PermissionSet,
    pub resource_budget: ResourceBudget,
    pub deadline: Option<DateTime<Utc>>,
    pub cancellation: CancellationToken,
}

impl HarnessContext {
    pub fn new(
        task_id: TaskId,
        agent_id: AgentId,
        permissions: PermissionSet,
        resource_budget: ResourceBudget,
    ) -> Self {
        Self {
            task_id,
            agent_id,
            correlation_id: Uuid::new_v4(),
            permissions,
            resource_budget,
            deadline: None,
            cancellation: CancellationToken::new(),
        }
    }

    pub fn with_deadline(mut self, deadline: DateTime<Utc>) -> Self {
        self.deadline = Some(deadline);
        self
    }

    pub fn with_cancellation(mut self, cancellation: CancellationToken) -> Self {
        self.cancellation = cancellation;
        self
    }

    pub fn validate(&self) -> AiepResult<()> {
        self.resource_budget.validate()?;
        if self.cancellation.is_cancelled() {
            return Err(AiepError::Unauthorized(
                "execution cancelled before operation".into(),
            ));
        }
        if let Some(deadline) = self.deadline {
            if deadline <= utc_now() {
                return Err(AiepError::BudgetExceeded("task deadline has passed".into()));
            }
        }
        Ok(())
    }

    pub fn require(&self, permission: Permission) -> AiepResult<()> {
        if self.permissions.contains(permission) {
            Ok(())
        } else {
            Err(AiepError::Unauthorized(format!(
                "permission '{permission}' is not granted to agent {} for task {}",
                self.agent_id, self.task_id
            )))
        }
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq)]
pub struct BudgetUsage {
    pub elapsed_ms: u64,
    pub tokens_used: u64,
    pub memory_mb_used: u64,
    pub cost_units_used: f64,
}

#[derive(Debug, Clone)]
pub struct BudgetTracker {
    budget: ResourceBudget,
    started: Instant,
    tokens_used: u64,
    memory_mb_used: u64,
    cost_units_used: f64,
}

impl BudgetTracker {
    pub fn new(budget: ResourceBudget) -> AiepResult<Self> {
        budget.validate()?;
        Ok(Self {
            budget,
            started: Instant::now(),
            tokens_used: 0,
            memory_mb_used: 0,
            cost_units_used: 0.0,
        })
    }

    pub fn elapsed_ms(&self) -> u64 {
        self.started.elapsed().as_millis() as u64
    }

    pub fn usage(&self) -> BudgetUsage {
        BudgetUsage {
            elapsed_ms: self.elapsed_ms(),
            tokens_used: self.tokens_used,
            memory_mb_used: self.memory_mb_used,
            cost_units_used: self.cost_units_used,
        }
    }

    pub fn remaining_ms(&self) -> u64 {
        self.budget.max_ms.saturating_sub(self.elapsed_ms())
    }

    pub fn check_elapsed(&self) -> AiepResult<()> {
        let elapsed = self.elapsed_ms();
        if elapsed > self.budget.max_ms {
            return Err(AiepError::BudgetExceeded(format!(
                "elapsed {elapsed} ms exceeds budget {} ms",
                self.budget.max_ms
            )));
        }
        Ok(())
    }

    pub fn charge_tokens(&mut self, tokens: u64) -> AiepResult<()> {
        self.tokens_used = self.tokens_used.saturating_add(tokens);
        if self.tokens_used > self.budget.max_tokens {
            return Err(AiepError::BudgetExceeded(format!(
                "token usage {} exceeds budget {}",
                self.tokens_used, self.budget.max_tokens
            )));
        }
        self.check_elapsed()
    }

    pub fn charge_memory_mb(&mut self, memory_mb: u64) -> AiepResult<()> {
        self.memory_mb_used = self.memory_mb_used.saturating_add(memory_mb);
        if self.memory_mb_used > self.budget.max_memory_mb {
            return Err(AiepError::BudgetExceeded(format!(
                "memory usage {} MB exceeds budget {} MB",
                self.memory_mb_used, self.budget.max_memory_mb
            )));
        }
        self.check_elapsed()
    }

    pub fn charge_cost(&mut self, cost_units: f64) -> AiepResult<()> {
        if !cost_units.is_finite() || cost_units < 0.0 {
            return Err(AiepError::Validation(
                "cost charge must be finite and non-negative".into(),
            ));
        }
        self.cost_units_used += cost_units;
        if self.cost_units_used > self.budget.max_cost_units {
            return Err(AiepError::BudgetExceeded(format!(
                "cost usage {} exceeds budget {}",
                self.cost_units_used, self.budget.max_cost_units
            )));
        }
        self.check_elapsed()
    }
}

/// An isolated temporary workspace for one execution context.
pub struct Workspace {
    _temp: TempDir,
    root: PathBuf,
}

impl Workspace {
    pub fn create(task_id: TaskId, agent_id: AgentId) -> AiepResult<Self> {
        let task_prefix: String = task_id.to_string().chars().take(8).collect();
        let agent_prefix: String = agent_id.to_string().chars().take(8).collect();
        let temp = tempfile::Builder::new()
            .prefix(&format!("aiep-{task_prefix}-{agent_prefix}-"))
            .tempdir()?;
        let root = temp.path().to_path_buf();
        Ok(Self { _temp: temp, root })
    }

    pub fn path(&self) -> &Path {
        &self.root
    }

    pub fn write_file(&self, relative_path: &str, content: &[u8]) -> AiepResult<PathBuf> {
        let safe = safe_relative_path(relative_path)?;
        let target = self.root.join(&safe);
        if let Some(parent) = target.parent() {
            std::fs::create_dir_all(parent)?;
        }
        std::fs::write(&target, content)?;
        Ok(target)
    }

    pub fn read_file(&self, relative_path: &str) -> AiepResult<Vec<u8>> {
        let safe = safe_relative_path(relative_path)?;
        let target = self.root.join(&safe);
        if !target.exists() {
            return Err(AiepError::NotFound(format!(
                "workspace file '{relative_path}' does not exist"
            )));
        }
        std::fs::read(target).map_err(AiepError::from)
    }
}

/// Reject absolute paths and parent traversal components.
pub fn safe_relative_path(relative_path: &str) -> AiepResult<PathBuf> {
    let trimmed = relative_path.trim();
    if trimmed.is_empty() {
        return Err(AiepError::Validation(
            "relative path must not be empty".into(),
        ));
    }
    let path = Path::new(trimmed);
    if path.is_absolute() {
        return Err(AiepError::Unauthorized(format!(
            "absolute path '{relative_path}' is not allowed"
        )));
    }
    let mut safe = PathBuf::new();
    for component in path.components() {
        match component {
            Component::Normal(part) => safe.push(part),
            Component::CurDir => {}
            Component::ParentDir | Component::RootDir | Component::Prefix(_) => {
                return Err(AiepError::Unauthorized(format!(
                    "path traversal is not allowed: '{relative_path}'"
                )))
            }
        }
    }
    if safe.as_os_str().is_empty() {
        return Err(AiepError::Validation(
            "relative path must name a file".into(),
        ));
    }
    Ok(safe)
}

#[derive(Debug, Clone)]
pub enum HarnessOperation {
    ReadArtifact {
        relative_path: String,
    },
    WriteWorkspace {
        relative_path: String,
        content: Vec<u8>,
    },
    ExecuteTest {
        program: String,
        args: Vec<String>,
    },
    ReadKnowledge {
        query: String,
    },
    WriteExperiment {
        name: String,
        payload: String,
    },
    RequestNetworkAccess {
        endpoint: String,
    },
}

impl HarnessOperation {
    pub fn required_permission(&self) -> Permission {
        match self {
            HarnessOperation::ReadArtifact { .. } => Permission::ReadArtifact,
            HarnessOperation::WriteWorkspace { .. } => Permission::WriteWorkspace,
            HarnessOperation::ExecuteTest { .. } => Permission::ExecuteTest,
            HarnessOperation::ReadKnowledge { .. } => Permission::ReadKnowledge,
            HarnessOperation::WriteExperiment { .. } => Permission::WriteExperiment,
            HarnessOperation::RequestNetworkAccess { .. } => Permission::RequestNetworkAccess,
        }
    }

    pub fn name(&self) -> &'static str {
        match self {
            HarnessOperation::ReadArtifact { .. } => "read_artifact",
            HarnessOperation::WriteWorkspace { .. } => "write_workspace",
            HarnessOperation::ExecuteTest { .. } => "execute_test",
            HarnessOperation::ReadKnowledge { .. } => "read_knowledge",
            HarnessOperation::WriteExperiment { .. } => "write_experiment",
            HarnessOperation::RequestNetworkAccess { .. } => "request_network_access",
        }
    }
}

#[derive(Debug, Clone)]
pub struct HarnessOutcome {
    pub operation: String,
    pub success: bool,
    pub logs: Vec<String>,
    pub output: Option<Vec<u8>>,
    pub artifacts: Vec<ArtifactRef>,
    pub evidence: Vec<EvidenceRecord>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct HarnessStatus {
    pub initialized: bool,
    pub operations_executed: u64,
    pub denied_operations: u64,
}

/// In-process Harness Core for v0.1.
///
/// It enforces least-privilege policy, path confinement, deadlines, budgets,
/// cancellation and evidence capture. It is not an OS-level sandbox; child
/// processes launched through an explicitly granted ExecuteTest permission
/// inherit the host operating-system environment.
pub struct HarnessCore {
    initialized: AtomicBool,
    operations_executed: AtomicU64,
    denied_operations: AtomicU64,
}

impl Default for HarnessCore {
    fn default() -> Self {
        Self::new()
    }
}

impl HarnessCore {
    pub fn new() -> Self {
        Self {
            initialized: AtomicBool::new(true),
            operations_executed: AtomicU64::new(0),
            denied_operations: AtomicU64::new(0),
        }
    }

    pub fn initialize(&self) -> AiepResult<()> {
        self.initialized.store(true, Ordering::SeqCst);
        Ok(())
    }

    pub fn shutdown(&self) {
        self.initialized.store(false, Ordering::SeqCst);
    }

    pub fn inspect(&self) -> HarnessStatus {
        HarnessStatus {
            initialized: self.initialized.load(Ordering::SeqCst),
            operations_executed: self.operations_executed.load(Ordering::SeqCst),
            denied_operations: self.denied_operations.load(Ordering::SeqCst),
        }
    }

    fn deny(&self, error: AiepError) -> AiepError {
        self.denied_operations.fetch_add(1, Ordering::SeqCst);
        error
    }

    pub fn prepare_workspace(&self, ctx: &HarnessContext) -> AiepResult<Workspace> {
        ctx.validate()?;
        Workspace::create(ctx.task_id, ctx.agent_id)
    }

    fn evidence_for(
        &self,
        ctx: &HarnessContext,
        operation: &str,
        content: &[u8],
        metadata: serde_json::Value,
    ) -> EvidenceRecord {
        let mut record = EvidenceRecord::new(
            format!("harness operation '{operation}' executed"),
            "aiep-harness",
            "execution",
            sha256_hex(content),
            VerificationStatus::Proposed,
        )
        .with_correlation(ctx.correlation_id);
        record.metadata = metadata;
        record
    }

    pub async fn execute_operation(
        &self,
        ctx: &HarnessContext,
        workspace: &Workspace,
        operation: HarnessOperation,
    ) -> AiepResult<HarnessOutcome> {
        if let Err(error) = ctx.validate() {
            return Err(self.deny(error));
        }
        let permission = operation.required_permission();
        if let Err(error) = ctx.require(permission) {
            return Err(self.deny(error));
        }
        let mut tracker = BudgetTracker::new(ctx.resource_budget.clone())?;
        let operation_name = operation.name().to_string();
        let outcome = match operation {
            HarnessOperation::WriteWorkspace {
                relative_path,
                content,
            } => {
                let path = match workspace.write_file(&relative_path, &content) {
                    Ok(path) => path,
                    Err(error) => return Err(self.deny(error)),
                };
                let artifact = ArtifactRef::from_bytes("workspace_file", &relative_path, &content);
                let evidence = self.evidence_for(
                    ctx,
                    &operation_name,
                    &content,
                    serde_json::json!({
                        "relative_path": relative_path,
                        "bytes": content.len(),
                        "sha256": artifact.sha256,
                        "path": path.to_string_lossy(),
                    }),
                );
                HarnessOutcome {
                    operation: operation_name.clone(),
                    success: true,
                    logs: vec![format!(
                        "wrote {} bytes to {}",
                        content.len(),
                        relative_path
                    )],
                    output: None,
                    artifacts: vec![artifact],
                    evidence: vec![evidence],
                }
            }
            HarnessOperation::ReadArtifact { relative_path } => {
                let bytes = match workspace.read_file(&relative_path) {
                    Ok(bytes) => bytes,
                    Err(error) => return Err(self.deny(error)),
                };
                let artifact = ArtifactRef::from_bytes("workspace_file", &relative_path, &bytes);
                let evidence = self.evidence_for(
                    ctx,
                    &operation_name,
                    &bytes,
                    serde_json::json!({
                        "relative_path": relative_path,
                        "bytes": bytes.len(),
                        "sha256": artifact.sha256,
                    }),
                );
                HarnessOutcome {
                    operation: operation_name.clone(),
                    success: true,
                    logs: vec![format!("read {} bytes from {}", bytes.len(), relative_path)],
                    output: Some(bytes),
                    artifacts: vec![artifact],
                    evidence: vec![evidence],
                }
            }
            HarnessOperation::ExecuteTest { program, args } => {
                if std::env::var("AIEP_ALLOW_TRUSTED_LOCAL_EXECUTION")
                    .ok()
                    .as_deref()
                    != Some("1")
                {
                    return Err(self.deny(AiepError::Unauthorized(
                        "unsandboxed host execution is disabled by default".into(),
                    )));
                }
                let timeout_ms = match ctx.deadline {
                    Some(deadline) => {
                        let remaining = (deadline - utc_now()).num_milliseconds();
                        if remaining <= 0 {
                            return Err(self.deny(AiepError::BudgetExceeded(
                                "task deadline has passed".into(),
                            )));
                        }
                        (remaining as u64).min(tracker.remaining_ms()).max(1)
                    }
                    None => tracker.remaining_ms().max(1),
                };
                let mut command = tokio::process::Command::new(&program);
                command.kill_on_drop(true);
                command
                    .args(&args)
                    .current_dir(workspace.path())
                    .stdin(std::process::Stdio::null());
                let future = command.output();
                let output =
                    match tokio::time::timeout(Duration::from_millis(timeout_ms), future).await {
                        Ok(Ok(output)) => output,
                        Ok(Err(error)) => {
                            return Err(self.deny(AiepError::Agent(format!(
                                "failed to execute '{program}': {error}"
                            ))))
                        }
                        Err(_) => {
                            return Err(self.deny(AiepError::BudgetExceeded(format!(
                                "test command timed out after {timeout_ms} ms"
                            ))))
                        }
                    };
                let stdout = String::from_utf8_lossy(&output.stdout).to_string();
                let stderr = String::from_utf8_lossy(&output.stderr).to_string();
                let success = output.status.success();
                let combined = format!("{stdout}\n{stderr}");
                let mut evidence = self.evidence_for(
                    ctx,
                    &operation_name,
                    combined.as_bytes(),
                    serde_json::json!({
                        "program": program,
                        "args": args,
                        "exit_code": output.status.code(),
                        "stdout": stdout,
                        "stderr": stderr,
                    }),
                );
                evidence.verification_status = if success {
                    VerificationStatus::Supported
                } else {
                    VerificationStatus::Refuted
                };
                HarnessOutcome {
                    operation: operation_name.clone(),
                    success,
                    logs: vec![
                        format!("exit_code: {:?}", output.status.code()),
                        format!("stdout: {}", stdout.trim()),
                        format!("stderr: {}", stderr.trim()),
                    ],
                    output: Some(output.stdout),
                    artifacts: Vec::new(),
                    evidence: vec![evidence],
                }
            }
            HarnessOperation::ReadKnowledge { query } => {
                let content = format!("authorized knowledge query: {query}");
                let evidence = self.evidence_for(
                    ctx,
                    &operation_name,
                    content.as_bytes(),
                    serde_json::json!({"query": query}),
                );
                HarnessOutcome {
                    operation: operation_name.clone(),
                    success: true,
                    logs: vec!["knowledge access authorized by harness policy".into()],
                    output: None,
                    artifacts: Vec::new(),
                    evidence: vec![evidence],
                }
            }
            HarnessOperation::WriteExperiment { name, payload } => {
                let artifact =
                    ArtifactRef::from_bytes("experiment_payload", &name, payload.as_bytes());
                let evidence = self.evidence_for(
                    ctx,
                    &operation_name,
                    payload.as_bytes(),
                    serde_json::json!({"name": name, "bytes": payload.len()}),
                );
                HarnessOutcome {
                    operation: operation_name.clone(),
                    success: true,
                    logs: vec![format!("experiment payload '{name}' authorized")],
                    output: None,
                    artifacts: vec![artifact],
                    evidence: vec![evidence],
                }
            }
            HarnessOperation::RequestNetworkAccess { endpoint } => {
                let content = format!("network policy allowed endpoint: {endpoint}");
                let evidence = self.evidence_for(
                    ctx,
                    &operation_name,
                    content.as_bytes(),
                    serde_json::json!({"endpoint": endpoint, "policy": "allowed"}),
                );
                HarnessOutcome {
                    operation: operation_name.clone(),
                    success: true,
                    logs: vec![format!(
                        "network access to '{endpoint}' authorized by policy"
                    )],
                    output: None,
                    artifacts: Vec::new(),
                    evidence: vec![evidence],
                }
            }
        };

        tracker.charge_tokens(1)?;
        tracker.charge_cost(0.0)?;
        tracker.check_elapsed()?;
        self.operations_executed.fetch_add(1, Ordering::SeqCst);
        Ok(outcome)
    }
}

/// Standardized harness contract required by later milestones.
#[async_trait]
pub trait Harness: Send + Sync {
    async fn execute(
        &self,
        context: &HarnessContext,
        workspace: &Workspace,
        operation: HarnessOperation,
    ) -> AiepResult<HarnessOutcome>;
    fn inspect(&self) -> HarnessStatus;
}

#[async_trait]
impl Harness for HarnessCore {
    async fn execute(
        &self,
        context: &HarnessContext,
        workspace: &Workspace,
        operation: HarnessOperation,
    ) -> AiepResult<HarnessOutcome> {
        self.execute_operation(context, workspace, operation).await
    }

    fn inspect(&self) -> HarnessStatus {
        HarnessCore::inspect(self)
    }
}

/// Shared harness handle for runtime and verifier callers.
pub type SharedHarness = Arc<HarnessCore>;

#[cfg(test)]
mod tests {
    use super::*;
    use aiep_core::new_id;

    fn context(permissions: &[Permission]) -> HarnessContext {
        HarnessContext::new(
            new_id(),
            new_id(),
            PermissionSet::new(permissions.iter().copied()),
            ResourceBudget::default(),
        )
    }

    #[test]
    fn permission_narrowing_rejects_escalation() {
        let parent = PermissionSet::new([Permission::ReadArtifact]);
        let allowed = parent
            .narrow(&PermissionSet::new([Permission::ReadArtifact]))
            .unwrap();
        assert!(allowed.contains(Permission::ReadArtifact));
        assert!(parent
            .narrow(&PermissionSet::new([
                Permission::ReadArtifact,
                Permission::RequestNetworkAccess
            ]))
            .is_err());

        let task_id = new_id();
        let agent_id = new_id();
        let mut manager = PermissionManager::new();
        manager.grant(PermissionScope::new(
            task_id,
            agent_id,
            PermissionSet::new([Permission::ReadArtifact]),
        ));
        manager
            .authorize(task_id, agent_id, Permission::ReadArtifact)
            .unwrap();
        assert!(manager
            .authorize(task_id, agent_id, Permission::RequestNetworkAccess)
            .is_err());
        assert!(manager
            .narrow(
                task_id,
                agent_id,
                &PermissionSet::new([Permission::WriteWorkspace])
            )
            .is_err());
        assert!(manager
            .narrow(
                task_id,
                agent_id,
                &PermissionSet::new([Permission::ReadArtifact])
            )
            .is_ok());
        assert_eq!(manager.permissions_for(task_id, agent_id).len(), 1);
    }

    #[tokio::test]
    async fn denied_operations_never_execute_or_create_files() {
        let harness = HarnessCore::new();
        let ctx = context(&[]);
        let workspace = harness.prepare_workspace(&ctx).unwrap();

        let write = harness
            .execute_operation(
                &ctx,
                &workspace,
                HarnessOperation::WriteWorkspace {
                    relative_path: "file.txt".into(),
                    content: b"nope".to_vec(),
                },
            )
            .await;
        assert!(matches!(write, Err(AiepError::Unauthorized(_))));
        assert!(!workspace.path().join("file.txt").exists());

        let network = harness
            .execute_operation(
                &ctx,
                &workspace,
                HarnessOperation::RequestNetworkAccess {
                    endpoint: "https://example.invalid".into(),
                },
            )
            .await;
        assert!(matches!(network, Err(AiepError::Unauthorized(_))));

        let execute = harness
            .execute_operation(
                &ctx,
                &workspace,
                HarnessOperation::ExecuteTest {
                    program: "rustc".into(),
                    args: vec!["--version".into()],
                },
            )
            .await;
        assert!(matches!(execute, Err(AiepError::Unauthorized(_))));
        assert_eq!(harness.inspect().denied_operations, 3);
        assert_eq!(harness.inspect().operations_executed, 0);
    }

    #[tokio::test]
    async fn workspace_write_read_evidence_and_path_confinement() {
        let harness = HarnessCore::new();
        let ctx = context(&[Permission::WriteWorkspace, Permission::ReadArtifact]);
        let workspace = harness.prepare_workspace(&ctx).unwrap();

        let outcome = harness
            .execute_operation(
                &ctx,
                &workspace,
                HarnessOperation::WriteWorkspace {
                    relative_path: "nested/result.txt".into(),
                    content: b"verified-content".to_vec(),
                },
            )
            .await
            .unwrap();
        assert!(outcome.success);
        assert_eq!(outcome.artifacts.len(), 1);
        assert_eq!(outcome.artifacts[0].sha256, sha256_hex(b"verified-content"));
        assert_eq!(outcome.evidence.len(), 1);
        assert_eq!(
            outcome.evidence[0].content_hash,
            sha256_hex(b"verified-content")
        );
        assert_eq!(outcome.evidence[0].correlation_id, Some(ctx.correlation_id));

        let read = harness
            .execute_operation(
                &ctx,
                &workspace,
                HarnessOperation::ReadArtifact {
                    relative_path: "nested/result.txt".into(),
                },
            )
            .await
            .unwrap();
        assert_eq!(read.output.unwrap(), b"verified-content");

        for bad_path in ["../escape.txt", "nested/../../escape.txt", "/absolute.txt"] {
            let result = harness
                .execute_operation(
                    &ctx,
                    &workspace,
                    HarnessOperation::WriteWorkspace {
                        relative_path: bad_path.into(),
                        content: b"x".to_vec(),
                    },
                )
                .await;
            assert!(result.is_err(), "path {bad_path} must be rejected");
        }
        assert!(!workspace
            .path()
            .parent()
            .unwrap()
            .join("escape.txt")
            .exists());
    }

    #[tokio::test]
    async fn budgets_deadline_and_cancellation_are_enforced() {
        let mut tracker = BudgetTracker::new(ResourceBudget {
            max_tokens: 2,
            max_memory_mb: 4,
            max_cost_units: 1.0,
            max_ms: 10_000,
        })
        .unwrap();
        tracker.charge_tokens(2).unwrap();
        assert!(matches!(
            tracker.charge_tokens(1),
            Err(AiepError::BudgetExceeded(_))
        ));
        assert!(matches!(
            tracker.charge_memory_mb(5),
            Err(AiepError::BudgetExceeded(_))
        ));
        assert!(matches!(
            tracker.charge_cost(2.0),
            Err(AiepError::BudgetExceeded(_))
        ));

        let harness = HarnessCore::new();
        let expired = HarnessContext::new(
            new_id(),
            new_id(),
            PermissionSet::new([Permission::ReadKnowledge]),
            ResourceBudget::default(),
        )
        .with_deadline(Utc::now() - chrono::Duration::seconds(1));
        let workspace = Workspace::create(new_id(), new_id()).unwrap();
        let result = harness
            .execute_operation(
                &expired,
                &workspace,
                HarnessOperation::ReadKnowledge {
                    query: "anything".into(),
                },
            )
            .await;
        assert!(matches!(result, Err(AiepError::BudgetExceeded(_))));

        let cancelled_token = CancellationToken::new();
        cancelled_token.cancel();
        let cancelled = context(&[Permission::ReadKnowledge]).with_cancellation(cancelled_token);
        let result = harness
            .execute_operation(
                &cancelled,
                &workspace,
                HarnessOperation::ReadKnowledge {
                    query: "anything".into(),
                },
            )
            .await;
        assert!(matches!(result, Err(AiepError::Unauthorized(_))));
    }

    #[tokio::test]
    async fn execute_test_runs_real_command_only_with_permission() {
        std::env::set_var("AIEP_ALLOW_TRUSTED_LOCAL_EXECUTION", "1");
        let harness = HarnessCore::new();
        let ctx = context(&[Permission::ExecuteTest]);
        let workspace = harness.prepare_workspace(&ctx).unwrap();
        let outcome = harness
            .execute_operation(
                &ctx,
                &workspace,
                HarnessOperation::ExecuteTest {
                    program: "rustc".into(),
                    args: vec!["--version".into()],
                },
            )
            .await
            .unwrap();
        assert!(outcome.success);
        let stdout = String::from_utf8_lossy(outcome.output.as_ref().unwrap()).to_string();
        assert!(stdout.to_lowercase().contains("rustc"));
        assert_eq!(outcome.evidence.len(), 1);
        assert_eq!(
            outcome.evidence[0].verification_status,
            VerificationStatus::Supported
        );
        std::env::remove_var("AIEP_ALLOW_TRUSTED_LOCAL_EXECUTION");
    }

    #[test]
    fn bare_path_safety_helpers() {
        assert!(safe_relative_path("a/b.txt").is_ok());
        assert!(safe_relative_path("./a.txt").is_ok());
        assert!(safe_relative_path("").is_err());
        assert!(safe_relative_path("../a.txt").is_err());
        assert!(safe_relative_path("a/../../b").is_err());
    }
}
