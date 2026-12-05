//! AOR-CK: Agent Operating Runtime & Cognitive Kernel v0.5.
//! Sovereign, model-independent, event-driven, fault-tolerant runtime.

pub mod checkpoint;
pub mod contracts;
pub mod event_bus;
pub mod lifecycle;
pub mod model_adapter;
pub mod permissions;
pub mod scheduler;
pub mod state_store;
pub mod transaction;

pub use checkpoint::CheckpointManager;
pub use contracts::*;
pub use event_bus::EventJournal;
pub use lifecycle::{AgentLifecycleRecord, AgentLifecycleState};
pub use model_adapter::{ModelAdapter, ModelToolGate};
pub use permissions::PermissionKernel;
pub use scheduler::{DependencyScheduler, TaskLease};
pub use state_store::VersionedStateStore;
pub use transaction::CognitiveTransactionEngine;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_lifecycle_valid_and_invalid_transitions() {
        let mut rec = AgentLifecycleRecord::new("agent-1".to_string());
        assert_eq!(rec.state, AgentLifecycleState::Created);

        // Created -> Initializing -> Ready -> Running
        assert!(rec.transition_to(AgentLifecycleState::Initializing, 100).is_ok());
        assert!(rec.transition_to(AgentLifecycleState::Ready, 200).is_ok());
        assert!(rec.transition_to(AgentLifecycleState::Running, 300).is_ok());

        // Invalid: Running cannot transition directly to Created or Initializing
        assert!(rec.transition_to(AgentLifecycleState::Initializing, 400).is_err());

        // Running -> Completed -> Terminated
        assert!(rec.transition_to(AgentLifecycleState::Completed, 500).is_ok());
        assert!(rec.transition_to(AgentLifecycleState::Terminated, 600).is_ok());
    }

    #[test]
    fn test_permission_kernel_default_deny_and_privilege_escalation() {
        let mut kernel = PermissionKernel::new();
        let agent = AgentSpec {
            agent_id: "coder-1".to_string(),
            model: "qwen2.5-coder:3b".to_string(),
            role: "coder".to_string(),
            capabilities: vec![Capability::ReadMemory, Capability::ExecuteSandboxedCode],
            resource_limits: ResourceLimits::default(),
            retry_policy: RetryPolicy::default(),
        };
        kernel.register_agent(agent);

        // Action needing NetworkAccess (which coder lacks) -> Denied
        let net_action = ActionSpec {
            action_id: "act-1".to_string(),
            agent_id: "coder-1".to_string(),
            task_id: "task-1".to_string(),
            operation: "fetch_api".to_string(),
            required_permissions: vec![Capability::NetworkAccess],
            idempotency_key: "idemp-1".to_string(),
            risk_level: RiskLevel::Low,
        };
        assert_eq!(
            kernel.authorize(&"coder-1".to_string(), &net_action),
            PolicyDecision::Deny {
                reason: "Principal lacks required capability: NetworkAccess".to_string()
            }
        );

        // Privilege escalation attempt (Invariant I-05) -> Denied
        let escalate_action = ActionSpec {
            action_id: "act-2".to_string(),
            agent_id: "coder-1".to_string(),
            task_id: "task-1".to_string(),
            operation: "grant_capability".to_string(),
            required_permissions: vec![],
            idempotency_key: "idemp-2".to_string(),
            risk_level: RiskLevel::Critical,
        };
        match kernel.authorize(&"coder-1".to_string(), &escalate_action) {
            PolicyDecision::Deny { reason } => {
                assert!(reason.contains("Invariant I-05 violation"));
            }
            other => panic!("Expected Deny, got {:?}", other),
        }

        // Sandboxed code execution -> SandboxRequired
        let code_action = ActionSpec {
            action_id: "act-3".to_string(),
            agent_id: "coder-1".to_string(),
            task_id: "task-1".to_string(),
            operation: "run_test".to_string(),
            required_permissions: vec![Capability::ExecuteSandboxedCode],
            idempotency_key: "idemp-3".to_string(),
            risk_level: RiskLevel::Medium,
        };
        assert_eq!(
            kernel.authorize(&"coder-1".to_string(), &code_action),
            PolicyDecision::SandboxRequired
        );
    }

    #[test]
    fn test_dependency_scheduler_cycle_detection() {
        let mut scheduler = DependencyScheduler::new();

        let t1 = TaskSpec {
            task_id: "task-1".to_string(),
            objective: "base".to_string(),
            priority: 1,
            dependencies: vec![],
            required_capabilities: vec![],
            budget: 100,
            deadline: None,
        };
        let t2 = TaskSpec {
            task_id: "task-2".to_string(),
            objective: "middle".to_string(),
            priority: 2,
            dependencies: vec!["task-1".to_string()],
            required_capabilities: vec![],
            budget: 100,
            deadline: None,
        };
        assert!(scheduler.submit_task(t1).is_ok());
        assert!(scheduler.submit_task(t2).is_ok());

        // Cycle: t3 depends on t2, and attempts to create cycle back
        let t3_cyclic = TaskSpec {
            task_id: "task-1".to_string(), // re-submitting task-1 depending on task-2
            objective: "cycle".to_string(),
            priority: 3,
            dependencies: vec!["task-2".to_string()],
            required_capabilities: vec![],
            budget: 100,
            deadline: None,
        };
        assert!(scheduler.submit_task(t3_cyclic).is_err());
    }

    #[test]
    fn test_dependency_scheduler_eligibility_and_fencing_leases() {
        let mut scheduler = DependencyScheduler::new();
        let t1 = TaskSpec {
            task_id: "t1".to_string(),
            objective: "prep".to_string(),
            priority: 1,
            dependencies: vec![],
            required_capabilities: vec![Capability::ReadMemory],
            budget: 50,
            deadline: None,
        };
        scheduler.submit_task(t1).unwrap();

        // Eligible when capabilities and budget match
        assert!(scheduler.is_eligible(&"t1".to_string(), &[Capability::ReadMemory], 100));
        // Ineligible if budget too small
        assert!(!scheduler.is_eligible(&"t1".to_string(), &[Capability::ReadMemory], 20));

        // Claim lease
        let lease1 = scheduler.claim_task_lease(&"t1".to_string(), "worker-A", 1000, 100).unwrap();
        assert_eq!(lease1.fencing_token, 1);

        // Cannot claim already leased task
        assert!(scheduler.claim_task_lease(&"t1".to_string(), "worker-B", 1000, 200).is_err());

        // Stale fencing token rejected
        assert!(scheduler.complete_task_with_lease(&"t1".to_string(), 999, 300).is_err());

        // Valid completion
        assert!(scheduler.complete_task_with_lease(&"t1".to_string(), 1, 300).is_ok());
        assert!(scheduler.is_completed(&"t1".to_string()));
    }

    #[test]
    fn test_event_journal_idempotency_and_replay() {
        let mut journal = EventJournal::new();
        let ev1 = EventEnvelope {
            event_id: "ev-100".to_string(),
            event_type: "StateTransition".to_string(),
            source: "kernel".to_string(),
            correlation_id: "c-1".to_string(),
            causation_id: None,
            state_version: 1,
            payload_ref: "hash://123".to_string(),
            timestamp: 1000,
            schema_version: 1,
        };

        let offset = journal.append(ev1.clone()).unwrap();
        assert_eq!(offset, 0);

        // Duplicate event rejected
        assert!(journal.append(ev1).is_err());

        // Replay from offset
        let replayed = journal.replay_from(0);
        assert_eq!(replayed.len(), 1);
        assert_eq!(replayed[0].event_id, "ev-100");
    }

    #[test]
    fn test_state_store_optimistic_concurrency_cas() {
        let mut store = VersionedStateStore::new();

        // Initial create: expected version 0 -> next version 1
        let upd1 = StateUpdate {
            entity_id: "agent_cfg".to_string(),
            expected_version: 0,
            new_value: serde_json::json!({"concurrency": 4}),
        };
        let v1 = store.apply_update(upd1).unwrap();
        assert_eq!(v1, 1);

        // Conflicting update with stale expected_version 0 -> VersionConflict
        let upd_stale = StateUpdate {
            entity_id: "agent_cfg".to_string(),
            expected_version: 0,
            new_value: serde_json::json!({"concurrency": 8}),
        };
        assert!(store.apply_update(upd_stale).is_err());

        // Valid update with expected version 1 -> next version 2
        let upd2 = StateUpdate {
            entity_id: "agent_cfg".to_string(),
            expected_version: 1,
            new_value: serde_json::json!({"concurrency": 8}),
        };
        let v2 = store.apply_update(upd2).unwrap();
        assert_eq!(v2, 2);
    }

    #[test]
    fn test_cognitive_transaction_lifecycle_and_unverified_refusal() {
        let mut tx_engine = CognitiveTransactionEngine::new();
        let tx_id = "tx-1".to_string();

        tx_engine.propose(tx_id.clone(), "act-1".to_string(), Some("rollback_patch".to_string()), 100);
        assert_eq!(tx_engine.get_state(&tx_id), Some(TransactionState::Proposed));

        tx_engine.authorize(&tx_id, 200).unwrap();
        assert_eq!(tx_engine.get_state(&tx_id), Some(TransactionState::Authorized));

        tx_engine.prepare(&tx_id, 300).unwrap();
        tx_engine.execute(&tx_id, 400).unwrap();

        // Cannot commit directly from Executing without verification (Invariant I-02)
        assert!(tx_engine.commit(&tx_id, 500).is_err());

        // Verify result passes
        tx_engine.verify_result(&tx_id, true, 600).unwrap();
        assert_eq!(tx_engine.get_state(&tx_id), Some(TransactionState::Verified));

        // Commit succeeds
        tx_engine.commit(&tx_id, 700).unwrap();
        assert_eq!(tx_engine.get_state(&tx_id), Some(TransactionState::Committed));
    }

    #[test]
    fn test_checkpoint_integrity_sha256_verification() {
        let manifest = CheckpointManager::create_checkpoint(
            "0.5.0",
            1,
            42,
            100,
            vec!["agent-1".to_string()],
            vec!["task-1".to_string()],
            1_700_000_000,
        );

        // Verification of intact manifest passes
        assert!(CheckpointManager::verify_checkpoint(&manifest).is_ok());

        // Tampered manifest rejected
        let mut tampered = manifest;
        tampered.state_version = 43; // Tampered without updating integrity_hash
        assert!(CheckpointManager::verify_checkpoint(&tampered).is_err());
    }
}
