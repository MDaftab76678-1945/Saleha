use aiep_core::{
    new_id, sha256_hex, utc_now, AiepError, ArtifactRef, Authorization, CapabilityId, Metric,
    ResourceBudget, TaskSpec, TaskStatus,
};
use aiep_harness::{HarnessCore, HarnessOperation, Permission, PermissionSet};
use aiep_ledger::{AuditLedger, EventLedger, EvidenceLedger, InMemoryLedger, VerificationStatus};
use aiep_runtime::{
    score_assignment, Agent, AgentContext, AgentDescriptor, AgentHealth, AgentOutput, AgentState,
    AttemptStatus, Runtime, SchedulerWeights,
};
use aiep_verifier::{
    CommandCheck, IndependentVerifier, SecurityPolicy, VerificationReport, VerificationSpec,
};
use async_trait::async_trait;
use chrono::Duration as ChronoDuration;
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::Arc;
use std::time::Duration;

struct WorkspaceAgent {
    descriptor: AgentDescriptor,
    fail_remaining: AtomicU32,
    always_fail: bool,
    pause_remaining: AtomicU32,
    write_file: bool,
}

impl WorkspaceAgent {
    fn new(capabilities: Vec<CapabilityId>) -> Self {
        let mut descriptor =
            AgentDescriptor::new("workspace-agent", "1.0.0", ResourceBudget::default())
                .with_description("writes a JSON result into an isolated workspace");
        descriptor.capabilities = capabilities;
        Self {
            descriptor,
            fail_remaining: AtomicU32::new(0),
            always_fail: false,
            pause_remaining: AtomicU32::new(0),
            write_file: true,
        }
    }

    fn fail_first(capabilities: Vec<CapabilityId>, failures: u32) -> Self {
        let mut agent = Self::new(capabilities);
        agent.fail_remaining = AtomicU32::new(failures);
        agent
    }

    fn slow(capabilities: Vec<CapabilityId>) -> Self {
        let mut agent = Self::new(capabilities);
        agent.pause_remaining = AtomicU32::new(1);
        agent
    }

    fn read_only(capabilities: Vec<CapabilityId>) -> Self {
        let mut agent = Self::new(capabilities);
        agent.write_file = false;
        agent
    }
}

#[async_trait]
impl Agent for WorkspaceAgent {
    fn descriptor(&self) -> AgentDescriptor {
        self.descriptor.clone()
    }

    async fn initialize(&self) -> aiep_core::AiepResult<()> {
        Ok(())
    }

    async fn execute(&self, context: AgentContext) -> aiep_core::AiepResult<AgentOutput> {
        if self.pause_remaining.load(Ordering::SeqCst) > 0 {
            self.pause_remaining.fetch_sub(1, Ordering::SeqCst);
            context.cancellation.cancelled().await;
            return Err(AiepError::Agent("cancelled".into()));
        }
        if self.always_fail {
            return Err(AiepError::Agent("deterministic failure".into()));
        }
        if self.fail_remaining.load(Ordering::SeqCst) > 0 {
            self.fail_remaining.fetch_sub(1, Ordering::SeqCst);
            return Err(AiepError::Agent("transient failure".into()));
        }
        if !self.write_file {
            // Exercises least privilege: this agent is registered without
            // WriteWorkspace, so the harness must refuse and no artifact exists.
            context
                .harness
                .execute_operation(
                    &context.harness_context,
                    &context.workspace,
                    HarnessOperation::WriteWorkspace {
                        relative_path: "forbidden.txt".into(),
                        content: b"nope".to_vec(),
                    },
                )
                .await?;
        }
        let content = format!(
            "{{\"task\":\"{}\",\"objective\":\"{}\"}}",
            context.task_id, context.task.objective
        );
        let outcome = context
            .harness
            .execute_operation(
                &context.harness_context,
                &context.workspace,
                HarnessOperation::WriteWorkspace {
                    relative_path: "result.json".into(),
                    content: content.as_bytes().to_vec(),
                },
            )
            .await?;
        let artifact = outcome
            .artifacts
            .first()
            .cloned()
            .ok_or_else(|| AiepError::Agent("harness produced no artifact".into()))?;
        let read_check = context
            .harness
            .execute_operation(
                &context.harness_context,
                &context.workspace,
                HarnessOperation::ReadArtifact {
                    relative_path: "result.json".into(),
                },
            )
            .await?;
        let mut evidence = outcome.evidence;
        evidence.extend(read_check.evidence);
        Ok(AgentOutput {
            success: true,
            artifacts: vec![artifact],
            metrics: vec![Metric::new(
                "bytes_written",
                content.len() as f64,
                Some("bytes"),
            )],
            logs: outcome.logs,
            evidence,
            detail: None,
        })
    }

    async fn health_check(&self) -> aiep_core::AiepResult<AgentHealth> {
        Ok(AgentHealth::healthy("workspace-agent ok"))
    }

    async fn shutdown(&self) -> aiep_core::AiepResult<()> {
        Ok(())
    }
}

async fn setup() -> (
    Arc<InMemoryLedger>,
    Arc<HarnessCore>,
    Arc<IndependentVerifier>,
    Runtime,
) {
    let ledger = Arc::new(InMemoryLedger::new());
    let harness = Arc::new(HarnessCore::new());
    let verifier = Arc::new(IndependentVerifier::new(ledger.clone()));
    let runtime = Runtime::new(ledger.clone(), harness.clone(), verifier.clone()).unwrap();
    (ledger, harness, verifier, runtime)
}

#[tokio::test]
async fn scheduler_releases_state_lock_before_persisting_event() {
    let (_ledger, _harness, _verifier, runtime) = setup().await;
    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::new(vec![capability]));
    register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;
    let spec = authorized_task(&runtime, task_with(vec![capability], 100)).await;

    let scheduled = tokio::time::timeout(Duration::from_secs(2), runtime.schedule_task(spec.id))
        .await
        .expect("scheduling must not deadlock while persisting its event")
        .unwrap()
        .expect("eligible task should be scheduled");

    assert_eq!(scheduled.task_id, spec.id);
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::Scheduled
    );
}

#[tokio::test]
async fn restart_recovers_tasks_and_invalidates_previous_process_leases() {
    let (ledger, harness, verifier, runtime) = setup().await;
    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::new(vec![capability]));
    register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;
    let spec = authorized_task(&runtime, task_with(vec![capability], 180)).await;
    let scheduled = runtime
        .schedule_next()
        .await
        .unwrap()
        .expect("task should schedule");
    assert_eq!(scheduled.task_id, spec.id);
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::Scheduled
    );

    let recovered = Runtime::new_recovered(ledger.clone(), harness.clone(), verifier.clone())
        .await
        .unwrap();
    let restored = recovered.get_task(spec.id).await.unwrap();
    assert_eq!(restored.status, TaskStatus::RetryPending);
    assert!(restored.active_lease.is_none());
    assert!(restored.assigned_agent.is_none());
    let interrupted = restored
        .attempts
        .last()
        .expect("scheduled attempt must be persisted");
    assert_eq!(interrupted.status, AttemptStatus::Failed);
    assert!(interrupted.ended_at.is_some());
    assert!(interrupted.lease_id.is_none());
    assert!(restored
        .last_error
        .as_deref()
        .unwrap_or_default()
        .contains("restart"));
    assert!(ledger.load_runtime_snapshot().await.unwrap().is_some());
    let events = ledger.list_all().await.unwrap();
    assert_eq!(
        events
            .iter()
            .filter(|event| event.event_type == "task.retry_pending")
            .count(),
        1
    );

    // A clean second restart must not emit another recovery event merely
    // because the diagnostic last_error still mentions the first restart.
    let restarted_again = Runtime::new_recovered(ledger.clone(), harness, verifier)
        .await
        .unwrap();
    assert_eq!(
        restarted_again.get_task(spec.id).await.unwrap().status,
        TaskStatus::RetryPending
    );
    let events_after_second_restart = ledger.list_all().await.unwrap();
    assert_eq!(
        events_after_second_restart
            .iter()
            .filter(|event| event.event_type == "task.retry_pending")
            .count(),
        1,
        "recovery events are emitted only for tasks reconciled in this startup"
    );
}

fn task_with(capabilities: Vec<CapabilityId>, priority: u8) -> TaskSpec {
    let mut task = TaskSpec::new("Write result", "Produce a verified JSON result");
    task.required_capabilities = capabilities;
    task.priority = priority;
    task
}

async fn authorized_task(runtime: &Runtime, spec: TaskSpec) -> TaskSpec {
    runtime.create_task(spec.clone()).await.unwrap();
    runtime.formalize(spec.id).await.unwrap();
    runtime.plan(spec.id).await.unwrap();
    runtime
        .authorize(spec.id, Authorization::new("host-operator"))
        .await
        .unwrap();
    spec
}

async fn register_ready(
    runtime: &Runtime,
    agent: Arc<WorkspaceAgent>,
    permissions: PermissionSet,
) -> AgentDescriptor {
    let descriptor = agent.descriptor();
    runtime
        .register_agent(descriptor.clone(), agent, permissions)
        .await
        .unwrap();
    runtime.initialize_agent(descriptor.id).await.unwrap();
    descriptor
}

#[tokio::test]
async fn end_to_end_acceptance_completes_only_after_independent_verification() {
    std::env::set_var("AIEP_ALLOW_TRUSTED_LOCAL_VERIFIER", "1");
    let (ledger, _harness, verifier, runtime) = setup().await;
    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::new(vec![capability]));
    let descriptor = register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;

    let spec = authorized_task(&runtime, task_with(vec![capability], 200)).await;
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, spec.id);
    assert_eq!(scheduled.agent_id, descriptor.id);
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::Scheduled
    );

    let outcome = runtime.execute_scheduled(spec.id).await.unwrap();
    assert_eq!(outcome.status, TaskStatus::Verifying);
    let artifact = outcome.artifact.expect("agent must produce an artifact");
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::Verifying
    );

    // A failed report must block completion and move to revision.
    let bad_report = VerificationReport {
        id: new_id(),
        subject: artifact.clone(),
        passed: false,
        checks: Vec::new(),
        evidence: Vec::new(),
        limitations: vec!["simulated failed report".into()],
        verifier_version: "test".into(),
        correlation_id: Some(spec.id),
        created_at: utc_now(),
    };
    let error = runtime
        .apply_verification(spec.id, &bad_report)
        .await
        .unwrap_err();
    assert!(matches!(error, AiepError::Verification(_)));
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::RevisionRequired
    );

    // A report for a different artifact is rejected without mutating state.
    runtime.plan(spec.id).await.unwrap();
    runtime
        .authorize(spec.id, Authorization::new("host-operator"))
        .await
        .unwrap();
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.attempt_number, 2);
    let outcome = runtime.execute_scheduled(spec.id).await.unwrap();
    let artifact = outcome.artifact.unwrap();
    let bytes = runtime.artifact_bytes(artifact.artifact_id).unwrap();
    assert_eq!(sha256_hex(&bytes), artifact.sha256);

    let foreign = ArtifactRef::from_bytes("json", "other.json", b"{}");
    let mut mismatched = VerificationSpec::new(foreign, b"{}".to_vec());
    mismatched.correlation_id = Some(spec.id);
    assert!(runtime
        .verify_and_complete(spec.id, &mismatched)
        .await
        .is_err());
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::Verifying
    );

    // Genuine independent verification with a real executable command check and
    // reproducibility between two command invocations.
    let mut verification_spec = runtime
        .verification_spec_for_output(spec.id, Vec::new())
        .await
        .unwrap();
    verification_spec.security_policy = Some(SecurityPolicy {
        forbidden_substrings: vec!["<script".into()],
        max_size_bytes: Some(1024),
    });
    verification_spec.commands = vec![CommandCheck {
        name: "rustc_version".into(),
        program: "rustc".into(),
        args: vec!["--version".into()],
        working_dir: None,
        expected_exit_code: 0,
        timeout_ms: Some(10_000),
        expect_stdout_contains: Some("rustc".into()),
    }];
    verification_spec.check_reproducibility = true;

    let report = runtime
        .verify_and_complete(spec.id, &verification_spec)
        .await
        .unwrap();
    assert!(report.passed);
    assert!(report
        .limitations
        .iter()
        .any(|line| line.contains("not a universal proof")));
    assert!(report
        .checks
        .iter()
        .any(|check| check.name == "artifact_integrity" && check.passed));
    assert!(report
        .checks
        .iter()
        .any(|check| check.name == "reproducibility:rustc_version" && check.passed));

    let completed = runtime.get_task(spec.id).await.unwrap();
    assert_eq!(completed.status, TaskStatus::Completed);
    assert_eq!(completed.attempts.len(), 2);
    assert_eq!(
        completed.attempts[0].status,
        AttemptStatus::RevisionRequired
    );
    assert_eq!(completed.attempts[1].status, AttemptStatus::Completed);
    assert!(completed.verification.as_ref().unwrap().passed);
    assert_eq!(completed.history.last(), Some(&TaskStatus::Completed));
    assert!(completed.history.contains(&TaskStatus::RevisionRequired));

    // Terminal tasks cannot be verified or cancelled again.
    assert!(runtime.apply_verification(spec.id, &report).await.is_err());
    assert!(runtime.cancel_task(spec.id).await.is_err());
    assert_eq!(
        runtime.get_agent(descriptor.id).await.unwrap().state,
        AgentState::Ready
    );

    let events = runtime.task_events(spec.id).await.unwrap();
    let kinds: Vec<&str> = events
        .iter()
        .map(|event| event.event_type.as_str())
        .collect();
    for expected in [
        "task.created",
        "task.formalized",
        "task.planned",
        "task.authorized",
        "task.scheduled",
        "task.started",
        "task.verifying",
        "task.revision_required",
        "verification.started",
        "verification.passed",
        "task.completed",
    ] {
        assert!(kinds.contains(&expected), "missing event {expected}");
    }
    assert_eq!(
        events
            .iter()
            .filter(|event| event.event_type == "task.created")
            .count(),
        1
    );
    assert_eq!(
        events
            .iter()
            .filter(|event| event.event_type == "task.completed")
            .count(),
        1
    );
    // Events are ordered by time; completed comes after verification.passed.
    let passed_index = kinds
        .iter()
        .position(|kind| *kind == "verification.passed")
        .unwrap();
    let completed_index = kinds
        .iter()
        .position(|kind| *kind == "task.completed")
        .unwrap();
    assert!(passed_index < completed_index);
    let completed_event = events
        .iter()
        .find(|event| event.event_type == "task.completed")
        .unwrap();
    assert!(!completed_event.evidence_refs.is_empty());

    let evidence = ledger.list_evidence().await.unwrap();
    assert!(evidence.iter().any(|record| {
        record.kind == "artifact"
            && record
                .artifact
                .as_ref()
                .map(|item| item.artifact_id == artifact.artifact_id)
                .unwrap_or(false)
            && record.verification_status == VerificationStatus::Proposed
    }));
    assert!(evidence
        .iter()
        .any(|record| record.source == "aiep-verifier"
            && record.verification_status == VerificationStatus::Verified));
    assert!(evidence
        .iter()
        .any(|record| record.kind == "execution" && record.source == "aiep-harness"));

    let audit = ledger.list_audit().await.unwrap();
    assert!(audit
        .iter()
        .any(|record| record.action == "task.authorize" && record.actor == "host-operator"));
    assert!(audit.iter().any(|record| record.action == "task.completed"));
    assert!(verifier.get_report(&report.id).is_some());
    std::env::remove_var("AIEP_ALLOW_TRUSTED_LOCAL_VERIFIER");
}

#[tokio::test]
async fn scheduler_enforces_dependencies_capabilities_budgets_and_aging() {
    let (_ledger, _harness, _verifier, runtime) = setup().await;
    let capability_a = new_id();
    let capability_b = new_id();

    let low_agent = Arc::new(WorkspaceAgent::new(vec![capability_a]));
    let descriptor = register_ready(
        &runtime,
        low_agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;

    // Duplicate registration is rejected.
    assert!(runtime
        .register_agent(
            descriptor.clone(),
            Arc::new(WorkspaceAgent::new(vec![])),
            PermissionSet::empty(),
        )
        .await
        .is_err());

    // Wrong capability and oversized budget must stay Authorized.
    let unmet = authorized_task(&runtime, task_with(vec![capability_b], 255)).await;
    let mut big = task_with(vec![capability_a], 255);
    big.resource_budget.max_tokens = 10_000;
    let big = authorized_task(&runtime, big).await;

    let low = authorized_task(&runtime, task_with(vec![capability_a], 10)).await;
    let high = authorized_task(&runtime, task_with(vec![capability_a], 200)).await;

    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, high.id, "higher priority must win first");
    runtime.execute_scheduled(high.id).await.unwrap();

    // Agent is busy until independent verification completes the task.
    assert_eq!(
        runtime.get_agent(descriptor.id).await.unwrap().state,
        AgentState::Busy
    );
    assert!(runtime.schedule_next().await.unwrap().is_none());
    let spec = runtime
        .verification_spec_for_output(high.id, Vec::new())
        .await
        .unwrap();
    let report = runtime.verifier().verify(&spec).await.unwrap();
    assert!(report.passed);
    runtime.apply_verification(high.id, &report).await.unwrap();
    assert_eq!(
        runtime.get_agent(descriptor.id).await.unwrap().state,
        AgentState::Ready
    );

    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, low.id);
    runtime.execute_scheduled(low.id).await.unwrap();

    let records = runtime.list_tasks().await;
    let unmet_record = records
        .iter()
        .find(|record| record.spec.id == unmet.id)
        .unwrap();
    assert_eq!(unmet_record.status, TaskStatus::Authorized);
    let big_record = records
        .iter()
        .find(|record| record.spec.id == big.id)
        .unwrap();
    assert_eq!(big_record.status, TaskStatus::Authorized);

    // Pure scoring: aging eventually outweighs a priority difference.
    let weights = SchedulerWeights::default();
    let now = utc_now();
    let task = task_with(vec![capability_a], 10);
    let descriptor = AgentDescriptor::new("a", "1", ResourceBudget::default());
    let old = score_assignment(
        &weights,
        &task,
        &descriptor,
        now,
        now - ChronoDuration::hours(2),
    );
    let mut fresh_task = task.clone();
    fresh_task.priority = 100;
    let fresh_high = score_assignment(&weights, &fresh_task, &descriptor, now, now);
    assert!(old.aging_component > fresh_high.aging_component);
    assert!(old.score > fresh_high.score);

    // Capability and resource terms are real ground-truth components.
    let mut fitting = AgentDescriptor::new("fitting", "1", ResourceBudget::default());
    fitting.capabilities = vec![capability_a];
    let matched = score_assignment(&weights, &task, &fitting, now, now);
    let unmatched = score_assignment(&weights, &task, &descriptor, now, now);
    assert!(matched.capability_component > unmatched.capability_component);
    assert!(matched.score > unmatched.score);
    assert!(matched.resource_component >= 0.0);
    let bigger_agent = {
        let budget = ResourceBudget {
            max_tokens: 4096 * 4,
            max_cost_units: 40.0,
            ..ResourceBudget::default()
        };
        let mut candidate = AgentDescriptor::new("big", "1", budget);
        candidate.capabilities = vec![capability_a];
        candidate
    };
    let roomy = score_assignment(&weights, &task, &bigger_agent, now, now);
    assert!(roomy.resource_component > matched.resource_component);
}

#[tokio::test]
async fn failures_retries_permissions_and_agent_lifecycle() {
    let (ledger, _harness, _verifier, runtime) = setup().await;
    let capability = new_id();

    // An agent registered without WriteWorkspace cannot write even when asked.
    let denied = Arc::new(WorkspaceAgent::read_only(vec![capability]));
    let denied_descriptor = register_ready(&runtime, denied, PermissionSet::empty()).await;
    let denied_task = authorized_task(&runtime, task_with(vec![capability], 100)).await;
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, denied_task.id);
    let error = runtime.execute_scheduled(denied_task.id).await.unwrap_err();
    assert!(matches!(error, AiepError::Unauthorized(_)));
    let failed = runtime.get_task(denied_task.id).await.unwrap();
    assert_eq!(failed.status, TaskStatus::Failed);
    assert_eq!(
        failed.attempts.last().unwrap().status,
        AttemptStatus::Failed
    );
    assert!(failed.last_error.as_deref().unwrap().contains("permission"));
    assert_eq!(runtime.harness().inspect().denied_operations, 1);
    assert_eq!(runtime.harness().inspect().operations_executed, 0);

    // Retry after transient failure succeeds on the next attempt.
    let retry_capability = new_id();
    let flaky = Arc::new(WorkspaceAgent::fail_first(vec![retry_capability], 1));
    let flaky_descriptor = register_ready(
        &runtime,
        flaky,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;
    let retry_task = authorized_task(&runtime, task_with(vec![retry_capability], 255)).await;
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, retry_task.id);
    assert!(runtime.execute_scheduled(retry_task.id).await.is_err());
    let failed = runtime.get_task(retry_task.id).await.unwrap();
    assert_eq!(failed.status, TaskStatus::Failed);
    assert_eq!(failed.attempts.len(), 1);

    runtime.request_retry(retry_task.id).await.unwrap();
    let retrying = runtime.get_task(retry_task.id).await.unwrap();
    assert_eq!(retrying.status, TaskStatus::RetryPending);
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, retry_task.id);
    assert_eq!(scheduled.attempt_number, 2);
    let outcome = runtime.execute_scheduled(retry_task.id).await.unwrap();
    assert_eq!(outcome.status, TaskStatus::Verifying);
    let report = runtime
        .verify_and_complete(
            retry_task.id,
            &runtime
                .verification_spec_for_output(retry_task.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();
    assert!(report.passed);
    assert_eq!(
        runtime.get_task(retry_task.id).await.unwrap().status,
        TaskStatus::Completed
    );

    // Read-only task cannot verify because the artifact is missing; retry gate.
    let missing_task = authorized_task(&runtime, task_with(vec![capability], 255)).await;
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, missing_task.id);
    // The read-only agent is capable but lacks permission; it fails again.
    assert!(runtime.execute_scheduled(missing_task.id).await.is_err());
    assert_eq!(
        runtime.get_task(missing_task.id).await.unwrap().status,
        TaskStatus::Failed
    );
    runtime.cancel_task(missing_task.id).await.unwrap();
    assert_eq!(
        runtime.get_task(missing_task.id).await.unwrap().status,
        TaskStatus::Cancelled
    );

    // Health check and shutdown events exist.
    let health = runtime
        .health_check_agent(flaky_descriptor.id)
        .await
        .unwrap();
    assert!(health.healthy);
    runtime.shutdown_agent(flaky_descriptor.id).await.unwrap();
    assert_eq!(
        runtime.get_agent(flaky_descriptor.id).await.unwrap().state,
        AgentState::Stopped
    );
    let all_events = ledger.list_all().await.unwrap();
    let kinds: Vec<&str> = all_events
        .iter()
        .map(|event| event.event_type.as_str())
        .collect();
    assert!(kinds.contains(&"agent.registered"));
    assert!(kinds.contains(&"agent.initialized"));
    assert!(kinds.contains(&"agent.started"));
    assert!(kinds.contains(&"agent.stopped"));
    assert!(kinds.contains(&"task.retry_pending"));
    assert!(kinds.contains(&"task.cancelled"));
    let _ = denied_descriptor;
}

#[tokio::test]
async fn dependencies_and_cancellation_are_state_tracked() {
    let (ledger, _harness, _verifier, runtime) = setup().await;
    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::new(vec![capability]));
    let descriptor = register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;

    let parent = authorized_task(&runtime, task_with(vec![capability], 1)).await;
    let mut child_spec = TaskSpec::new("Child", "Runs after parent");
    child_spec.dependencies.push(parent.id);
    child_spec.required_capabilities.push(capability);
    let child = authorized_task(&runtime, child_spec).await;

    // Parent runs first. The child stays blocked while parent is in Verifying.
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, parent.id);
    runtime.execute_scheduled(parent.id).await.unwrap();
    assert!(runtime.schedule_next().await.unwrap().is_none());
    assert_eq!(
        runtime.get_task(child.id).await.unwrap().status,
        TaskStatus::Authorized
    );
    let parent_report = runtime
        .verify_and_complete(
            parent.id,
            &runtime
                .verification_spec_for_output(parent.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();
    assert!(parent_report.passed);

    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, child.id);
    runtime.execute_scheduled(child.id).await.unwrap();
    // Cancelling while Verifying is not a legal state transition.
    let error = runtime.cancel_task(child.id).await.unwrap_err();
    assert!(matches!(error, AiepError::InvalidTransition { .. }));
    assert_eq!(
        runtime.get_task(child.id).await.unwrap().status,
        TaskStatus::Verifying
    );

    // Slow agent for cancellation during execution.
    let slow_capability = new_id();
    let slow = Arc::new(WorkspaceAgent::slow(vec![slow_capability]));
    let slow_descriptor = register_ready(
        &runtime,
        slow,
        PermissionSet::new([Permission::WriteWorkspace]),
    )
    .await;
    let slow_task = authorized_task(&runtime, task_with(vec![slow_capability], 255)).await;
    // The other agent is busy in Verifying until verification completes, so the
    // slow task is scheduled on the slow agent after it becomes ready.
    // Complete the child first to free the other agent (not required for slow).
    let child_report = runtime
        .verify_and_complete(
            child.id,
            &runtime
                .verification_spec_for_output(child.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();
    assert!(child_report.passed);
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, slow_task.id);
    assert_eq!(scheduled.agent_id, slow_descriptor.id);

    let runtime = Arc::new(runtime);
    let runtime_clone = runtime.clone();
    let slow_task_id = slow_task.id;
    let handle = tokio::spawn(async move { runtime_clone.execute_scheduled(slow_task_id).await });
    tokio::time::sleep(Duration::from_millis(30)).await;
    let running = runtime.get_task(slow_task.id).await.unwrap();
    assert_eq!(running.status, TaskStatus::Running);
    let cancelled = runtime.cancel_task(slow_task.id).await.unwrap();
    assert_eq!(cancelled.status, TaskStatus::Cancelled);
    assert_eq!(
        runtime.get_task(slow_task.id).await.unwrap().status,
        TaskStatus::Cancelled
    );
    let join = handle.await.unwrap();
    assert!(matches!(join, Err(AiepError::Agent(_))));
    let events = runtime.task_events(slow_task.id).await.unwrap();
    assert!(events
        .iter()
        .any(|event| event.event_type == "task.cancelled"));
    let _ = ledger;

    // Cancel of an already terminal task fails.
    assert!(runtime.cancel_task(slow_task.id).await.is_err());
    let _ = descriptor;
}

#[tokio::test]
async fn lease_expiry_fails_running_and_requeues_scheduled_tasks() {
    let ledger = Arc::new(InMemoryLedger::new());
    let harness = Arc::new(HarnessCore::new());
    let verifier = Arc::new(IndependentVerifier::new(ledger.clone()));
    let runtime = Runtime::new(ledger, harness, verifier)
        .unwrap()
        .with_lease_duration(ChronoDuration::milliseconds(10));

    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::new(vec![capability]));
    let descriptor = register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;

    // Expiry before execution requeues a Scheduled task.
    let spec = authorized_task(&runtime, task_with(vec![capability], 100)).await;
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, spec.id);
    let lease = runtime.get_lease(scheduled.lease_id).await.unwrap();
    assert!(lease.is_active());
    assert!(lease.is_expired(utc_now() + ChronoDuration::seconds(1)));

    tokio::time::sleep(Duration::from_millis(20)).await;
    let expired = runtime.expire_leases(utc_now()).await.unwrap();
    assert!(expired.contains(&scheduled.lease_id));
    let requeued = runtime.get_task(spec.id).await.unwrap();
    assert_eq!(requeued.status, TaskStatus::Scheduled);
    assert!(requeued.active_lease.is_none());
    assert!(requeued.assigned_agent.is_none());
    assert_eq!(
        runtime.get_agent(descriptor.id).await.unwrap().state,
        AgentState::Ready
    );

    let again = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(again.task_id, spec.id);
    assert_ne!(again.lease_id, scheduled.lease_id);
    assert_eq!(again.attempt_number, 2);
    // Complete this task so it does not interfere.
    runtime.execute_scheduled(spec.id).await.unwrap();
    runtime
        .verify_and_complete(
            spec.id,
            &runtime
                .verification_spec_for_output(spec.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();

    // Expiry while running cancels the lease and fails the attempt.
    let slow_capability = new_id();
    let slow = Arc::new(WorkspaceAgent::slow(vec![slow_capability]));
    register_ready(
        &runtime,
        slow,
        PermissionSet::new([Permission::WriteWorkspace]),
    )
    .await;
    let slow_task = authorized_task(&runtime, task_with(vec![slow_capability], 255)).await;
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, slow_task.id);
    let runtime = Arc::new(runtime);
    let runtime_clone = runtime.clone();
    let task_id = slow_task.id;
    let handle = tokio::spawn(async move { runtime_clone.execute_scheduled(task_id).await });
    tokio::time::sleep(Duration::from_millis(30)).await;
    assert_eq!(
        runtime.get_task(slow_task.id).await.unwrap().status,
        TaskStatus::Running
    );
    let expired = runtime.expire_leases(utc_now()).await.unwrap();
    assert!(expired.contains(&scheduled.lease_id));
    let failed = runtime.get_task(slow_task.id).await.unwrap();
    assert_eq!(failed.status, TaskStatus::Failed);
    assert!(failed.last_error.as_deref().unwrap().contains("lease"));
    assert!(handle.await.unwrap().is_err());

    let failed_events = runtime
        .task_events(slow_task.id)
        .await
        .unwrap()
        .into_iter()
        .filter(|event| event.event_type == "task.failed")
        .collect::<Vec<_>>();
    assert_eq!(failed_events.len(), 1);
    assert_eq!(failed_events[0].payload["reason"], "lease_expired");

    // Retry pending tasks can be scheduled again after a failure.
    runtime.request_retry(slow_task.id).await.unwrap();
    assert_eq!(
        runtime.get_task(slow_task.id).await.unwrap().status,
        TaskStatus::RetryPending
    );
}

#[tokio::test]
async fn verification_spec_requires_matching_artifact_and_reports_honestly() {
    let (_ledger, _harness, _verifier, runtime) = setup().await;
    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::new(vec![capability]));
    register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;
    let spec = authorized_task(&runtime, task_with(vec![capability], 100)).await;
    assert!(runtime
        .verification_spec_for_output(spec.id, Vec::new())
        .await
        .is_err());
    runtime.schedule_next().await.unwrap();
    runtime.execute_scheduled(spec.id).await.unwrap();

    let mut verification_spec = runtime
        .verification_spec_for_output(spec.id, Vec::new())
        .await
        .unwrap();
    // No commands supplied: reproducibility cannot be established.
    verification_spec.check_reproducibility = true;
    let report = runtime.verifier().verify(&verification_spec).await.unwrap();
    assert!(!report.passed);
    assert!(report
        .checks
        .iter()
        .any(|check| check.name == "reproducibility:execution" && !check.passed));
    assert!(report
        .limitations
        .iter()
        .any(|line| line.contains("no compilation")));
    let error = runtime
        .verify_and_complete(spec.id, &verification_spec)
        .await
        .unwrap_err();
    assert!(matches!(error, AiepError::Verification(_)));
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::RevisionRequired
    );

    // Unknown task and malformed task specs are rejected.
    assert!(runtime.get_task(new_id()).await.is_err());
    let mut empty = TaskSpec::new(" ", "objective");
    empty.id = new_id();
    assert!(runtime.create_task(empty).await.is_err());

    let serialized = serde_json::to_value(spec.clone()).unwrap();
    let roundtrip: TaskSpec = serde_json::from_value(serialized).unwrap();
    assert_eq!(roundtrip.id, spec.id);
    assert_eq!(roundtrip.required_capabilities, spec.required_capabilities);
}

#[tokio::test]
async fn schedule_task_targets_only_the_requested_eligible_task() {
    let (_ledger, _harness, _verifier, runtime) = setup().await;
    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::new(vec![capability]));
    let descriptor = register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;

    let low = authorized_task(&runtime, task_with(vec![capability], 5)).await;
    let high = authorized_task(&runtime, task_with(vec![capability], 250)).await;

    // The requested low-priority task is scheduled even though a higher
    // priority task is eligible.
    let scheduled = runtime.schedule_task(low.id).await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, low.id);
    assert_eq!(scheduled.agent_id, descriptor.id);
    assert_eq!(
        runtime.get_task(high.id).await.unwrap().status,
        TaskStatus::Authorized
    );
    assert_eq!(
        runtime.get_agent(descriptor.id).await.unwrap().state,
        AgentState::Busy
    );

    // Already-scheduled and busy-agent tasks are not eligible right now.
    assert!(runtime.schedule_task(low.id).await.unwrap().is_none());
    assert!(runtime.schedule_task(high.id).await.unwrap().is_none());

    // Unknown task IDs are an error, not a silent None.
    let error = runtime.schedule_task(new_id()).await.unwrap_err();
    assert!(matches!(error, AiepError::NotFound(_)));

    // Finish and verify the low task, freeing the agent.
    runtime.execute_scheduled(low.id).await.unwrap();
    let report = runtime
        .verify_and_complete(
            low.id,
            &runtime
                .verification_spec_for_output(low.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();
    assert!(report.passed);
    assert_eq!(
        runtime.get_agent(descriptor.id).await.unwrap().state,
        AgentState::Ready
    );

    // A dependency blocks schedule_task until the parent completes.
    let mut child_spec = task_with(vec![capability], 200);
    child_spec.dependencies.push(high.id);
    let child = authorized_task(&runtime, child_spec).await;
    assert!(runtime.schedule_task(child.id).await.unwrap().is_none());

    let scheduled = runtime.schedule_task(high.id).await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, high.id);
    assert_eq!(scheduled.attempt_number, 1);
    runtime.execute_scheduled(high.id).await.unwrap();
    let report = runtime
        .verify_and_complete(
            high.id,
            &runtime
                .verification_spec_for_output(high.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();
    assert!(report.passed);

    // Once the parent completes, the child becomes eligible by name.
    let scheduled = runtime.schedule_task(child.id).await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, child.id);
    runtime.execute_scheduled(child.id).await.unwrap();
    runtime
        .verify_and_complete(
            child.id,
            &runtime
                .verification_spec_for_output(child.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();

    // A task whose capability no agent advertises is never eligible.
    let unattached_capability = new_id();
    let blocked = authorized_task(&runtime, task_with(vec![unattached_capability], 255)).await;
    assert!(runtime.schedule_task(blocked.id).await.unwrap().is_none());
}

#[tokio::test]
async fn suspension_interrupts_execution_releases_resources_and_resumes() {
    let (_ledger, _harness, _verifier, runtime) = setup().await;
    let capability = new_id();
    let agent = Arc::new(WorkspaceAgent::slow(vec![capability]));
    let descriptor = register_ready(
        &runtime,
        agent,
        PermissionSet::new([Permission::WriteWorkspace, Permission::ReadArtifact]),
    )
    .await;
    let spec = authorized_task(&runtime, task_with(vec![capability], 100)).await;
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, spec.id);

    let runtime = Arc::new(runtime);
    let runtime_clone = runtime.clone();
    let task_id = spec.id;
    let handle = tokio::spawn(async move { runtime_clone.execute_scheduled(task_id).await });
    tokio::time::sleep(Duration::from_millis(30)).await;
    assert_eq!(
        runtime.get_task(spec.id).await.unwrap().status,
        TaskStatus::Running
    );

    let suspended = runtime
        .suspend_task(spec.id, "operator pause")
        .await
        .unwrap();
    assert_eq!(suspended.status, TaskStatus::Suspended);
    assert!(suspended.active_lease.is_none());
    assert_eq!(suspended.last_error.as_deref(), Some("operator pause"));
    assert_eq!(
        suspended.attempts.last().unwrap().status,
        AttemptStatus::Suspended
    );
    let lease = runtime.get_lease(scheduled.lease_id).await.unwrap();
    assert!(lease.released_at.is_some());
    assert_eq!(
        runtime.get_agent(descriptor.id).await.unwrap().state,
        AgentState::Ready
    );

    // The in-flight execution is interrupted and never persists an output.
    let join = handle.await.unwrap();
    assert!(matches!(join, Err(AiepError::Agent(_))));
    assert!(runtime.get_task(spec.id).await.unwrap().output.is_none());
    let events = runtime.task_events(spec.id).await.unwrap();
    assert!(events
        .iter()
        .any(|event| event.event_type == "task.suspended"));
    assert_eq!(
        events
            .iter()
            .filter(|event| event.event_type == "task.verifying")
            .count(),
        0
    );

    // Suspended tasks are not scheduled until resumed.
    assert!(runtime.schedule_next().await.unwrap().is_none());
    let resumed = runtime.resume_task(spec.id).await.unwrap();
    assert_eq!(resumed.status, TaskStatus::Scheduled);
    assert!(resumed.assigned_agent.is_none());
    assert!(resumed.last_error.is_none());

    // Resumed work runs as a fresh attempt and completes only after verification.
    let scheduled = runtime.schedule_next().await.unwrap().unwrap();
    assert_eq!(scheduled.task_id, spec.id);
    assert_ne!(scheduled.lease_id, lease.id);
    assert_eq!(scheduled.attempt_number, 2);
    runtime.execute_scheduled(spec.id).await.unwrap();
    let report = runtime
        .verify_and_complete(
            spec.id,
            &runtime
                .verification_spec_for_output(spec.id, Vec::new())
                .await
                .unwrap(),
        )
        .await
        .unwrap();
    assert!(report.passed);
    let completed = runtime.get_task(spec.id).await.unwrap();
    assert_eq!(completed.status, TaskStatus::Completed);
    assert_eq!(completed.attempts.len(), 2);
    assert_eq!(completed.attempts[0].status, AttemptStatus::Suspended);
    assert_eq!(completed.attempts[1].status, AttemptStatus::Completed);
}
