//! Model execution adapter interface with capability-governed tool gating.

use crate::contracts::{ActionSpec, PolicyDecision};
use crate::permissions::PermissionKernel;
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum ModelExecutionError {
    #[error("Tool call rejected: {0}")]
    UnauthorizedToolCall(String),
    #[error("Model execution timeout after {0} ms")]
    Timeout(u64),
    #[error("Resource limit exceeded: {0}")]
    ResourceExceeded(String),
}

pub trait ModelAdapter: Send + Sync {
    fn model_name(&self) -> &str;
    fn chat(&self, prompt: &str, timeout_ms: u64) -> Result<String, ModelExecutionError>;
}

pub struct ModelToolGate;

impl ModelToolGate {
    pub fn verify_tool_invocation(
        kernel: &PermissionKernel,
        action: &ActionSpec,
    ) -> Result<(), ModelExecutionError> {
        let decision = kernel.authorize(&action.agent_id, action);
        match decision {
            PolicyDecision::Allow | PolicyDecision::SandboxRequired => Ok(()),
            PolicyDecision::AllowWithLimits { .. } => Ok(()),
            PolicyDecision::HumanApprovalRequired => {
                Err(ModelExecutionError::UnauthorizedToolCall(
                    "Action requires explicit human approval before execution".to_string(),
                ))
            }
            PolicyDecision::Deny { reason } => {
                Err(ModelExecutionError::UnauthorizedToolCall(reason))
            }
        }
    }
}
