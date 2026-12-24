//! Shared identifiers, contracts, errors and utility types for AIEP v0.1.

use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use uuid::Uuid;

pub type TaskId = Uuid;
pub type AgentId = Uuid;
pub type EventId = Uuid;
pub type ExperimentId = Uuid;
pub type EvidenceId = Uuid;
pub type CapabilityId = Uuid;
pub type ArtifactId = Uuid;
pub type AttemptId = Uuid;
pub type LeaseId = Uuid;
pub type VerificationId = Uuid;

pub fn new_id() -> Uuid {
    Uuid::new_v4()
}

pub fn utc_now() -> DateTime<Utc> {
    Utc::now()
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    hex::encode(hasher.finalize())
}

#[derive(Debug, thiserror::Error)]
pub enum AiepError {
    #[error("validation error: {0}")]
    Validation(String),
    #[error("not found: {0}")]
    NotFound(String),
    #[error("unauthorized: {0}")]
    Unauthorized(String),
    #[error("invalid state transition: {from} -> {to}")]
    InvalidTransition { from: String, to: String },
    #[error("resource budget exceeded: {0}")]
    BudgetExceeded(String),
    #[error("schema validation failed: {0}")]
    Schema(String),
    #[error("ledger error: {0}")]
    Ledger(String),
    #[error("agent error: {0}")]
    Agent(String),
    #[error("verification error: {0}")]
    Verification(String),
    #[error("experiment error: {0}")]
    Experiment(String),
    #[error("configuration error: {0}")]
    Configuration(String),
    #[error("io error: {0}")]
    Io(String),
}

impl From<std::io::Error> for AiepError {
    fn from(error: std::io::Error) -> Self {
        AiepError::Io(error.to_string())
    }
}

impl AiepError {
    /// Stable machine-readable error class used by the HTTP layer.
    pub fn code(&self) -> &'static str {
        match self {
            AiepError::Validation(_) => "validation_error",
            AiepError::NotFound(_) => "not_found",
            AiepError::Unauthorized(_) => "unauthorized",
            AiepError::InvalidTransition { .. } => "invalid_transition",
            AiepError::BudgetExceeded(_) => "budget_exceeded",
            AiepError::Schema(_) => "schema_error",
            AiepError::Ledger(_) => "ledger_error",
            AiepError::Agent(_) => "agent_error",
            AiepError::Verification(_) => "verification_error",
            AiepError::Experiment(_) => "experiment_error",
            AiepError::Configuration(_) => "configuration_error",
            AiepError::Io(_) => "io_error",
        }
    }
}

pub type AiepResult<T> = Result<T, AiepError>;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum TaskStatus {
    Created,
    Formalized,
    Planned,
    Authorized,
    Scheduled,
    Running,
    Verifying,
    Completed,
    RevisionRequired,
    Failed,
    Suspended,
    RetryPending,
    Cancelled,
}

impl TaskStatus {
    pub fn as_str(&self) -> &'static str {
        match self {
            TaskStatus::Created => "CREATED",
            TaskStatus::Formalized => "FORMALIZED",
            TaskStatus::Planned => "PLANNED",
            TaskStatus::Authorized => "AUTHORIZED",
            TaskStatus::Scheduled => "SCHEDULED",
            TaskStatus::Running => "RUNNING",
            TaskStatus::Verifying => "VERIFYING",
            TaskStatus::Completed => "COMPLETED",
            TaskStatus::RevisionRequired => "REVISION_REQUIRED",
            TaskStatus::Failed => "FAILED",
            TaskStatus::Suspended => "SUSPENDED",
            TaskStatus::RetryPending => "RETRY_PENDING",
            TaskStatus::Cancelled => "CANCELLED",
        }
    }

    pub fn is_terminal(&self) -> bool {
        matches!(self, TaskStatus::Completed | TaskStatus::Cancelled)
    }
}

impl std::fmt::Display for TaskStatus {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(self.as_str())
    }
}

fn default_priority() -> u8 {
    128
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ResourceBudget {
    pub max_ms: u64,
    pub max_memory_mb: u64,
    pub max_tokens: u64,
    pub max_cost_units: f64,
}

impl Default for ResourceBudget {
    fn default() -> Self {
        Self {
            max_ms: 30_000,
            max_memory_mb: 512,
            max_tokens: 4096,
            max_cost_units: 10.0,
        }
    }
}

impl ResourceBudget {
    pub fn validate(&self) -> AiepResult<()> {
        if self.max_ms == 0 {
            return Err(AiepError::Validation(
                "max_ms must be greater than zero".into(),
            ));
        }
        if self.max_memory_mb == 0 {
            return Err(AiepError::Validation(
                "max_memory_mb must be greater than zero".into(),
            ));
        }
        if self.max_tokens == 0 {
            return Err(AiepError::Validation(
                "max_tokens must be greater than zero".into(),
            ));
        }
        if !self.max_cost_units.is_finite() || self.max_cost_units < 0.0 {
            return Err(AiepError::Validation(
                "max_cost_units must be a finite non-negative number".into(),
            ));
        }
        Ok(())
    }

    /// Returns true when this budget does not exceed the supplied ceiling.
    pub fn fits_within(&self, ceiling: &ResourceBudget) -> bool {
        self.max_ms <= ceiling.max_ms
            && self.max_memory_mb <= ceiling.max_memory_mb
            && self.max_tokens <= ceiling.max_tokens
            && self.max_cost_units <= ceiling.max_cost_units
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ArtifactRef {
    pub artifact_id: ArtifactId,
    pub kind: String,
    pub location: String,
    pub sha256: String,
    pub size_bytes: u64,
}

impl ArtifactRef {
    pub fn from_bytes(kind: impl Into<String>, location: impl Into<String>, bytes: &[u8]) -> Self {
        Self {
            artifact_id: new_id(),
            kind: kind.into(),
            location: location.into(),
            sha256: sha256_hex(bytes),
            size_bytes: bytes.len() as u64,
        }
    }

    pub fn validate(&self) -> AiepResult<()> {
        if self.kind.trim().is_empty() {
            return Err(AiepError::Validation(
                "artifact kind must not be empty".into(),
            ));
        }
        if self.location.trim().is_empty() {
            return Err(AiepError::Validation(
                "artifact location must not be empty".into(),
            ));
        }
        if self.sha256.len() != 64 || !self.sha256.chars().all(|c| c.is_ascii_hexdigit()) {
            return Err(AiepError::Validation(
                "artifact sha256 must be a 64-character hex string".into(),
            ));
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Metric {
    pub name: String,
    pub value: f64,
    #[serde(default)]
    pub unit: Option<String>,
}

impl Metric {
    pub fn new(name: impl Into<String>, value: f64, unit: Option<impl Into<String>>) -> Self {
        Self {
            name: name.into(),
            value,
            unit: unit.map(Into::into),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TaskSpec {
    pub id: TaskId,
    pub title: String,
    pub objective: String,
    #[serde(default)]
    pub constraints: Vec<String>,
    #[serde(default)]
    pub dependencies: Vec<TaskId>,
    #[serde(default)]
    pub required_capabilities: Vec<CapabilityId>,
    #[serde(default = "default_priority")]
    pub priority: u8,
    #[serde(default)]
    pub deadline: Option<DateTime<Utc>>,
    #[serde(default)]
    pub resource_budget: ResourceBudget,
}

impl TaskSpec {
    pub fn new(title: impl Into<String>, objective: impl Into<String>) -> Self {
        Self {
            id: new_id(),
            title: title.into(),
            objective: objective.into(),
            constraints: Vec::new(),
            dependencies: Vec::new(),
            required_capabilities: Vec::new(),
            priority: default_priority(),
            deadline: None,
            resource_budget: ResourceBudget::default(),
        }
    }

    pub fn validate(&self) -> AiepResult<()> {
        if self.title.trim().is_empty() {
            return Err(AiepError::Validation("task title must not be empty".into()));
        }
        if self.objective.trim().is_empty() {
            return Err(AiepError::Validation(
                "task objective must not be empty".into(),
            ));
        }
        if self.dependencies.contains(&self.id) {
            return Err(AiepError::Validation("task cannot depend on itself".into()));
        }
        self.resource_budget.validate()
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TaskResult {
    pub task_id: TaskId,
    pub status: TaskStatus,
    #[serde(default)]
    pub output: Option<ArtifactRef>,
    #[serde(default)]
    pub evidence: Vec<EvidenceId>,
    #[serde(default)]
    pub metrics: Vec<Metric>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Authorization {
    pub authorized_by: String,
    pub authorized_at: DateTime<Utc>,
    #[serde(default)]
    pub reason: Option<String>,
}

impl Authorization {
    pub fn new(authorized_by: impl Into<String>) -> Self {
        Self {
            authorized_by: authorized_by.into(),
            authorized_at: utc_now(),
            reason: None,
        }
    }

    pub fn validate(&self) -> AiepResult<()> {
        if self.authorized_by.trim().is_empty() {
            return Err(AiepError::Validation(
                "authorized_by must not be empty".into(),
            ));
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn task_spec_defaults_and_validation() {
        let task = TaskSpec::new("Build kernel", "Create the executable core");
        assert_eq!(task.priority, 128);
        assert!(task.validate().is_ok());

        let mut invalid = task.clone();
        invalid.dependencies.push(invalid.id);
        assert!(matches!(invalid.validate(), Err(AiepError::Validation(_))));

        let mut empty = task.clone();
        empty.objective = "   ".into();
        assert!(empty.validate().is_err());
    }

    #[test]
    fn budget_validation_and_ceiling_check() {
        let budget = ResourceBudget::default();
        assert!(budget.validate().is_ok());
        assert!(budget.fits_within(&budget));

        let larger = ResourceBudget {
            max_ms: budget.max_ms + 1,
            ..budget.clone()
        };
        assert!(!larger.fits_within(&budget));

        let bad_cost = ResourceBudget {
            max_cost_units: f64::NAN,
            ..budget
        };
        assert!(bad_cost.validate().is_err());
    }

    #[test]
    fn artifact_hash_and_status_display() {
        let artifact = ArtifactRef::from_bytes("text", "workspace/out.txt", b"evidence");
        assert_eq!(artifact.size_bytes, 8);
        assert_eq!(artifact.sha256.len(), 64);
        assert!(artifact.validate().is_ok());
        assert_eq!(
            TaskStatus::RevisionRequired.to_string(),
            "REVISION_REQUIRED"
        );
        assert!(TaskStatus::Completed.is_terminal());
        assert!(!TaskStatus::Running.is_terminal());
    }
}
