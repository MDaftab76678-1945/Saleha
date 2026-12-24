//! Reproducible baseline-vs-candidate experiment engine for AIEP v0.1.

use aiep_core::{
    new_id, sha256_hex, utc_now, AiepError, AiepResult, ArtifactRef, EvidenceId, ExperimentId,
    Metric,
};
use aiep_ledger::{AiepLedger, EvidenceRecord, VerificationStatus};
use aiep_protocol::{EventType, SystemEvent};
use async_trait::async_trait;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::collections::HashMap;
use std::sync::{Arc, RwLock};
use tempfile::TempDir;
use uuid::Uuid;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CriterionDirection {
    HigherIsBetter,
    LowerIsBetter,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct AcceptanceCriterion {
    pub metric: String,
    pub direction: CriterionDirection,
    #[serde(default)]
    pub min_delta: f64,
}

impl AcceptanceCriterion {
    pub fn validate(&self) -> AiepResult<()> {
        if self.metric.trim().is_empty() {
            return Err(AiepError::Validation(
                "acceptance criterion metric must not be empty".into(),
            ));
        }
        if !self.min_delta.is_finite() || self.min_delta < 0.0 {
            return Err(AiepError::Validation(
                "acceptance criterion min_delta must be finite and non-negative".into(),
            ));
        }
        Ok(())
    }

    pub fn evaluate(&self, baseline: Option<f64>, candidate: Option<f64>) -> CriterionEvaluation {
        let (Some(baseline), Some(candidate)) = (baseline, candidate) else {
            return CriterionEvaluation {
                metric: self.metric.clone(),
                direction: self.direction,
                baseline,
                candidate,
                delta: None,
                required_min_delta: self.min_delta,
                passed: false,
                detail: format!(
                    "metric '{}' is missing from the baseline or candidate results",
                    self.metric
                ),
            };
        };
        if !baseline.is_finite() || !candidate.is_finite() {
            return CriterionEvaluation {
                metric: self.metric.clone(),
                direction: self.direction,
                baseline: Some(baseline),
                candidate: Some(candidate),
                delta: None,
                required_min_delta: self.min_delta,
                passed: false,
                detail: format!("metric '{}' has a non-finite value", self.metric),
            };
        }
        let delta = candidate - baseline;
        let improvement = match self.direction {
            CriterionDirection::HigherIsBetter => delta,
            CriterionDirection::LowerIsBetter => -delta,
        };
        let passed = improvement >= self.min_delta;
        CriterionEvaluation {
            metric: self.metric.clone(),
            direction: self.direction,
            baseline: Some(baseline),
            candidate: Some(candidate),
            delta: Some(delta),
            required_min_delta: self.min_delta,
            passed,
            detail: format!(
                "baseline={baseline}, candidate={candidate}, delta={delta}, \
                 improvement={improvement}, required={}",
                self.min_delta
            ),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CriterionEvaluation {
    pub metric: String,
    pub direction: CriterionDirection,
    pub baseline: Option<f64>,
    pub candidate: Option<f64>,
    pub delta: Option<f64>,
    pub required_min_delta: f64,
    pub passed: bool,
    pub detail: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentVariable {
    pub name: String,
    pub baseline_value: serde_json::Value,
    pub candidate_value: serde_json::Value,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentSpec {
    pub id: ExperimentId,
    pub hypothesis: String,
    pub baseline: ArtifactRef,
    pub candidate: ArtifactRef,
    pub protocol: String,
    #[serde(default)]
    pub variables: Vec<ExperimentVariable>,
    #[serde(default)]
    pub acceptance_criteria: Vec<AcceptanceCriterion>,
}

impl ExperimentSpec {
    pub fn validate(&self) -> AiepResult<()> {
        if self.hypothesis.trim().is_empty() {
            return Err(AiepError::Validation(
                "experiment hypothesis must not be empty".into(),
            ));
        }
        if self.protocol.trim().is_empty() {
            return Err(AiepError::Validation(
                "experiment protocol must not be empty".into(),
            ));
        }
        self.baseline.validate()?;
        self.candidate.validate()?;
        if self.acceptance_criteria.is_empty() {
            return Err(AiepError::Validation(
                "experiment must declare at least one acceptance criterion".into(),
            ));
        }
        for criterion in &self.acceptance_criteria {
            criterion.validate()?;
        }
        for variable in &self.variables {
            if variable.name.trim().is_empty() {
                return Err(AiepError::Validation(
                    "experiment variable name must not be empty".into(),
                ));
            }
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentEnvironment {
    pub software_version: String,
    pub platform: String,
    pub config_hash: String,
    pub dataset_id: String,
    pub seed: Option<u64>,
    pub working_directory: String,
}

impl ExperimentEnvironment {
    pub fn base_key(&self) -> serde_json::Value {
        json!({
            "software_version": self.software_version,
            "platform": self.platform,
            "config_hash": self.config_hash,
            "dataset_id": self.dataset_id,
            "seed": self.seed,
        })
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ExperimentRole {
    Baseline,
    Candidate,
}

impl ExperimentRole {
    pub fn as_str(&self) -> &'static str {
        match self {
            ExperimentRole::Baseline => "baseline",
            ExperimentRole::Candidate => "candidate",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentExecution {
    #[serde(default)]
    pub metrics: Vec<Metric>,
    #[serde(default)]
    pub artifacts: Vec<ArtifactRef>,
    #[serde(default)]
    pub logs: Vec<String>,
}

#[async_trait]
pub trait ExperimentSubject: Send + Sync {
    async fn run(
        &self,
        role: ExperimentRole,
        environment: &ExperimentEnvironment,
        spec: &ExperimentSpec,
    ) -> AiepResult<ExperimentExecution>;
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentRun {
    pub id: Uuid,
    pub experiment_id: ExperimentId,
    pub role: String,
    pub repetition: u32,
    pub metrics: Vec<Metric>,
    pub artifacts: Vec<ArtifactRef>,
    pub logs: Vec<String>,
    pub reproducibility_hash: String,
    pub environment: ExperimentEnvironment,
    pub started_at: DateTime<Utc>,
    pub completed_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ExperimentReport {
    pub id: Uuid,
    pub experiment_id: ExperimentId,
    pub hypothesis: String,
    pub protocol: String,
    pub config_hash: String,
    pub baseline_runs: Vec<ExperimentRun>,
    pub candidate_runs: Vec<ExperimentRun>,
    pub comparisons: Vec<CriterionEvaluation>,
    pub acceptance_met: bool,
    pub reproducible: bool,
    pub passed: bool,
    pub limitations: Vec<String>,
    pub created_at: DateTime<Utc>,
}

fn metric_map(metrics: &[Metric]) -> HashMap<String, f64> {
    metrics
        .iter()
        .map(|metric| (metric.name.clone(), metric.value))
        .collect()
}

fn metrics_equal(left: &[Metric], right: &[Metric]) -> bool {
    let left_map = metric_map(left);
    let right_map = metric_map(right);
    if left_map.len() != right_map.len() {
        return false;
    }
    left_map.iter().all(|(name, value)| {
        right_map
            .get(name)
            .map(|other| (value - other).abs() <= 1e-9)
            .unwrap_or(false)
    })
}

fn artifact_hashes(artifacts: &[ArtifactRef]) -> Vec<String> {
    let mut hashes: Vec<String> = artifacts
        .iter()
        .map(|artifact| artifact.sha256.clone())
        .collect();
    hashes.sort();
    hashes
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
struct RunFingerprint {
    role: String,
    metrics: Vec<(String, f64)>,
    artifact_hashes: Vec<String>,
    environment: serde_json::Value,
}

fn run_fingerprint(
    role: ExperimentRole,
    execution: &ExperimentExecution,
    environment: &ExperimentEnvironment,
) -> AiepResult<String> {
    let mut metrics: Vec<(String, f64)> = execution
        .metrics
        .iter()
        .map(|metric| (metric.name.clone(), metric.value))
        .collect();
    metrics.sort_by(|left, right| left.0.cmp(&right.0));
    let fingerprint = RunFingerprint {
        role: role.as_str().to_string(),
        metrics,
        artifact_hashes: artifact_hashes(&execution.artifacts),
        environment: environment.base_key(),
    };
    let canonical = serde_json::to_string(&fingerprint)
        .map_err(|error| AiepError::Experiment(error.to_string()))?;
    Ok(sha256_hex(canonical.as_bytes()))
}

pub struct ExperimentEngine {
    ledger: Arc<dyn AiepLedger>,
    repetitions: u32,
    software_version: String,
    reports: RwLock<HashMap<Uuid, ExperimentReport>>,
}

impl ExperimentEngine {
    pub fn new(ledger: Arc<dyn AiepLedger>) -> Self {
        Self {
            ledger,
            repetitions: 2,
            software_version: format!("aiep-experiment/{}", env!("CARGO_PKG_VERSION")),
            reports: RwLock::new(HashMap::new()),
        }
    }

    pub fn with_repetitions(mut self, repetitions: u32) -> AiepResult<Self> {
        if repetitions == 0 {
            return Err(AiepError::Validation(
                "repetitions must be at least 1".into(),
            ));
        }
        self.repetitions = repetitions;
        Ok(self)
    }

    pub fn repetitions(&self) -> u32 {
        self.repetitions
    }

    pub fn get_report(&self, report_id: &Uuid) -> Option<ExperimentReport> {
        self.reports
            .read()
            .ok()
            .and_then(|reports| reports.get(report_id).cloned())
    }

    async fn emit(
        &self,
        event_type: EventType,
        correlation_id: Uuid,
        payload: serde_json::Value,
        evidence_refs: Vec<EvidenceId>,
    ) -> AiepResult<()> {
        let event = SystemEvent::new(event_type, "aiep-experiment", correlation_id, payload)
            .with_evidence(evidence_refs);
        self.ledger.append(&event).await
    }

    pub async fn run(
        &self,
        spec: &ExperimentSpec,
        subject: &dyn ExperimentSubject,
    ) -> AiepResult<ExperimentReport> {
        let correlation_id = new_id();
        if let Err(error) = spec.validate() {
            let _ = self
                .emit(
                    EventType::ExperimentFailed,
                    correlation_id,
                    json!({"experiment_id": spec.id, "error": error.to_string()}),
                    Vec::new(),
                )
                .await;
            return Err(error);
        }

        let config_json = serde_json::to_string(spec)
            .map_err(|error| AiepError::Experiment(error.to_string()))?;
        let config_hash = sha256_hex(config_json.as_bytes());
        let workspace = TempDir::new().map_err(AiepError::from)?;
        let environment = ExperimentEnvironment {
            software_version: self.software_version.clone(),
            platform: format!("{}-{}", std::env::consts::OS, std::env::consts::ARCH),
            config_hash: config_hash.clone(),
            dataset_id: format!("{}:{}", spec.baseline.sha256, spec.candidate.sha256),
            seed: None,
            working_directory: workspace.path().to_string_lossy().to_string(),
        };

        self.emit(
            EventType::ExperimentCreated,
            correlation_id,
            json!({
                "experiment_id": spec.id,
                "hypothesis": spec.hypothesis,
                "config_hash": config_hash,
                "dataset_id": environment.dataset_id,
            }),
            Vec::new(),
        )
        .await?;
        self.emit(
            EventType::ExperimentStarted,
            correlation_id,
            json!({"experiment_id": spec.id, "repetitions": self.repetitions}),
            Vec::new(),
        )
        .await?;

        let mut baseline_runs = Vec::new();
        let mut candidate_runs = Vec::new();
        for repetition in 1..=self.repetitions {
            match self
                .execute_run(
                    spec,
                    ExperimentRole::Baseline,
                    repetition,
                    &environment,
                    subject,
                    correlation_id,
                )
                .await
            {
                Ok(run) => baseline_runs.push(run),
                Err(error) => {
                    let _ = self
                        .emit(
                            EventType::ExperimentFailed,
                            correlation_id,
                            json!({
                                "experiment_id": spec.id,
                                "role": "baseline",
                                "repetition": repetition,
                                "error": error.to_string(),
                            }),
                            Vec::new(),
                        )
                        .await;
                    return Err(error);
                }
            }
            match self
                .execute_run(
                    spec,
                    ExperimentRole::Candidate,
                    repetition,
                    &environment,
                    subject,
                    correlation_id,
                )
                .await
            {
                Ok(run) => candidate_runs.push(run),
                Err(error) => {
                    let _ = self
                        .emit(
                            EventType::ExperimentFailed,
                            correlation_id,
                            json!({
                                "experiment_id": spec.id,
                                "role": "candidate",
                                "repetition": repetition,
                                "error": error.to_string(),
                            }),
                            Vec::new(),
                        )
                        .await;
                    return Err(error);
                }
            }
        }

        let mut limitations = Vec::new();
        let reproducible =
            self.check_reproducibility(&baseline_runs, &candidate_runs, &mut limitations);

        let baseline_metrics = metric_map(&baseline_runs[0].metrics);
        let candidate_metrics = metric_map(&candidate_runs[0].metrics);
        let comparisons: Vec<CriterionEvaluation> = spec
            .acceptance_criteria
            .iter()
            .map(|criterion| {
                criterion.evaluate(
                    baseline_metrics.get(&criterion.metric).copied(),
                    candidate_metrics.get(&criterion.metric).copied(),
                )
            })
            .collect();
        let acceptance_met = comparisons.iter().all(|comparison| comparison.passed);
        let passed = acceptance_met && reproducible;
        if !passed && !reproducible && self.repetitions < 2 {
            limitations.push(
                "only one repetition was executed; reproducibility is not established".into(),
            );
        }

        let report = ExperimentReport {
            id: new_id(),
            experiment_id: spec.id,
            hypothesis: spec.hypothesis.clone(),
            protocol: spec.protocol.clone(),
            config_hash,
            baseline_runs,
            candidate_runs,
            comparisons,
            acceptance_met,
            reproducible,
            passed,
            limitations,
            created_at: utc_now(),
        };

        let report_hash = sha256_hex(
            serde_json::to_string(&report)
                .map_err(|error| AiepError::Experiment(error.to_string()))?
                .as_bytes(),
        );
        let evidence = EvidenceRecord::new(
            format!("experiment {} verdict: passed={}", spec.id, report.passed),
            "aiep-experiment",
            "experiment",
            report_hash,
            if report.passed {
                VerificationStatus::Supported
            } else {
                VerificationStatus::Refuted
            },
        )
        .with_correlation(correlation_id);
        self.ledger.append_evidence(&evidence).await?;

        if let Ok(mut reports) = self.reports.write() {
            reports.insert(report.id, report.clone());
        }

        self.emit(
            EventType::ExperimentCompleted,
            correlation_id,
            json!({
                "experiment_id": spec.id,
                "report_id": report.id,
                "passed": report.passed,
                "acceptance_met": report.acceptance_met,
                "reproducible": report.reproducible,
            }),
            vec![evidence.id],
        )
        .await?;

        Ok(report)
    }

    async fn execute_run(
        &self,
        spec: &ExperimentSpec,
        role: ExperimentRole,
        repetition: u32,
        environment: &ExperimentEnvironment,
        subject: &dyn ExperimentSubject,
        correlation_id: Uuid,
    ) -> AiepResult<ExperimentRun> {
        let started_at = utc_now();
        let execution = subject.run(role, environment, spec).await?;
        let completed_at = utc_now();
        let reproducibility_hash = run_fingerprint(role, &execution, environment)?;
        self.emit(
            EventType::ExperimentStarted,
            correlation_id,
            json!({
                "experiment_id": spec.id,
                "role": role.as_str(),
                "repetition": repetition,
                "phase": "run_completed",
                "reproducibility_hash": reproducibility_hash,
            }),
            Vec::new(),
        )
        .await?;
        Ok(ExperimentRun {
            id: new_id(),
            experiment_id: spec.id,
            role: role.as_str().to_string(),
            repetition,
            metrics: execution.metrics,
            artifacts: execution.artifacts,
            logs: execution.logs,
            reproducibility_hash,
            environment: environment.clone(),
            started_at,
            completed_at,
        })
    }

    fn check_reproducibility(
        &self,
        baseline_runs: &[ExperimentRun],
        candidate_runs: &[ExperimentRun],
        limitations: &mut Vec<String>,
    ) -> bool {
        if self.repetitions < 2 {
            limitations.push(
                "single repetition executed; reproducibility requires at least two runs".into(),
            );
            return false;
        }
        for runs in [baseline_runs, candidate_runs] {
            let first = &runs[0];
            for run in runs.iter().skip(1) {
                if run.reproducibility_hash != first.reproducibility_hash {
                    limitations.push(format!(
                        "{} run {} produced a different reproducibility hash",
                        run.role, run.repetition
                    ));
                    return false;
                }
                if !metrics_equal(&run.metrics, &first.metrics) {
                    limitations.push(format!(
                        "{} run {} produced different metric values",
                        run.role, run.repetition
                    ));
                    return false;
                }
                if artifact_hashes(&run.artifacts) != artifact_hashes(&first.artifacts) {
                    limitations.push(format!(
                        "{} run {} produced different artifact hashes",
                        run.role, run.repetition
                    ));
                    return false;
                }
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use aiep_core::ArtifactRef;
    use aiep_ledger::{EventLedger, EvidenceLedger, InMemoryLedger};
    use std::sync::atomic::{AtomicU64, Ordering};

    fn artifact(bytes: &[u8]) -> ArtifactRef {
        ArtifactRef::from_bytes("program", "workspace/program.bin", bytes)
    }

    fn spec() -> ExperimentSpec {
        ExperimentSpec {
            id: new_id(),
            hypothesis: "candidate improves accuracy and latency over baseline".into(),
            baseline: artifact(b"baseline-v0"),
            candidate: artifact(b"candidate-v1"),
            protocol: "deterministic synthetic workload".into(),
            variables: vec![ExperimentVariable {
                name: "learning_rate".into(),
                baseline_value: json!(0.01),
                candidate_value: json!(0.02),
            }],
            acceptance_criteria: vec![
                AcceptanceCriterion {
                    metric: "accuracy".into(),
                    direction: CriterionDirection::HigherIsBetter,
                    min_delta: 0.1,
                },
                AcceptanceCriterion {
                    metric: "latency_ms".into(),
                    direction: CriterionDirection::LowerIsBetter,
                    min_delta: 10.0,
                },
            ],
        }
    }

    struct DeterministicSubject;

    #[async_trait]
    impl ExperimentSubject for DeterministicSubject {
        async fn run(
            &self,
            role: ExperimentRole,
            _environment: &ExperimentEnvironment,
            _spec: &ExperimentSpec,
        ) -> AiepResult<ExperimentExecution> {
            let metrics = match role {
                ExperimentRole::Baseline => vec![
                    Metric::new("accuracy", 0.60, None::<String>),
                    Metric::new("latency_ms", 100.0, Some("ms")),
                ],
                ExperimentRole::Candidate => vec![
                    Metric::new("accuracy", 0.80, None::<String>),
                    Metric::new("latency_ms", 80.0, Some("ms")),
                ],
            };
            Ok(ExperimentExecution {
                metrics,
                artifacts: Vec::new(),
                logs: vec!["ok".into()],
            })
        }
    }

    struct UnstableSubject {
        calls: AtomicU64,
    }

    #[async_trait]
    impl ExperimentSubject for UnstableSubject {
        async fn run(
            &self,
            role: ExperimentRole,
            _environment: &ExperimentEnvironment,
            _spec: &ExperimentSpec,
        ) -> AiepResult<ExperimentExecution> {
            let call = self.calls.fetch_add(1, Ordering::SeqCst);
            let accuracy = match role {
                ExperimentRole::Baseline => 0.60,
                ExperimentRole::Candidate => 0.80 + (call as f64) * 0.001,
            };
            Ok(ExperimentExecution {
                metrics: vec![Metric::new("accuracy", accuracy, None::<String>)],
                artifacts: Vec::new(),
                logs: Vec::new(),
            })
        }
    }

    #[tokio::test]
    async fn deterministic_improvement_passes_with_reproducibility_and_events() {
        let ledger = Arc::new(InMemoryLedger::new());
        let engine = ExperimentEngine::new(ledger.clone());
        let spec = spec();
        let report = engine.run(&spec, &DeterministicSubject).await.unwrap();
        assert!(report.acceptance_met);
        assert!(report.reproducible);
        assert!(report.passed);
        assert_eq!(report.baseline_runs.len(), 2);
        assert_eq!(report.candidate_runs.len(), 2);
        assert_eq!(report.comparisons.len(), 2);
        assert!(report.limitations.is_empty());
        assert_eq!(engine.get_report(&report.id).unwrap(), report);

        let events = ledger.list_all().await.unwrap();
        let kinds: Vec<String> = events
            .iter()
            .map(|event| event.event_type.clone())
            .collect();
        assert!(kinds.contains(&"experiment.created".to_string()));
        assert!(kinds.contains(&"experiment.started".to_string()));
        assert!(kinds.contains(&"experiment.completed".to_string()));
        let evidence = ledger.list_evidence().await.unwrap();
        assert_eq!(evidence.len(), 1);
        assert_eq!(
            evidence[0].verification_status,
            VerificationStatus::Supported
        );
    }

    #[tokio::test]
    async fn unstable_candidate_fails_reproducibility_and_single_run_is_not_enough() {
        let ledger = Arc::new(InMemoryLedger::new());
        let engine = ExperimentEngine::new(ledger.clone());
        let spec = spec();
        let unstable = UnstableSubject {
            calls: AtomicU64::new(0),
        };
        let report = engine.run(&spec, &unstable).await.unwrap();
        assert!(!report.reproducible);
        assert!(!report.passed);
        assert!(!report.limitations.is_empty());

        let single = ExperimentEngine::new(ledger).with_repetitions(1).unwrap();
        let report = single.run(&spec, &DeterministicSubject).await.unwrap();
        assert!(!report.reproducible);
        assert!(!report.passed);
        assert!(report
            .limitations
            .iter()
            .any(|line| line.contains("single repetition")));
    }

    #[tokio::test]
    async fn failing_criterion_and_invalid_spec_are_rejected() {
        let ledger = Arc::new(InMemoryLedger::new());
        let engine = ExperimentEngine::new(ledger.clone());
        let mut strict = spec();
        strict.acceptance_criteria.push(AcceptanceCriterion {
            metric: "accuracy".into(),
            direction: CriterionDirection::HigherIsBetter,
            min_delta: 0.5,
        });
        let report = engine.run(&strict, &DeterministicSubject).await.unwrap();
        assert!(!report.acceptance_met);
        assert!(!report.passed);
        assert!(report
            .comparisons
            .iter()
            .any(|comparison| !comparison.passed));

        let mut invalid = spec();
        invalid.hypothesis = "  ".into();
        let error = engine
            .run(&invalid, &DeterministicSubject)
            .await
            .unwrap_err();
        assert!(matches!(error, AiepError::Validation(_)));
        let failed_events = ledger.list_by_type("experiment.failed").await.unwrap();
        assert_eq!(failed_events.len(), 1);

        let missing_metric = AcceptanceCriterion {
            metric: "unknown".into(),
            direction: CriterionDirection::HigherIsBetter,
            min_delta: 0.0,
        };
        let evaluation = missing_metric.evaluate(None, Some(1.0));
        assert!(!evaluation.passed);
        assert!(evaluation.detail.contains("missing"));
    }
}
