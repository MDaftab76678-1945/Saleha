//! Canonical data contracts for AOR-CK (Agent Operating Runtime & Cognitive Kernel).
//! Model-independent, event-driven, fault-tolerant runtime contracts.

use serde::{Deserialize, Serialize};

pub type AgentId = String;
pub type TaskId = String;
pub type ActionId = String;
pub type EventId = String;
pub type EntityId = String;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Capability {
    ReadMemory,
    WriteWorkingMemory,
    ReadArtifact,
    CreateTask,
    ExecuteModel,
    ExecuteSandboxedCode,
    NetworkAccess,
    ModifyPersistentKnowledge,
    ModifyArchitecture,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum RiskLevel {
    Low,
    Medium,
    High,
    Critical,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum PolicyDecision {
    Allow,
    AllowWithLimits { limits: Vec<String> },
    SandboxRequired,
    HumanApprovalRequired,
    Deny { reason: String },
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ResourceLimits {
    pub max_memory_mb: u64,
    pub max_cpu_time_ms: u64,
    pub max_tokens: u64,
}

impl Default for ResourceLimits {
    fn default() -> Self {
        Self {
            max_memory_mb: 1024,
            max_cpu_time_ms: 10_000,
            max_tokens: 4096,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RetryPolicy {
    pub max_retries: u32,
    pub initial_delay_ms: u64,
    pub backoff_multiplier: u32,
}

impl Default for RetryPolicy {
    fn default() -> Self {
        Self {
            max_retries: 3,
            initial_delay_ms: 100,
            backoff_multiplier: 2,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AgentSpec {
    pub agent_id: AgentId,
    pub model: String,
    pub role: String,
    pub capabilities: Vec<Capability>,
    pub resource_limits: ResourceLimits,
    pub retry_policy: RetryPolicy,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TaskSpec {
    pub task_id: TaskId,
    pub objective: String,
    pub priority: i32,
    pub dependencies: Vec<TaskId>,
    pub required_capabilities: Vec<Capability>,
    pub budget: u64,
    pub deadline: Option<u64>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ActionSpec {
    pub action_id: ActionId,
    pub agent_id: AgentId,
    pub task_id: TaskId,
    pub operation: String,
    pub required_permissions: Vec<Capability>,
    pub idempotency_key: String,
    pub risk_level: RiskLevel,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct EventEnvelope {
    pub event_id: EventId,
    pub event_type: String,
    pub source: EntityId,
    pub correlation_id: String,
    pub causation_id: Option<String>,
    pub state_version: u64,
    pub payload_ref: String,
    pub timestamp: u64,
    pub schema_version: u32,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct StateUpdate {
    pub entity_id: EntityId,
    pub expected_version: u64,
    pub new_value: serde_json::Value,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct EvidenceRecord {
    pub evidence_id: String,
    pub claim: String,
    pub source: String,
    pub provenance: String,
    pub confidence: f64,
    pub uncertainty: f64,
    pub status: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CheckpointManifest {
    pub runtime_version: String,
    pub schema_version: u32,
    pub state_version: u64,
    pub journal_offset: usize,
    pub active_agents: Vec<AgentId>,
    pub pending_tasks: Vec<TaskId>,
    pub integrity_hash: String,
    pub timestamp: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum TransactionState {
    Proposed,
    Authorized,
    Prepared,
    Executing,
    Verified,
    Committed,
    Aborted,
    Compensating,
    RecoveryRequired,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TransactionRecord {
    pub tx_id: String,
    pub action_id: ActionId,
    pub state: TransactionState,
    pub compensation_action: Option<String>,
    pub updated_at: u64,
}
