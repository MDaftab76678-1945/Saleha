//! Versioned event protocol and task state machine for AIEP v0.1.

use aiep_core::{
    new_id, utc_now, AiepError, AiepResult, EventId, EvidenceId, TaskId, TaskSpec, TaskStatus,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use std::str::FromStr;
use uuid::Uuid;

pub const EVENT_SCHEMA_VERSION: u32 = 1;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum EventType {
    #[serde(rename = "task.created")]
    TaskCreated,
    #[serde(rename = "task.formalized")]
    TaskFormalized,
    #[serde(rename = "task.planned")]
    TaskPlanned,
    #[serde(rename = "task.authorized")]
    TaskAuthorized,
    #[serde(rename = "task.scheduled")]
    TaskScheduled,
    #[serde(rename = "task.started")]
    TaskStarted,
    #[serde(rename = "task.waiting")]
    TaskWaiting,
    #[serde(rename = "task.verifying")]
    TaskVerifying,
    #[serde(rename = "task.completed")]
    TaskCompleted,
    #[serde(rename = "task.failed")]
    TaskFailed,
    #[serde(rename = "task.cancelled")]
    TaskCancelled,
    #[serde(rename = "task.revision_required")]
    TaskRevisionRequired,
    #[serde(rename = "task.suspended")]
    TaskSuspended,
    #[serde(rename = "task.retry_pending")]
    TaskRetryPending,

    #[serde(rename = "agent.registered")]
    AgentRegistered,
    #[serde(rename = "agent.initialized")]
    AgentInitialized,
    #[serde(rename = "agent.started")]
    AgentStarted,
    #[serde(rename = "agent.stopped")]
    AgentStopped,
    #[serde(rename = "agent.health_checked")]
    AgentHealthChecked,

    #[serde(rename = "experiment.created")]
    ExperimentCreated,
    #[serde(rename = "experiment.started")]
    ExperimentStarted,
    #[serde(rename = "experiment.completed")]
    ExperimentCompleted,
    #[serde(rename = "experiment.failed")]
    ExperimentFailed,

    #[serde(rename = "verification.started")]
    VerificationStarted,
    #[serde(rename = "verification.passed")]
    VerificationPassed,
    #[serde(rename = "verification.failed")]
    VerificationFailed,

    #[serde(rename = "evolution.proposed")]
    EvolutionProposed,
    #[serde(rename = "evolution.approved")]
    EvolutionApproved,
    #[serde(rename = "evolution.rejected")]
    EvolutionRejected,
}

impl EventType {
    pub fn as_str(&self) -> &'static str {
        match self {
            EventType::TaskCreated => "task.created",
            EventType::TaskFormalized => "task.formalized",
            EventType::TaskPlanned => "task.planned",
            EventType::TaskAuthorized => "task.authorized",
            EventType::TaskScheduled => "task.scheduled",
            EventType::TaskStarted => "task.started",
            EventType::TaskWaiting => "task.waiting",
            EventType::TaskVerifying => "task.verifying",
            EventType::TaskCompleted => "task.completed",
            EventType::TaskFailed => "task.failed",
            EventType::TaskCancelled => "task.cancelled",
            EventType::TaskRevisionRequired => "task.revision_required",
            EventType::TaskSuspended => "task.suspended",
            EventType::TaskRetryPending => "task.retry_pending",
            EventType::AgentRegistered => "agent.registered",
            EventType::AgentInitialized => "agent.initialized",
            EventType::AgentStarted => "agent.started",
            EventType::AgentStopped => "agent.stopped",
            EventType::AgentHealthChecked => "agent.health_checked",
            EventType::ExperimentCreated => "experiment.created",
            EventType::ExperimentStarted => "experiment.started",
            EventType::ExperimentCompleted => "experiment.completed",
            EventType::ExperimentFailed => "experiment.failed",
            EventType::VerificationStarted => "verification.started",
            EventType::VerificationPassed => "verification.passed",
            EventType::VerificationFailed => "verification.failed",
            EventType::EvolutionProposed => "evolution.proposed",
            EventType::EvolutionApproved => "evolution.approved",
            EventType::EvolutionRejected => "evolution.rejected",
        }
    }

    pub fn parse(value: &str) -> AiepResult<Self> {
        Self::from_str(value)
    }
}

impl FromStr for EventType {
    type Err = AiepError;

    fn from_str(value: &str) -> Result<Self, Self::Err> {
        let parsed = match value {
            "task.created" => EventType::TaskCreated,
            "task.formalized" => EventType::TaskFormalized,
            "task.planned" => EventType::TaskPlanned,
            "task.authorized" => EventType::TaskAuthorized,
            "task.scheduled" => EventType::TaskScheduled,
            "task.started" => EventType::TaskStarted,
            "task.waiting" => EventType::TaskWaiting,
            "task.verifying" => EventType::TaskVerifying,
            "task.completed" => EventType::TaskCompleted,
            "task.failed" => EventType::TaskFailed,
            "task.cancelled" => EventType::TaskCancelled,
            "task.revision_required" => EventType::TaskRevisionRequired,
            "task.suspended" => EventType::TaskSuspended,
            "task.retry_pending" => EventType::TaskRetryPending,
            "agent.registered" => EventType::AgentRegistered,
            "agent.initialized" => EventType::AgentInitialized,
            "agent.started" => EventType::AgentStarted,
            "agent.stopped" => EventType::AgentStopped,
            "agent.health_checked" => EventType::AgentHealthChecked,
            "experiment.created" => EventType::ExperimentCreated,
            "experiment.started" => EventType::ExperimentStarted,
            "experiment.completed" => EventType::ExperimentCompleted,
            "experiment.failed" => EventType::ExperimentFailed,
            "verification.started" => EventType::VerificationStarted,
            "verification.passed" => EventType::VerificationPassed,
            "verification.failed" => EventType::VerificationFailed,
            "evolution.proposed" => EventType::EvolutionProposed,
            "evolution.approved" => EventType::EvolutionApproved,
            "evolution.rejected" => EventType::EvolutionRejected,
            other => {
                return Err(AiepError::Validation(format!(
                    "unknown event type '{other}'"
                )))
            }
        };
        Ok(parsed)
    }
}

impl std::fmt::Display for EventType {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter.write_str(self.as_str())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SystemEvent {
    pub id: EventId,
    pub correlation_id: Uuid,
    #[serde(default)]
    pub causation_id: Option<EventId>,
    pub producer_id: String,
    pub event_type: String,
    pub schema_version: u32,
    pub occurred_at: DateTime<Utc>,
    pub payload: serde_json::Value,
    #[serde(default)]
    pub evidence_refs: Vec<EvidenceId>,
}

impl SystemEvent {
    pub fn new(
        event_type: EventType,
        producer_id: impl Into<String>,
        correlation_id: Uuid,
        payload: serde_json::Value,
    ) -> Self {
        Self {
            id: new_id(),
            correlation_id,
            causation_id: None,
            producer_id: producer_id.into(),
            event_type: event_type.as_str().to_string(),
            schema_version: EVENT_SCHEMA_VERSION,
            occurred_at: utc_now(),
            payload,
            evidence_refs: Vec::new(),
        }
    }

    pub fn with_causation(mut self, causation_id: EventId) -> Self {
        self.causation_id = Some(causation_id);
        self
    }

    pub fn with_evidence(mut self, evidence_refs: Vec<EvidenceId>) -> Self {
        self.evidence_refs = evidence_refs;
        self
    }

    pub fn event_type(&self) -> AiepResult<EventType> {
        EventType::parse(&self.event_type)
    }

    pub fn validate(&self) -> AiepResult<()> {
        if self.producer_id.trim().is_empty() {
            return Err(AiepError::Validation(
                "event producer_id must not be empty".into(),
            ));
        }
        if self.schema_version != EVENT_SCHEMA_VERSION {
            return Err(AiepError::Validation(format!(
                "unsupported event schema_version {}; expected {}",
                self.schema_version, EVENT_SCHEMA_VERSION
            )));
        }
        EventType::parse(&self.event_type)?;
        if !self.payload.is_object() {
            return Err(AiepError::Validation(
                "event payload must be a JSON object".into(),
            ));
        }
        if self.occurred_at.timestamp() < 0 {
            return Err(AiepError::Validation(
                "event occurred_at must not be before the Unix epoch".into(),
            ));
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct TaskTransition {
    pub task_id: TaskId,
    pub from: TaskStatus,
    pub to: TaskStatus,
}

/// Allowed state transitions for the task lifecycle.
pub fn allowed_transitions(from: TaskStatus) -> &'static [TaskStatus] {
    match from {
        TaskStatus::Created => &[TaskStatus::Formalized, TaskStatus::Cancelled],
        TaskStatus::Formalized => &[TaskStatus::Planned, TaskStatus::Cancelled],
        TaskStatus::Planned => &[TaskStatus::Authorized, TaskStatus::Cancelled],
        TaskStatus::Authorized => &[TaskStatus::Scheduled, TaskStatus::Cancelled],
        TaskStatus::Scheduled => &[TaskStatus::Running, TaskStatus::Cancelled],
        TaskStatus::Running => &[
            TaskStatus::Verifying,
            TaskStatus::Failed,
            TaskStatus::Suspended,
            TaskStatus::Cancelled,
        ],
        TaskStatus::Verifying => &[
            TaskStatus::Completed,
            TaskStatus::RevisionRequired,
            TaskStatus::Failed,
            TaskStatus::Suspended,
        ],
        TaskStatus::RevisionRequired => &[TaskStatus::Planned, TaskStatus::Cancelled],
        TaskStatus::Failed => &[TaskStatus::RetryPending, TaskStatus::Cancelled],
        TaskStatus::RetryPending => &[TaskStatus::Scheduled, TaskStatus::Cancelled],
        TaskStatus::Suspended => &[TaskStatus::Scheduled, TaskStatus::Cancelled],
        TaskStatus::Completed => &[],
        TaskStatus::Cancelled => &[],
    }
}

pub fn can_transition(from: TaskStatus, to: TaskStatus) -> bool {
    allowed_transitions(from).contains(&to)
}

pub fn transition(from: TaskStatus, to: TaskStatus) -> AiepResult<TaskStatus> {
    if can_transition(from, to) {
        Ok(to)
    } else {
        Err(AiepError::InvalidTransition {
            from: from.as_str().to_string(),
            to: to.as_str().to_string(),
        })
    }
}

pub fn event_type_for_transition(to: TaskStatus) -> EventType {
    match to {
        TaskStatus::Created => EventType::TaskCreated,
        TaskStatus::Formalized => EventType::TaskFormalized,
        TaskStatus::Planned => EventType::TaskPlanned,
        TaskStatus::Authorized => EventType::TaskAuthorized,
        TaskStatus::Scheduled => EventType::TaskScheduled,
        TaskStatus::Running => EventType::TaskStarted,
        TaskStatus::Verifying => EventType::TaskVerifying,
        TaskStatus::Completed => EventType::TaskCompleted,
        TaskStatus::RevisionRequired => EventType::TaskRevisionRequired,
        TaskStatus::Failed => EventType::TaskFailed,
        TaskStatus::Suspended => EventType::TaskSuspended,
        TaskStatus::RetryPending => EventType::TaskRetryPending,
        TaskStatus::Cancelled => EventType::TaskCancelled,
    }
}

/// Small state machine helper that enforces the legal lifecycle.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct TaskStateMachine {
    current: TaskStatus,
    history: Vec<TaskStatus>,
}

impl TaskStateMachine {
    pub fn new(initial: TaskStatus) -> Self {
        Self {
            current: initial,
            history: vec![initial],
        }
    }

    pub fn current(&self) -> TaskStatus {
        self.current
    }

    pub fn history(&self) -> &[TaskStatus] {
        &self.history
    }

    pub fn transition_to(&mut self, next: TaskStatus) -> AiepResult<TaskStatus> {
        self.current = transition(self.current, next)?;
        self.history.push(self.current);
        Ok(self.current)
    }
}

impl Default for TaskStateMachine {
    fn default() -> Self {
        Self::new(TaskStatus::Created)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TaskCreatedPayload {
    pub task: TaskSpec,
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn event_type_roundtrips_and_rejects_unknown() {
        let event_type = EventType::TaskAuthorized;
        assert_eq!(event_type.as_str(), "task.authorized");
        assert_eq!(EventType::parse("task.authorized").unwrap(), event_type);
        assert_eq!(event_type.to_string(), "task.authorized");
        assert_eq!(
            EventType::parse("agent.health_checked").unwrap(),
            EventType::AgentHealthChecked
        );
        assert_eq!(
            EventType::AgentHealthChecked.as_str(),
            "agent.health_checked"
        );
        assert!(EventType::parse("task.teleported").is_err());
    }

    #[test]
    fn system_event_validation_checks_schema_and_payload() {
        let event = SystemEvent::new(
            EventType::TaskCreated,
            "test-producer",
            new_id(),
            json!({"task_id": new_id()}),
        );
        assert!(event.validate().is_ok());

        let mut bad_schema = event.clone();
        bad_schema.schema_version = 99;
        assert!(bad_schema.validate().is_err());

        let mut bad_payload = event.clone();
        bad_payload.payload = json!("not-an-object");
        assert!(bad_payload.validate().is_err());

        let mut bad_type = event;
        bad_type.event_type = "task.unknown".into();
        assert!(bad_type.validate().is_err());
    }

    #[test]
    fn state_machine_enforces_lifecycle_and_terminals() {
        let mut machine = TaskStateMachine::default();
        assert!(machine.transition_to(TaskStatus::Running).is_err());
        machine.transition_to(TaskStatus::Formalized).unwrap();
        machine.transition_to(TaskStatus::Planned).unwrap();
        machine.transition_to(TaskStatus::Authorized).unwrap();
        machine.transition_to(TaskStatus::Scheduled).unwrap();
        machine.transition_to(TaskStatus::Running).unwrap();
        machine.transition_to(TaskStatus::Verifying).unwrap();
        machine.transition_to(TaskStatus::Completed).unwrap();
        assert_eq!(machine.history().len(), 8);
        assert!(machine.transition_to(TaskStatus::Running).is_err());

        let cancelled = transition(TaskStatus::Formalized, TaskStatus::Cancelled).unwrap();
        assert_eq!(cancelled, TaskStatus::Cancelled);
        assert!(!can_transition(TaskStatus::Completed, TaskStatus::Failed));
        assert!(!can_transition(TaskStatus::Created, TaskStatus::Scheduled));
    }

    #[test]
    fn recovery_transitions_match_spec() {
        assert!(can_transition(TaskStatus::Failed, TaskStatus::RetryPending));
        assert!(can_transition(
            TaskStatus::RetryPending,
            TaskStatus::Scheduled
        ));
        assert!(can_transition(TaskStatus::Suspended, TaskStatus::Scheduled));
        assert!(can_transition(
            TaskStatus::RevisionRequired,
            TaskStatus::Planned
        ));
    }
}
