//! Cognitive 2-Phase Transaction Engine with Compensation Hooks.
//! Invariant I-04: Every critical state change must have a verifiable commit or compensation plan.

use crate::contracts::{ActionId, TransactionRecord, TransactionState};
use std::collections::HashMap;
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum TransactionError {
    #[error("Transaction {0} not found")]
    NotFound(String),
    #[error("Invalid transaction state transition from {from:?} to {to:?}")]
    InvalidTransition {
        from: TransactionState,
        to: TransactionState,
    },
    #[error("Verification failed: transaction {0} cannot commit without verified evidence")]
    UnverifiedCommitRefused(String),
}

pub struct CognitiveTransactionEngine {
    transactions: HashMap<String, TransactionRecord>,
}

impl CognitiveTransactionEngine {
    pub fn new() -> Self {
        Self {
            transactions: HashMap::new(),
        }
    }

    pub fn propose(
        &mut self,
        tx_id: String,
        action_id: ActionId,
        compensation_action: Option<String>,
        timestamp: u64,
    ) -> TransactionRecord {
        let record = TransactionRecord {
            tx_id: tx_id.clone(),
            action_id,
            state: TransactionState::Proposed,
            compensation_action,
            updated_at: timestamp,
        };
        self.transactions.insert(tx_id, record.clone());
        record
    }

    pub fn authorize(&mut self, tx_id: &str, timestamp: u64) -> Result<(), TransactionError> {
        let tx = self
            .transactions
            .get_mut(tx_id)
            .ok_or_else(|| TransactionError::NotFound(tx_id.to_string()))?;

        if tx.state != TransactionState::Proposed {
            return Err(TransactionError::InvalidTransition {
                from: tx.state,
                to: TransactionState::Authorized,
            });
        }
        tx.state = TransactionState::Authorized;
        tx.updated_at = timestamp;
        Ok(())
    }

    pub fn prepare(&mut self, tx_id: &str, timestamp: u64) -> Result<(), TransactionError> {
        let tx = self
            .transactions
            .get_mut(tx_id)
            .ok_or_else(|| TransactionError::NotFound(tx_id.to_string()))?;

        if tx.state != TransactionState::Authorized {
            return Err(TransactionError::InvalidTransition {
                from: tx.state,
                to: TransactionState::Prepared,
            });
        }
        tx.state = TransactionState::Prepared;
        tx.updated_at = timestamp;
        Ok(())
    }

    pub fn execute(&mut self, tx_id: &str, timestamp: u64) -> Result<(), TransactionError> {
        let tx = self
            .transactions
            .get_mut(tx_id)
            .ok_or_else(|| TransactionError::NotFound(tx_id.to_string()))?;

        if tx.state != TransactionState::Prepared {
            return Err(TransactionError::InvalidTransition {
                from: tx.state,
                to: TransactionState::Executing,
            });
        }
        tx.state = TransactionState::Executing;
        tx.updated_at = timestamp;
        Ok(())
    }

    pub fn verify_result(&mut self, tx_id: &str, verified_success: bool, timestamp: u64) -> Result<(), TransactionError> {
        let tx = self
            .transactions
            .get_mut(tx_id)
            .ok_or_else(|| TransactionError::NotFound(tx_id.to_string()))?;

        if tx.state != TransactionState::Executing {
            return Err(TransactionError::InvalidTransition {
                from: tx.state,
                to: TransactionState::Verified,
            });
        }

        if verified_success {
            tx.state = TransactionState::Verified;
        } else {
            // Failure triggers compensation or abort
            tx.state = if tx.compensation_action.is_some() {
                TransactionState::Compensating
            } else {
                TransactionState::Aborted
            };
        }
        tx.updated_at = timestamp;
        Ok(())
    }

    pub fn commit(&mut self, tx_id: &str, timestamp: u64) -> Result<(), TransactionError> {
        let tx = self
            .transactions
            .get_mut(tx_id)
            .ok_or_else(|| TransactionError::NotFound(tx_id.to_string()))?;

        if tx.state != TransactionState::Verified {
            return Err(TransactionError::UnverifiedCommitRefused(tx_id.to_string()));
        }

        tx.state = TransactionState::Committed;
        tx.updated_at = timestamp;
        Ok(())
    }

    pub fn get_state(&self, tx_id: &str) -> Option<TransactionState> {
        self.transactions.get(tx_id).map(|t| t.state)
    }
}
