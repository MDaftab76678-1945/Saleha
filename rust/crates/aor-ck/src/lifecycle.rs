//! Agent lifecycle state machine with formal transition invariants.

use crate::contracts::AgentId;
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum AgentLifecycleState {
    Created,
    Initializing,
    Ready,
    Running,
    Waiting,
    Checkpointing,
    Suspended,
    Completed,
    Failed,
    Recovering,
    Terminated,
}

#[derive(Debug, Error, PartialEq, Eq)]
pub enum LifecycleError {
    #[error("Invalid lifecycle transition from {from:?} to {to:?}")]
    InvalidTransition {
        from: AgentLifecycleState,
        to: AgentLifecycleState,
    },
    #[error("Agent {0} not found")]
    AgentNotFound(AgentId),
}

#[derive(Debug, Clone)]
pub struct AgentLifecycleRecord {
    pub agent_id: AgentId,
    pub state: AgentLifecycleState,
    pub transitions: Vec<(AgentLifecycleState, AgentLifecycleState, u64)>,
}

impl AgentLifecycleRecord {
    pub fn new(agent_id: AgentId) -> Self {
        Self {
            agent_id,
            state: AgentLifecycleState::Created,
            transitions: Vec::new(),
        }
    }

    pub fn transition_to(
        &mut self,
        target: AgentLifecycleState,
        timestamp: u64,
    ) -> Result<(), LifecycleError> {
        let valid = match (self.state, target) {
            (AgentLifecycleState::Created, AgentLifecycleState::Initializing) => true,
            (AgentLifecycleState::Initializing, AgentLifecycleState::Ready) => true,
            (AgentLifecycleState::Ready, AgentLifecycleState::Running) => true,
            (AgentLifecycleState::Running, AgentLifecycleState::Waiting) => true,
            (AgentLifecycleState::Running, AgentLifecycleState::Checkpointing) => true,
            (AgentLifecycleState::Running, AgentLifecycleState::Suspended) => true,
            (AgentLifecycleState::Running, AgentLifecycleState::Completed) => true,
            (AgentLifecycleState::Running, AgentLifecycleState::Failed) => true,
            (AgentLifecycleState::Waiting, AgentLifecycleState::Ready) => true,
            (AgentLifecycleState::Waiting, AgentLifecycleState::Running) => true,
            (AgentLifecycleState::Checkpointing, AgentLifecycleState::Running) => true,
            (AgentLifecycleState::Checkpointing, AgentLifecycleState::Ready) => true,
            (AgentLifecycleState::Suspended, AgentLifecycleState::Ready) => true,
            (AgentLifecycleState::Failed, AgentLifecycleState::Recovering) => true,
            (AgentLifecycleState::Recovering, AgentLifecycleState::Ready) => true,
            // Cooperative termination allowed from terminal or idle states
            (AgentLifecycleState::Completed, AgentLifecycleState::Terminated) => true,
            (AgentLifecycleState::Failed, AgentLifecycleState::Terminated) => true,
            (AgentLifecycleState::Suspended, AgentLifecycleState::Terminated) => true,
            (AgentLifecycleState::Ready, AgentLifecycleState::Terminated) => true,
            _ => false,
        };

        if !valid {
            return Err(LifecycleError::InvalidTransition {
                from: self.state,
                to: target,
            });
        }

        self.transitions.push((self.state, target, timestamp));
        self.state = target;
        Ok(())
    }
}
