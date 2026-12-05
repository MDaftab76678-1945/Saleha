//! Versioned state store with optimistic concurrency control (CAS).
//! Invariant I-02: Zero unverified persistent overwrites.

use crate::contracts::{EntityId, StateUpdate};
use std::collections::HashMap;
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum StateStoreError {
    #[error("Optimistic concurrency conflict on entity {entity_id}: expected version {expected}, actual {actual}")]
    VersionConflict {
        entity_id: EntityId,
        expected: u64,
        actual: u64,
    },
}

#[derive(Debug, Clone)]
pub struct VersionedRecord {
    pub version: u64,
    pub value: serde_json::Value,
}

pub struct VersionedStateStore {
    records: HashMap<EntityId, VersionedRecord>,
}

impl VersionedStateStore {
    pub fn new() -> Self {
        Self {
            records: HashMap::new(),
        }
    }

    pub fn get(&self, entity_id: &EntityId) -> Option<&VersionedRecord> {
        self.records.get(entity_id)
    }

    pub fn apply_update(&mut self, update: StateUpdate) -> Result<u64, StateStoreError> {
        let current_version = self.records.get(&update.entity_id).map(|r| r.version).unwrap_or(0);

        if current_version != update.expected_version {
            return Err(StateStoreError::VersionConflict {
                entity_id: update.entity_id,
                expected: update.expected_version,
                actual: current_version,
            });
        }

        let next_version = current_version + 1;
        self.records.insert(
            update.entity_id,
            VersionedRecord {
                version: next_version,
                value: update.new_value,
            },
        );

        Ok(next_version)
    }
}
