//! Independent verification engine for AIEP v0.1.
//!
//! The verifier is deliberately separate from the agent that produced the
//! artifact. It reports what it checked, what failed, and which checks were not
//! requested. A passing report is evidence about the declared checks, not a
//! universal proof of correctness.

use aiep_core::{new_id, sha256_hex, utc_now, AiepResult, ArtifactRef, EvidenceId, Metric};
use aiep_experiment::{AcceptanceCriterion, CriterionEvaluation};
use aiep_genome::JsonSchema;
use aiep_ledger::{AiepLedger, EvidenceRecord, VerificationStatus};
use aiep_protocol::{EventType, SystemEvent};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Arc, RwLock};
use std::time::Duration;
use uuid::Uuid;

pub const VERIFIER_VERSION: &str = "aiep-verifier/0.1.0";

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct VerificationCheck {
    pub name: String,
    pub passed: bool,
    pub detail: String,
    #[serde(default)]
    pub evidence_id: Option<EvidenceId>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct VerificationReport {
    pub id: Uuid,
    pub subject: ArtifactRef,
    pub passed: bool,
    pub checks: Vec<VerificationCheck>,
    pub evidence: Vec<EvidenceId>,
    pub limitations: Vec<String>,
    pub verifier_version: String,
    pub correlation_id: Option<Uuid>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct SecurityPolicy {
    #[serde(default)]
    pub forbidden_substrings: Vec<String>,
    #[serde(default)]
    pub max_size_bytes: Option<u64>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct CommandCheck {
    pub name: String,
    pub program: String,
    #[serde(default)]
    pub args: Vec<String>,
    #[serde(default)]
    pub working_dir: Option<PathBuf>,
    #[serde(default = "default_expected_exit_code")]
    pub expected_exit_code: i32,
    #[serde(default)]
    pub timeout_ms: Option<u64>,
    #[serde(default)]
    pub expect_stdout_contains: Option<String>,
}

fn default_expected_exit_code() -> i32 {
    0
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct VerificationSpec {
    pub artifact: ArtifactRef,
    #[serde(default)]
    pub content: Option<Vec<u8>>,
    #[serde(default)]
    pub baseline: Option<ArtifactRef>,
    #[serde(default)]
    pub schema: Option<JsonSchema>,
    #[serde(default)]
    pub baseline_metrics: Vec<Metric>,
    #[serde(default)]
    pub candidate_metrics: Vec<Metric>,
    #[serde(default)]
    pub acceptance_criteria: Vec<AcceptanceCriterion>,
    #[serde(default)]
    pub commands: Vec<CommandCheck>,
    #[serde(default)]
    pub security_policy: Option<SecurityPolicy>,
    #[serde(default)]
    pub check_reproducibility: bool,
    #[serde(default)]
    pub correlation_id: Option<Uuid>,
}

impl VerificationSpec {
    pub fn new(artifact: ArtifactRef, content: Vec<u8>) -> Self {
        Self {
            artifact,
            content: Some(content),
            baseline: None,
            schema: None,
            baseline_metrics: Vec::new(),
            candidate_metrics: Vec::new(),
            acceptance_criteria: Vec::new(),
            commands: Vec::new(),
            security_policy: None,
            check_reproducibility: false,
            correlation_id: None,
        }
    }
}

#[derive(Debug, Clone)]
struct CommandOutput {
    exit_code: Option<i32>,
    success: bool,
    stdout: Vec<u8>,
    stderr: Vec<u8>,
}

struct ExecutedCommand {
    output: Option<CommandOutput>,
    error: Option<String>,
}

async fn execute_command(command: &CommandCheck) -> ExecutedCommand {
    if std::env::var("AIEP_ALLOW_TRUSTED_LOCAL_VERIFIER")
        .ok()
        .as_deref()
        != Some("1")
    {
        return ExecutedCommand {
            output: None,
            error: Some(
                "local verifier command execution is disabled; configure an isolated verifier runner"
                    .into(),
            ),
        };
    }
    let timeout_ms = command.timeout_ms.unwrap_or(30_000);
    let mut process = tokio::process::Command::new(&command.program);
    process.kill_on_drop(true);
    process.args(&command.args);
    if let Some(directory) = &command.working_dir {
        process.current_dir(directory);
    }
    process.stdin(std::process::Stdio::null());
    let future = process.output();
    match tokio::time::timeout(Duration::from_millis(timeout_ms), future).await {
        Ok(Ok(output)) => ExecutedCommand {
            output: Some(CommandOutput {
                exit_code: output.status.code(),
                success: output.status.success(),
                stdout: output.stdout,
                stderr: output.stderr,
            }),
            error: None,
        },
        Ok(Err(error)) => ExecutedCommand {
            output: None,
            error: Some(format!("failed to execute '{}': {error}", command.program)),
        },
        Err(_) => ExecutedCommand {
            output: None,
            error: Some(format!(
                "command '{}' timed out after {timeout_ms} ms",
                command.name
            )),
        },
    }
}

fn truncate_for_detail(text: &str) -> String {
    let cleaned = text.trim().replace(['\r', '\n'], " ");
    if cleaned.chars().count() > 240 {
        let short: String = cleaned.chars().take(240).collect();
        format!("{short}...")
    } else {
        cleaned
    }
}

fn metric_map(metrics: &[Metric]) -> HashMap<String, f64> {
    metrics
        .iter()
        .map(|metric| (metric.name.clone(), metric.value))
        .collect()
}

fn resolve_bytes(spec: &VerificationSpec) -> Option<Vec<u8>> {
    if let Some(content) = &spec.content {
        return Some(content.clone());
    }
    let location = PathBuf::from(&spec.artifact.location);
    if location.is_file() {
        std::fs::read(location).ok()
    } else {
        None
    }
}

pub struct IndependentVerifier {
    ledger: Arc<dyn AiepLedger>,
    reports: RwLock<HashMap<Uuid, VerificationReport>>,
}

impl IndependentVerifier {
    pub fn new(ledger: Arc<dyn AiepLedger>) -> Self {
        Self {
            ledger,
            reports: RwLock::new(HashMap::new()),
        }
    }

    pub fn get_report(&self, id: &Uuid) -> Option<VerificationReport> {
        self.reports
            .read()
            .ok()
            .and_then(|reports| reports.get(id).cloned())
    }

    pub async fn verify(&self, spec: &VerificationSpec) -> AiepResult<VerificationReport> {
        let correlation_id = spec.correlation_id.unwrap_or_else(new_id);
        let started = SystemEvent::new(
            EventType::VerificationStarted,
            "aiep-verifier",
            correlation_id,
            json!({
                "artifact_id": spec.artifact.artifact_id,
                "verifier_version": VERIFIER_VERSION,
            }),
        );
        self.ledger.append(&started).await?;

        let mut checks: Vec<VerificationCheck> = Vec::new();
        let mut limitations: Vec<String> = Vec::new();
        let bytes = resolve_bytes(spec);

        // 1. Artifact integrity.
        let integrity = match (&bytes, spec.artifact.validate()) {
            (Some(content), Ok(())) => {
                let actual_hash = sha256_hex(content);
                let hash_matches = actual_hash == spec.artifact.sha256;
                let size_matches = content.len() as u64 == spec.artifact.size_bytes;
                VerificationCheck {
                    name: "artifact_integrity".into(),
                    passed: hash_matches && size_matches,
                    detail: format!(
                        "sha256_match={hash_matches}, size_match={size_matches}, \
                         actual_sha256={actual_hash}, expected_sha256={}",
                        spec.artifact.sha256
                    ),
                    evidence_id: None,
                }
            }
            (Some(_), Err(error)) => VerificationCheck {
                name: "artifact_integrity".into(),
                passed: false,
                detail: format!("artifact metadata invalid: {error}"),
                evidence_id: None,
            },
            (None, _) => VerificationCheck {
                name: "artifact_integrity".into(),
                passed: false,
                detail: "artifact bytes unavailable; integrity could not be verified".into(),
                evidence_id: None,
            },
        };
        checks.push(integrity);

        // 2. Optional schema validation.
        if let Some(schema) = &spec.schema {
            let check = match &bytes {
                Some(content) => match std::str::from_utf8(content) {
                    Ok(text) => match serde_json::from_str::<serde_json::Value>(text) {
                        Ok(value) => match schema.validate(&value) {
                            Ok(()) => VerificationCheck {
                                name: "schema_validation".into(),
                                passed: true,
                                detail: "artifact JSON matches schema".into(),
                                evidence_id: None,
                            },
                            Err(error) => VerificationCheck {
                                name: "schema_validation".into(),
                                passed: false,
                                detail: error.to_string(),
                                evidence_id: None,
                            },
                        },
                        Err(error) => VerificationCheck {
                            name: "schema_validation".into(),
                            passed: false,
                            detail: format!("artifact is not valid JSON: {error}"),
                            evidence_id: None,
                        },
                    },
                    Err(error) => VerificationCheck {
                        name: "schema_validation".into(),
                        passed: false,
                        detail: format!("artifact is not valid UTF-8: {error}"),
                        evidence_id: None,
                    },
                },
                None => VerificationCheck {
                    name: "schema_validation".into(),
                    passed: false,
                    detail: "artifact bytes unavailable for schema validation".into(),
                    evidence_id: None,
                },
            };
            checks.push(check);
        } else {
            limitations.push("schema validation not requested".into());
        }

        // 3. Optional security policy checks.
        if let Some(policy) = &spec.security_policy {
            let check = match &bytes {
                Some(content) => {
                    let size_ok = policy
                        .max_size_bytes
                        .map(|limit| content.len() as u64 <= limit)
                        .unwrap_or(true);
                    let text = String::from_utf8_lossy(content);
                    let hits: Vec<&String> = policy
                        .forbidden_substrings
                        .iter()
                        .filter(|needle| !needle.is_empty() && text.contains(needle.as_str()))
                        .collect();
                    VerificationCheck {
                        name: "security_policy".into(),
                        passed: size_ok && hits.is_empty(),
                        detail: format!(
                            "size_ok={size_ok}, forbidden_hits={:?}",
                            hits.iter().map(|s| s.as_str()).collect::<Vec<_>>()
                        ),
                        evidence_id: None,
                    }
                }
                None => VerificationCheck {
                    name: "security_policy".into(),
                    passed: false,
                    detail: "artifact bytes unavailable for security policy scan".into(),
                    evidence_id: None,
                },
            };
            checks.push(check);
        }

        // 4. Optional baseline comparison.
        if spec.acceptance_criteria.is_empty() {
            if spec.baseline.is_some()
                || !spec.baseline_metrics.is_empty()
                || !spec.candidate_metrics.is_empty()
            {
                limitations.push(
                    "baseline metrics supplied without acceptance criteria; comparison skipped"
                        .into(),
                );
            }
        } else {
            let baseline_map = metric_map(&spec.baseline_metrics);
            let candidate_map = metric_map(&spec.candidate_metrics);
            for criterion in &spec.acceptance_criteria {
                let evaluation: CriterionEvaluation = criterion.evaluate(
                    baseline_map.get(&criterion.metric).copied(),
                    candidate_map.get(&criterion.metric).copied(),
                );
                checks.push(VerificationCheck {
                    name: format!("baseline_comparison:{}", criterion.metric),
                    passed: evaluation.passed,
                    detail: evaluation.detail,
                    evidence_id: None,
                });
            }
        }

        // 5. Optional executable command checks and reproducibility.
        for command in &spec.commands {
            let first = execute_command(command).await;
            if let Some(output) = &first.output {
                let stdout_text = String::from_utf8_lossy(&output.stdout);
                let stdout_matches = command
                    .expect_stdout_contains
                    .as_ref()
                    .map(|needle| stdout_text.contains(needle))
                    .unwrap_or(true);
                let exit_matches = output.exit_code == Some(command.expected_exit_code);
                checks.push(VerificationCheck {
                    name: command.name.clone(),
                    passed: output.success == (command.expected_exit_code == 0)
                        && exit_matches
                        && stdout_matches,
                    detail: format!(
                        "exit_code={:?}, expected={}, stdout_matches={}, stdout='{}', stderr='{}'",
                        output.exit_code,
                        command.expected_exit_code,
                        stdout_matches,
                        truncate_for_detail(&stdout_text),
                        truncate_for_detail(&String::from_utf8_lossy(&output.stderr))
                    ),
                    evidence_id: None,
                });
            } else {
                checks.push(VerificationCheck {
                    name: command.name.clone(),
                    passed: false,
                    detail: first
                        .error
                        .clone()
                        .unwrap_or_else(|| "command did not run".into()),
                    evidence_id: None,
                });
            }

            if spec.check_reproducibility {
                let second = execute_command(command).await;
                let check = match (&first.output, &second.output) {
                    (Some(left), Some(right)) => {
                        let same_exit = left.exit_code == right.exit_code;
                        let same_stdout = sha256_hex(&left.stdout) == sha256_hex(&right.stdout);
                        let same_stderr = sha256_hex(&left.stderr) == sha256_hex(&right.stderr);
                        VerificationCheck {
                            name: format!("reproducibility:{}", command.name),
                            passed: same_exit && same_stdout && same_stderr,
                            detail: format!(
                                "same_exit={same_exit}, same_stdout={same_stdout}, \
                                 same_stderr={same_stderr}"
                            ),
                            evidence_id: None,
                        }
                    }
                    _ => VerificationCheck {
                        name: format!("reproducibility:{}", command.name),
                        passed: false,
                        detail: format!(
                            "repeated execution failed: first={:?}, second={:?}",
                            first.error, second.error
                        ),
                        evidence_id: None,
                    },
                };
                checks.push(check);
            }
        }

        if spec.check_reproducibility && spec.commands.is_empty() {
            checks.push(VerificationCheck {
                name: "reproducibility:execution".into(),
                passed: false,
                detail: "no command checks supplied; execution reproducibility not verified".into(),
                evidence_id: None,
            });
        }
        if spec.commands.is_empty() {
            limitations.push("no compilation, unit-test, or executable checks supplied".into());
        }
        if !spec.check_reproducibility {
            limitations.push("reproducibility check not requested".into());
        }
        if spec.acceptance_criteria.is_empty() {
            limitations.push("baseline comparison not requested".into());
        }
        limitations
            .push("a passing verification report is not a universal proof of correctness".into());

        let mut evidence_ids = Vec::new();
        for check in checks.iter_mut() {
            let claim = format!(
                "verification check '{}' {}",
                check.name,
                if check.passed { "passed" } else { "failed" }
            );
            let hash_source = format!("{}|{}|{}", check.name, check.passed, check.detail);
            let mut record = EvidenceRecord::new(
                claim,
                "aiep-verifier",
                "verification",
                sha256_hex(hash_source.as_bytes()),
                if check.passed {
                    VerificationStatus::Verified
                } else {
                    VerificationStatus::Refuted
                },
            )
            .with_correlation(correlation_id);
            record.metadata = json!({
                "artifact_id": spec.artifact.artifact_id,
                "check": check.name,
                "passed": check.passed,
                "detail": check.detail,
                "verifier_version": VERIFIER_VERSION,
            });
            self.ledger.append_evidence(&record).await?;
            check.evidence_id = Some(record.id);
            evidence_ids.push(record.id);
        }

        let passed = !checks.is_empty() && checks.iter().all(|check| check.passed);
        let report = VerificationReport {
            id: new_id(),
            subject: spec.artifact.clone(),
            passed,
            checks,
            evidence: evidence_ids.clone(),
            limitations,
            verifier_version: VERIFIER_VERSION.to_string(),
            correlation_id: Some(correlation_id),
            created_at: utc_now(),
        };
        if let Ok(mut reports) = self.reports.write() {
            reports.insert(report.id, report.clone());
        }

        let failed: Vec<&str> = report
            .checks
            .iter()
            .filter(|check| !check.passed)
            .map(|check| check.name.as_str())
            .collect();
        let event_type = if report.passed {
            EventType::VerificationPassed
        } else {
            EventType::VerificationFailed
        };
        let event = SystemEvent::new(
            event_type,
            "aiep-verifier",
            correlation_id,
            json!({
                "report_id": report.id,
                "artifact_id": spec.artifact.artifact_id,
                "passed": report.passed,
                "checks": report.checks.len(),
                "failed_checks": failed,
                "verifier_version": VERIFIER_VERSION,
            }),
        )
        .with_evidence(evidence_ids);
        self.ledger.append(&event).await?;

        Ok(report)
    }
}
