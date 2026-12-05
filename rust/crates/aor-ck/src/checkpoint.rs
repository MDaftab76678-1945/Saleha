//! Checkpoint integrity and recovery manager with SHA-256 verification.

use crate::contracts::{AgentId, CheckpointManifest, TaskId};
use sha2::{Digest, Sha256};
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum CheckpointError {
    #[error("Checkpoint integrity hash mismatch: expected {expected}, computed {computed}")]
    IntegrityTampered { expected: String, computed: String },
}

pub struct CheckpointManager;

impl CheckpointManager {
    pub fn compute_hash(
        runtime_version: &str,
        schema_version: u32,
        state_version: u64,
        journal_offset: usize,
        active_agents: &[AgentId],
        pending_tasks: &[TaskId],
        timestamp: u64,
    ) -> String {
        let payload = format!(
            "{}:{}:{}:{}:{}:{}:{}",
            runtime_version,
            schema_version,
            state_version,
            journal_offset,
            active_agents.join(","),
            pending_tasks.join(","),
            timestamp
        );
        let mut hasher = Sha256::new();
        hasher.update(payload.as_bytes());
        format!("{:x}", hasher.finalize())
    }

    pub fn create_checkpoint(
        runtime_version: &str,
        schema_version: u32,
        state_version: u64,
        journal_offset: usize,
        active_agents: Vec<AgentId>,
        pending_tasks: Vec<TaskId>,
        timestamp: u64,
    ) -> CheckpointManifest {
        let integrity_hash = Self::compute_hash(
            runtime_version,
            schema_version,
            state_version,
            journal_offset,
            &active_agents,
            &pending_tasks,
            timestamp,
        );

        CheckpointManifest {
            runtime_version: runtime_version.to_string(),
            schema_version,
            state_version,
            journal_offset,
            active_agents,
            pending_tasks,
            integrity_hash,
            timestamp,
        }
    }

    pub fn verify_checkpoint(manifest: &CheckpointManifest) -> Result<(), CheckpointError> {
        let computed = Self::compute_hash(
            &manifest.runtime_version,
            manifest.schema_version,
            manifest.state_version,
            manifest.journal_offset,
            &manifest.active_agents,
            &manifest.pending_tasks,
            manifest.timestamp,
        );

        if computed != manifest.integrity_hash {
            return Err(CheckpointError::IntegrityTampered {
                expected: manifest.integrity_hash.clone(),
                computed,
            });
        }
        Ok(())
    }
}
