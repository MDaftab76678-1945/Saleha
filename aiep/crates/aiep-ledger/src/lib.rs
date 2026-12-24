//! Durable event, evidence, outbox, audit and artifact ledgers for AIEP v0.1.
//!
//! Both an in-memory ledger (tests, ephemeral local execution) and a
//! PostgreSQL-backed ledger are provided. The PostgreSQL schema is loaded from
//! `migrations/0001_init.sql` and enforces append-only audit/event tables with
//! database triggers.

use aiep_core::{
    new_id, sha256_hex, utc_now, AiepError, AiepResult, ArtifactId, ArtifactRef, EventId,
    EvidenceId,
};
use aiep_protocol::SystemEvent;
use async_trait::async_trait;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sqlx::postgres::{PgPoolOptions, PgRow};
use sqlx::{PgPool, Row};
use std::collections::{HashMap, HashSet};
use std::sync::RwLock;
use uuid::Uuid;

pub const MIGRATION_SQL: &str = include_str!("../../../migrations/0001_init.sql");

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum VerificationStatus {
    Proposed,
    Supported,
    Verified,
    Refuted,
}

impl VerificationStatus {
    pub fn as_str(&self) -> &'static str {
        match self {
            VerificationStatus::Proposed => "proposed",
            VerificationStatus::Supported => "supported",
            VerificationStatus::Verified => "verified",
            VerificationStatus::Refuted => "refuted",
        }
    }

    pub fn parse(value: &str) -> AiepResult<Self> {
        match value {
            "proposed" => Ok(VerificationStatus::Proposed),
            "supported" => Ok(VerificationStatus::Supported),
            "verified" => Ok(VerificationStatus::Verified),
            "refuted" => Ok(VerificationStatus::Refuted),
            other => Err(AiepError::Ledger(format!(
                "unknown verification status '{other}'"
            ))),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct EvidenceRecord {
    pub id: EvidenceId,
    pub claim: String,
    pub source: String,
    pub kind: String,
    pub content_hash: String,
    #[serde(default)]
    pub artifact: Option<ArtifactRef>,
    pub verification_status: VerificationStatus,
    pub recorded_at: DateTime<Utc>,
    #[serde(default)]
    pub correlation_id: Option<Uuid>,
    #[serde(default)]
    pub metadata: Value,
}

impl EvidenceRecord {
    pub fn new(
        claim: impl Into<String>,
        source: impl Into<String>,
        kind: impl Into<String>,
        content_hash: impl Into<String>,
        verification_status: VerificationStatus,
    ) -> Self {
        Self {
            id: new_id(),
            claim: claim.into(),
            source: source.into(),
            kind: kind.into(),
            content_hash: content_hash.into(),
            artifact: None,
            verification_status,
            recorded_at: utc_now(),
            correlation_id: None,
            metadata: Value::Null,
        }
    }

    pub fn with_artifact(mut self, artifact: ArtifactRef) -> Self {
        self.artifact = Some(artifact);
        self
    }

    pub fn with_correlation(mut self, correlation_id: Uuid) -> Self {
        self.correlation_id = Some(correlation_id);
        self
    }

    pub fn validate(&self) -> AiepResult<()> {
        if self.claim.trim().is_empty() {
            return Err(AiepError::Validation(
                "evidence claim must not be empty".into(),
            ));
        }
        if self.source.trim().is_empty() {
            return Err(AiepError::Validation(
                "evidence source must not be empty".into(),
            ));
        }
        if self.kind.trim().is_empty() {
            return Err(AiepError::Validation(
                "evidence kind must not be empty".into(),
            ));
        }
        if self.content_hash.trim().is_empty() {
            return Err(AiepError::Validation(
                "evidence content_hash must not be empty".into(),
            ));
        }
        if let Some(artifact) = &self.artifact {
            artifact.validate()?;
        }
        Ok(())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OutboxEntry {
    pub event_id: EventId,
    pub enqueued_at: DateTime<Utc>,
    pub published_at: Option<DateTime<Utc>>,
    pub attempts: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct AuditRecord {
    pub id: Uuid,
    pub actor: String,
    pub action: String,
    pub subject: String,
    pub detail: Value,
    pub recorded_at: DateTime<Utc>,
}

impl AuditRecord {
    pub fn new(
        actor: impl Into<String>,
        action: impl Into<String>,
        subject: impl Into<String>,
        detail: Value,
    ) -> Self {
        Self {
            id: new_id(),
            actor: actor.into(),
            action: action.into(),
            subject: subject.into(),
            detail,
            recorded_at: utc_now(),
        }
    }

    pub fn validate(&self) -> AiepResult<()> {
        if self.actor.trim().is_empty() {
            return Err(AiepError::Validation(
                "audit actor must not be empty".into(),
            ));
        }
        if self.action.trim().is_empty() {
            return Err(AiepError::Validation(
                "audit action must not be empty".into(),
            ));
        }
        if self.subject.trim().is_empty() {
            return Err(AiepError::Validation(
                "audit subject must not be empty".into(),
            ));
        }
        Ok(())
    }
}

#[async_trait]
pub trait EventLedger: Send + Sync {
    async fn append(&self, event: &SystemEvent) -> AiepResult<()>;
    async fn save_runtime_snapshot(&self, snapshot: &Value) -> AiepResult<()> {
        let _ = snapshot;
        Err(AiepError::Ledger(
            "runtime snapshots are not supported by this ledger".into(),
        ))
    }
    async fn load_runtime_snapshot(&self) -> AiepResult<Option<Value>> {
        Ok(None)
    }
    async fn append_with_snapshot(&self, event: &SystemEvent, snapshot: &Value) -> AiepResult<()> {
        let _ = (event, snapshot);
        Err(AiepError::Ledger(
            "atomic event and runtime snapshot persistence is not supported by this ledger".into(),
        ))
    }
    /// Atomically append a set of events and publish the matching final runtime snapshot.
    /// Implementations must commit all events/outbox rows and the snapshot, or none.
    async fn append_batch_with_snapshot(
        &self,
        events: &[SystemEvent],
        snapshot: &Value,
    ) -> AiepResult<()> {
        let _ = (events, snapshot);
        Err(AiepError::Ledger(
            "atomic event batch and runtime snapshot persistence is not supported by this ledger".into(),
        ))
    }
    async fn append_with_snapshot_and_audit(
        &self,
        event: &SystemEvent,
        snapshot: &Value,
        audit: &AuditRecord,
    ) -> AiepResult<()> {
        let _ = (event, snapshot, audit);
        Err(AiepError::Ledger(
            "atomic event, snapshot, and audit persistence is not supported by this ledger".into(),
        ))
    }
    async fn get(&self, id: EventId) -> AiepResult<Option<SystemEvent>>;
    async fn list_all(&self) -> AiepResult<Vec<SystemEvent>>;
    async fn list_by_correlation(&self, correlation_id: Uuid) -> AiepResult<Vec<SystemEvent>>;
    async fn list_by_type(&self, event_type: &str) -> AiepResult<Vec<SystemEvent>>;
}

#[async_trait]
pub trait EvidenceLedger: Send + Sync {
    async fn append_evidence(&self, record: &EvidenceRecord) -> AiepResult<()>;
    async fn get_evidence(&self, id: EvidenceId) -> AiepResult<Option<EvidenceRecord>>;
    async fn list_evidence(&self) -> AiepResult<Vec<EvidenceRecord>>;
}

#[async_trait]
pub trait OutboxLedger: Send + Sync {
    async fn pending_outbox(&self, limit: usize) -> AiepResult<Vec<OutboxEntry>>;
    async fn mark_published(&self, event_id: EventId) -> AiepResult<()>;
}

#[async_trait]
pub trait AuditLedger: Send + Sync {
    async fn append_audit(&self, record: &AuditRecord) -> AiepResult<()>;
    async fn list_audit(&self) -> AiepResult<Vec<AuditRecord>>;
}

/// Combined ledger interface consumed by the runtime, verifier and server.
pub trait AiepLedger:
    EventLedger + EvidenceLedger + OutboxLedger + AuditLedger + Send + Sync
{
}

impl<T> AiepLedger for T where
    T: EventLedger + EvidenceLedger + OutboxLedger + AuditLedger + Send + Sync
{
}

fn lock_error() -> AiepError {
    AiepError::Ledger("ledger lock poisoned".into())
}

#[derive(Default)]
struct MemoryState {
    events: Vec<SystemEvent>,
    event_ids: HashMap<EventId, usize>,
    evidence: HashMap<EvidenceId, EvidenceRecord>,
    outbox: HashMap<EventId, OutboxEntry>,
    audit: Vec<AuditRecord>,
    audit_ids: HashMap<Uuid, usize>,
    artifacts: HashMap<ArtifactId, ArtifactRef>,
    runtime_snapshot: Option<Value>,
}

#[derive(Default)]
pub struct InMemoryLedger {
    state: RwLock<MemoryState>,
}

impl InMemoryLedger {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn store_artifact(&self, artifact: &ArtifactRef) -> AiepResult<()> {
        artifact.validate()?;
        let mut state = self.state.write().map_err(|_| lock_error())?;
        state
            .artifacts
            .insert(artifact.artifact_id, artifact.clone());
        Ok(())
    }

    pub fn get_artifact(&self, id: ArtifactId) -> AiepResult<Option<ArtifactRef>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state.artifacts.get(&id).cloned())
    }
}

#[async_trait]
impl EventLedger for InMemoryLedger {
    async fn append(&self, event: &SystemEvent) -> AiepResult<()> {
        event.validate()?;
        let mut state = self.state.write().map_err(|_| lock_error())?;
        if state.event_ids.contains_key(&event.id) {
            return Err(AiepError::Ledger(format!(
                "duplicate event id {}",
                event.id
            )));
        }
        let index = state.events.len();
        state.events.push(event.clone());
        state.event_ids.insert(event.id, index);
        state.outbox.insert(
            event.id,
            OutboxEntry {
                event_id: event.id,
                enqueued_at: event.occurred_at,
                published_at: None,
                attempts: 0,
            },
        );
        Ok(())
    }

    async fn save_runtime_snapshot(&self, snapshot: &Value) -> AiepResult<()> {
        let mut state = self.state.write().map_err(|_| lock_error())?;
        state.runtime_snapshot = Some(snapshot.clone());
        Ok(())
    }
    async fn load_runtime_snapshot(&self) -> AiepResult<Option<Value>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state.runtime_snapshot.clone())
    }
    async fn append_with_snapshot(&self, event: &SystemEvent, snapshot: &Value) -> AiepResult<()> {
        event.validate()?;
        let mut state = self.state.write().map_err(|_| lock_error())?;
        if state.event_ids.contains_key(&event.id) {
            return Err(AiepError::Ledger(format!(
                "duplicate event id {}",
                event.id
            )));
        }
        let index = state.events.len();
        state.events.push(event.clone());
        state.event_ids.insert(event.id, index);
        state.outbox.insert(
            event.id,
            OutboxEntry {
                event_id: event.id,
                enqueued_at: event.occurred_at,
                published_at: None,
                attempts: 0,
            },
        );
        state.runtime_snapshot = Some(snapshot.clone());
        Ok(())
    }

    async fn append_batch_with_snapshot(
        &self,
        events: &[SystemEvent],
        snapshot: &Value,
    ) -> AiepResult<()> {
        for event in events {
            event.validate()?;
        }
        let mut state = self.state.write().map_err(|_| lock_error())?;
        let mut batch_ids = HashSet::with_capacity(events.len());
        for event in events {
            if state.event_ids.contains_key(&event.id) || !batch_ids.insert(event.id) {
                return Err(AiepError::Ledger(format!(
                    "duplicate event id {} in atomic batch",
                    event.id
                )));
            }
        }
        for event in events {
            let index = state.events.len();
            state.events.push(event.clone());
            state.event_ids.insert(event.id, index);
            state.outbox.insert(
                event.id,
                OutboxEntry {
                    event_id: event.id,
                    enqueued_at: event.occurred_at,
                    published_at: None,
                    attempts: 0,
                },
            );
        }
        state.runtime_snapshot = Some(snapshot.clone());
        Ok(())
    }

    async fn append_with_snapshot_and_audit(
        &self,
        event: &SystemEvent,
        snapshot: &Value,
        audit: &AuditRecord,
    ) -> AiepResult<()> {
        event.validate()?;
        audit.validate()?;
        let mut state = self.state.write().map_err(|_| lock_error())?;
        if state.event_ids.contains_key(&event.id) {
            return Err(AiepError::Ledger(format!("duplicate event id {}", event.id)));
        }
        if state.audit_ids.contains_key(&audit.id) {
            return Err(AiepError::Ledger(format!("duplicate audit id {}", audit.id)));
        }
        let index = state.events.len();
        state.events.push(event.clone());
        state.event_ids.insert(event.id, index);
        state.outbox.insert(
            event.id,
            OutboxEntry {
                event_id: event.id,
                enqueued_at: event.occurred_at,
                published_at: None,
                attempts: 0,
            },
        );
        let audit_index = state.audit.len();
        state.audit.push(audit.clone());
        state.audit_ids.insert(audit.id, audit_index);
        state.runtime_snapshot = Some(snapshot.clone());
        Ok(())
    }

    async fn get(&self, id: EventId) -> AiepResult<Option<SystemEvent>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state
            .event_ids
            .get(&id)
            .and_then(|index| state.events.get(*index))
            .cloned())
    }

    async fn list_all(&self) -> AiepResult<Vec<SystemEvent>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state.events.clone())
    }

    async fn list_by_correlation(&self, correlation_id: Uuid) -> AiepResult<Vec<SystemEvent>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state
            .events
            .iter()
            .filter(|event| event.correlation_id == correlation_id)
            .cloned()
            .collect())
    }

    async fn list_by_type(&self, event_type: &str) -> AiepResult<Vec<SystemEvent>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state
            .events
            .iter()
            .filter(|event| event.event_type == event_type)
            .cloned()
            .collect())
    }
}

#[async_trait]
impl EvidenceLedger for InMemoryLedger {
    async fn append_evidence(&self, record: &EvidenceRecord) -> AiepResult<()> {
        record.validate()?;
        let mut state = self.state.write().map_err(|_| lock_error())?;
        if state.evidence.contains_key(&record.id) {
            return Err(AiepError::Ledger(format!(
                "duplicate evidence id {}",
                record.id
            )));
        }
        if let Some(artifact) = &record.artifact {
            state
                .artifacts
                .insert(artifact.artifact_id, artifact.clone());
        }
        state.evidence.insert(record.id, record.clone());
        Ok(())
    }

    async fn get_evidence(&self, id: EvidenceId) -> AiepResult<Option<EvidenceRecord>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state.evidence.get(&id).cloned())
    }

    async fn list_evidence(&self) -> AiepResult<Vec<EvidenceRecord>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        let mut records: Vec<EvidenceRecord> = state.evidence.values().cloned().collect();
        records.sort_by_key(|record| record.recorded_at);
        Ok(records)
    }
}

#[async_trait]
impl OutboxLedger for InMemoryLedger {
    async fn pending_outbox(&self, limit: usize) -> AiepResult<Vec<OutboxEntry>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        let mut entries: Vec<OutboxEntry> = state
            .events
            .iter()
            .filter_map(|event| state.outbox.get(&event.id))
            .filter(|entry| entry.published_at.is_none())
            .cloned()
            .collect();
        entries.sort_by_key(|entry| entry.enqueued_at);
        entries.truncate(limit);
        Ok(entries)
    }

    async fn mark_published(&self, event_id: EventId) -> AiepResult<()> {
        let mut state = self.state.write().map_err(|_| lock_error())?;
        let entry = state
            .outbox
            .get_mut(&event_id)
            .ok_or_else(|| AiepError::NotFound(format!("outbox entry {event_id}")))?;
        entry.attempts += 1;
        if entry.published_at.is_none() {
            entry.published_at = Some(utc_now());
        }
        Ok(())
    }
}

#[async_trait]
impl AuditLedger for InMemoryLedger {
    async fn append_audit(&self, record: &AuditRecord) -> AiepResult<()> {
        record.validate()?;
        let mut state = self.state.write().map_err(|_| lock_error())?;
        if state.audit_ids.contains_key(&record.id) {
            return Err(AiepError::Ledger(format!(
                "duplicate audit id {}",
                record.id
            )));
        }
        let index = state.audit.len();
        state.audit.push(record.clone());
        state.audit_ids.insert(record.id, index);
        Ok(())
    }

    async fn list_audit(&self) -> AiepResult<Vec<AuditRecord>> {
        let state = self.state.read().map_err(|_| lock_error())?;
        Ok(state.audit.clone())
    }
}

// ---------------------------------------------------------------------------
// PostgreSQL ledger
// ---------------------------------------------------------------------------

pub struct PostgresLedger {
    pool: PgPool,
}

fn ledger_err(error: impl std::fmt::Display) -> AiepError {
    AiepError::Ledger(error.to_string())
}

fn row_to_event(row: &PgRow) -> AiepResult<SystemEvent> {
    let id: Uuid = row.try_get("id").map_err(ledger_err)?;
    let correlation_id: Uuid = row.try_get("correlation_id").map_err(ledger_err)?;
    let causation_id: Option<Uuid> = row.try_get("causation_id").map_err(ledger_err)?;
    let producer_id: String = row.try_get("producer_id").map_err(ledger_err)?;
    let event_type: String = row.try_get("event_type").map_err(ledger_err)?;
    let schema_version: i32 = row.try_get("schema_version").map_err(ledger_err)?;
    let occurred_at: DateTime<Utc> = row.try_get("occurred_at").map_err(ledger_err)?;
    let payload: Value = row.try_get("payload").map_err(ledger_err)?;
    let evidence_refs_json: Value = row.try_get("evidence_refs").map_err(ledger_err)?;
    let evidence_refs: Vec<Uuid> =
        serde_json::from_value(evidence_refs_json).map_err(ledger_err)?;
    Ok(SystemEvent {
        id,
        correlation_id,
        causation_id,
        producer_id,
        event_type,
        schema_version: schema_version as u32,
        occurred_at,
        payload,
        evidence_refs,
    })
}

fn row_to_evidence(row: &PgRow) -> AiepResult<EvidenceRecord> {
    let id: Uuid = row.try_get("id").map_err(ledger_err)?;
    let claim: String = row.try_get("claim").map_err(ledger_err)?;
    let source: String = row.try_get("source").map_err(ledger_err)?;
    let kind: String = row.try_get("kind").map_err(ledger_err)?;
    let content_hash: String = row.try_get("content_hash").map_err(ledger_err)?;
    let status_text: String = row.try_get("verification_status").map_err(ledger_err)?;
    let artifact_id: Option<Uuid> = row.try_get("artifact_id").map_err(ledger_err)?;
    let recorded_at: DateTime<Utc> = row.try_get("recorded_at").map_err(ledger_err)?;
    let correlation_id: Option<Uuid> = row.try_get("correlation_id").map_err(ledger_err)?;
    let metadata: Value = row.try_get("metadata").map_err(ledger_err)?;
    let artifact = match artifact_id {
        Some(artifact_id) => {
            let artifact_kind: Option<String> = row.try_get("artifact_kind").map_err(ledger_err)?;
            let location: Option<String> = row.try_get("artifact_location").map_err(ledger_err)?;
            let sha256: Option<String> = row.try_get("artifact_sha256").map_err(ledger_err)?;
            let size_bytes: Option<i64> = row.try_get("artifact_size_bytes").map_err(ledger_err)?;
            Some(ArtifactRef {
                artifact_id,
                kind: artifact_kind.ok_or_else(|| {
                    AiepError::Ledger("artifact kind missing for evidence record".into())
                })?,
                location: location.ok_or_else(|| {
                    AiepError::Ledger("artifact location missing for evidence record".into())
                })?,
                sha256: sha256.ok_or_else(|| {
                    AiepError::Ledger("artifact sha256 missing for evidence record".into())
                })?,
                size_bytes: size_bytes.unwrap_or_default() as u64,
            })
        }
        None => None,
    };
    Ok(EvidenceRecord {
        id,
        claim,
        source,
        kind,
        content_hash,
        artifact,
        verification_status: VerificationStatus::parse(&status_text)?,
        recorded_at,
        correlation_id,
        metadata,
    })
}

const EVIDENCE_SELECT: &str = "SELECT e.id, e.claim, e.source, e.kind, e.content_hash, \
    e.verification_status, e.artifact_id, e.recorded_at, e.correlation_id, e.metadata, \
    a.kind AS artifact_kind, a.location AS artifact_location, a.sha256 AS artifact_sha256, \
    a.size_bytes AS artifact_size_bytes \
    FROM evidence_records e LEFT JOIN artifacts a ON a.id = e.artifact_id";

impl PostgresLedger {
    pub async fn connect(database_url: &str) -> AiepResult<Self> {
        let pool = PgPoolOptions::new()
            .max_connections(8)
            .connect(database_url)
            .await
            .map_err(ledger_err)?;
        Ok(Self { pool })
    }

    pub fn from_pool(pool: PgPool) -> Self {
        Self { pool }
    }

    pub fn pool(&self) -> &PgPool {
        &self.pool
    }

    /// Apply the versioned SQL migration. Safe to call repeatedly.
    pub async fn run_migrations(&self) -> AiepResult<()> {
        sqlx::raw_sql(MIGRATION_SQL)
            .execute(&self.pool)
            .await
            .map_err(ledger_err)?;
        Ok(())
    }

    pub async fn upsert_artifact(&self, artifact: &ArtifactRef) -> AiepResult<()> {
        artifact.validate()?;
        sqlx::query(
            "INSERT INTO artifacts (id, kind, location, sha256, size_bytes, created_at) \
             VALUES ($1, $2, $3, $4, $5, $6) \
             ON CONFLICT (id) DO NOTHING",
        )
        .bind(artifact.artifact_id)
        .bind(&artifact.kind)
        .bind(&artifact.location)
        .bind(&artifact.sha256)
        .bind(artifact.size_bytes as i64)
        .bind(utc_now())
        .execute(&self.pool)
        .await
        .map_err(ledger_err)?;
        Ok(())
    }

    pub async fn get_artifact(&self, id: ArtifactId) -> AiepResult<Option<ArtifactRef>> {
        let row = sqlx::query(
            "SELECT id, kind, location, sha256, size_bytes FROM artifacts WHERE id = $1",
        )
        .bind(id)
        .fetch_optional(&self.pool)
        .await
        .map_err(ledger_err)?;
        match row {
            Some(row) => Ok(Some(ArtifactRef {
                artifact_id: row.try_get("id").map_err(ledger_err)?,
                kind: row.try_get("kind").map_err(ledger_err)?,
                location: row.try_get("location").map_err(ledger_err)?,
                sha256: row.try_get("sha256").map_err(ledger_err)?,
                size_bytes: row.try_get::<i64, _>("size_bytes").map_err(ledger_err)? as u64,
            })),
            None => Ok(None),
        }
    }

    pub async fn record_verification_report(
        &self,
        id: Uuid,
        subject_artifact_id: ArtifactId,
        passed: bool,
        verifier_version: &str,
        report: &Value,
    ) -> AiepResult<()> {
        sqlx::query(
            "INSERT INTO verification_reports \
             (id, subject_artifact_id, passed, verifier_version, report, created_at) \
             VALUES ($1, $2, $3, $4, $5, $6)",
        )
        .bind(id)
        .bind(subject_artifact_id)
        .bind(passed)
        .bind(verifier_version)
        .bind(report)
        .bind(utc_now())
        .execute(&self.pool)
        .await
        .map_err(ledger_err)?;
        Ok(())
    }
}

#[async_trait]
impl EventLedger for PostgresLedger {
    async fn append(&self, event: &SystemEvent) -> AiepResult<()> {
        event.validate()?;
        let evidence_refs = serde_json::to_value(&event.evidence_refs).map_err(ledger_err)?;
        let mut transaction = self.pool.begin().await.map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO system_events \
             (id, correlation_id, causation_id, producer_id, event_type, schema_version, \
              occurred_at, payload, evidence_refs) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
        )
        .bind(event.id)
        .bind(event.correlation_id)
        .bind(event.causation_id)
        .bind(&event.producer_id)
        .bind(&event.event_type)
        .bind(event.schema_version as i32)
        .bind(event.occurred_at)
        .bind(&event.payload)
        .bind(evidence_refs)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO event_outbox (event_id, enqueued_at, attempts) VALUES ($1, $2, 0)",
        )
        .bind(event.id)
        .bind(event.occurred_at)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        transaction.commit().await.map_err(ledger_err)?;
        Ok(())
    }

    async fn save_runtime_snapshot(&self, snapshot: &Value) -> AiepResult<()> {
        sqlx::query(
            "INSERT INTO runtime_snapshots (snapshot_key, snapshot, updated_at) \
             VALUES ('primary', $1, NOW()) ON CONFLICT (snapshot_key) \
             DO UPDATE SET snapshot = EXCLUDED.snapshot, updated_at = EXCLUDED.updated_at",
        )
        .bind(snapshot)
        .execute(&self.pool)
        .await
        .map_err(ledger_err)?;
        Ok(())
    }

    async fn load_runtime_snapshot(&self) -> AiepResult<Option<Value>> {
        let row =
            sqlx::query("SELECT snapshot FROM runtime_snapshots WHERE snapshot_key = 'primary'")
                .fetch_optional(&self.pool)
                .await
                .map_err(ledger_err)?;
        row.map(|value| value.try_get("snapshot").map_err(ledger_err))
            .transpose()
    }

    async fn append_with_snapshot(&self, event: &SystemEvent, snapshot: &Value) -> AiepResult<()> {
        event.validate()?;
        let evidence_refs = serde_json::to_value(&event.evidence_refs).map_err(ledger_err)?;
        let mut transaction = self.pool.begin().await.map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO system_events \
             (id, correlation_id, causation_id, producer_id, event_type, schema_version, \
              occurred_at, payload, evidence_refs) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
        )
        .bind(event.id)
        .bind(event.correlation_id)
        .bind(event.causation_id)
        .bind(&event.producer_id)
        .bind(&event.event_type)
        .bind(event.schema_version as i32)
        .bind(event.occurred_at)
        .bind(&event.payload)
        .bind(evidence_refs)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO event_outbox (event_id, enqueued_at, attempts) \
             VALUES ($1, $2, 0)",
        )
        .bind(event.id)
        .bind(event.occurred_at)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO runtime_snapshots (snapshot_key, snapshot, updated_at) \
             VALUES ('primary', $1, NOW()) ON CONFLICT (snapshot_key) \
             DO UPDATE SET snapshot = EXCLUDED.snapshot, updated_at = EXCLUDED.updated_at",
        )
        .bind(snapshot)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        transaction.commit().await.map_err(ledger_err)?;
        Ok(())
    }

    async fn append_batch_with_snapshot(
        &self,
        events: &[SystemEvent],
        snapshot: &Value,
    ) -> AiepResult<()> {
        for event in events {
            event.validate()?;
        }
        let mut seen = HashSet::with_capacity(events.len());
        for event in events {
            if !seen.insert(event.id) {
                return Err(AiepError::Ledger(format!(
                    "duplicate event id {} in atomic batch",
                    event.id
                )));
            }
        }
        let mut transaction = self.pool.begin().await.map_err(ledger_err)?;
        for event in events {
            let evidence_refs = serde_json::to_value(&event.evidence_refs).map_err(ledger_err)?;
            sqlx::query(
                "INSERT INTO system_events \
                 (id, correlation_id, causation_id, producer_id, event_type, schema_version, \
                  occurred_at, payload, evidence_refs) \
                 VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
            )
            .bind(event.id)
            .bind(event.correlation_id)
            .bind(event.causation_id)
            .bind(&event.producer_id)
            .bind(&event.event_type)
            .bind(event.schema_version as i32)
            .bind(event.occurred_at)
            .bind(&event.payload)
            .bind(evidence_refs)
            .execute(&mut *transaction)
            .await
            .map_err(ledger_err)?;
            sqlx::query(
                "INSERT INTO event_outbox (event_id, enqueued_at, attempts) VALUES ($1, $2, 0)",
            )
            .bind(event.id)
            .bind(event.occurred_at)
            .execute(&mut *transaction)
            .await
            .map_err(ledger_err)?;
        }
        sqlx::query(
            "INSERT INTO runtime_snapshots (snapshot_key, snapshot, updated_at) \
             VALUES ('primary', $1, NOW()) ON CONFLICT (snapshot_key) \
             DO UPDATE SET snapshot = EXCLUDED.snapshot, updated_at = EXCLUDED.updated_at",
        )
        .bind(snapshot)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        transaction.commit().await.map_err(ledger_err)?;
        Ok(())
    }

    async fn append_with_snapshot_and_audit(
        &self,
        event: &SystemEvent,
        snapshot: &Value,
        audit: &AuditRecord,
    ) -> AiepResult<()> {
        event.validate()?;
        audit.validate()?;
        let evidence_refs = serde_json::to_value(&event.evidence_refs).map_err(ledger_err)?;
        let mut transaction = self.pool.begin().await.map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO system_events \
             (id, correlation_id, causation_id, producer_id, event_type, schema_version, \
              occurred_at, payload, evidence_refs) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
        )
        .bind(event.id)
        .bind(event.correlation_id)
        .bind(event.causation_id)
        .bind(&event.producer_id)
        .bind(&event.event_type)
        .bind(event.schema_version as i32)
        .bind(event.occurred_at)
        .bind(&event.payload)
        .bind(evidence_refs)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO event_outbox (event_id, enqueued_at, attempts) VALUES ($1, $2, 0)",
        )
        .bind(event.id)
        .bind(event.occurred_at)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO runtime_snapshots (snapshot_key, snapshot, updated_at) \
             VALUES ('primary', $1, NOW()) ON CONFLICT (snapshot_key) \
             DO UPDATE SET snapshot = EXCLUDED.snapshot, updated_at = EXCLUDED.updated_at",
        )
        .bind(snapshot)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        sqlx::query(
            "INSERT INTO audit_records (id, actor, action, subject, detail, recorded_at) \
             VALUES ($1, $2, $3, $4, $5, $6)",
        )
        .bind(audit.id)
        .bind(&audit.actor)
        .bind(&audit.action)
        .bind(&audit.subject)
        .bind(&audit.detail)
        .bind(audit.recorded_at)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        transaction.commit().await.map_err(ledger_err)?;
        Ok(())
    }

    async fn get(&self, id: EventId) -> AiepResult<Option<SystemEvent>> {
        let row = sqlx::query("SELECT * FROM system_events WHERE id = $1")
            .bind(id)
            .fetch_optional(&self.pool)
            .await
            .map_err(ledger_err)?;
        row.as_ref().map(row_to_event).transpose()
    }

    async fn list_all(&self) -> AiepResult<Vec<SystemEvent>> {
        let rows = sqlx::query("SELECT * FROM system_events ORDER BY occurred_at ASC, id ASC")
            .fetch_all(&self.pool)
            .await
            .map_err(ledger_err)?;
        rows.iter().map(row_to_event).collect()
    }

    async fn list_by_correlation(&self, correlation_id: Uuid) -> AiepResult<Vec<SystemEvent>> {
        let rows = sqlx::query(
            "SELECT * FROM system_events WHERE correlation_id = $1 \
             ORDER BY occurred_at ASC, id ASC",
        )
        .bind(correlation_id)
        .fetch_all(&self.pool)
        .await
        .map_err(ledger_err)?;
        rows.iter().map(row_to_event).collect()
    }

    async fn list_by_type(&self, event_type: &str) -> AiepResult<Vec<SystemEvent>> {
        let rows = sqlx::query(
            "SELECT * FROM system_events WHERE event_type = $1 ORDER BY occurred_at ASC, id ASC",
        )
        .bind(event_type)
        .fetch_all(&self.pool)
        .await
        .map_err(ledger_err)?;
        rows.iter().map(row_to_event).collect()
    }
}

#[async_trait]
impl EvidenceLedger for PostgresLedger {
    async fn append_evidence(&self, record: &EvidenceRecord) -> AiepResult<()> {
        record.validate()?;
        let mut transaction = self.pool.begin().await.map_err(ledger_err)?;
        if let Some(artifact) = &record.artifact {
            sqlx::query(
                "INSERT INTO artifacts (id, kind, location, sha256, size_bytes, created_at) \
                 VALUES ($1, $2, $3, $4, $5, $6) ON CONFLICT (id) DO NOTHING",
            )
            .bind(artifact.artifact_id)
            .bind(&artifact.kind)
            .bind(&artifact.location)
            .bind(&artifact.sha256)
            .bind(artifact.size_bytes as i64)
            .bind(record.recorded_at)
            .execute(&mut *transaction)
            .await
            .map_err(ledger_err)?;
        }
        sqlx::query(
            "INSERT INTO evidence_records \
             (id, claim, source, kind, content_hash, verification_status, artifact_id, \
              recorded_at, correlation_id, metadata) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)",
        )
        .bind(record.id)
        .bind(&record.claim)
        .bind(&record.source)
        .bind(&record.kind)
        .bind(&record.content_hash)
        .bind(record.verification_status.as_str())
        .bind(
            record
                .artifact
                .as_ref()
                .map(|artifact| artifact.artifact_id),
        )
        .bind(record.recorded_at)
        .bind(record.correlation_id)
        .bind(&record.metadata)
        .execute(&mut *transaction)
        .await
        .map_err(ledger_err)?;
        transaction.commit().await.map_err(ledger_err)?;
        Ok(())
    }

    async fn get_evidence(&self, id: EvidenceId) -> AiepResult<Option<EvidenceRecord>> {
        let query = format!("{EVIDENCE_SELECT} WHERE e.id = $1");
        let row = sqlx::query(&query)
            .bind(id)
            .fetch_optional(&self.pool)
            .await
            .map_err(ledger_err)?;
        row.as_ref().map(row_to_evidence).transpose()
    }

    async fn list_evidence(&self) -> AiepResult<Vec<EvidenceRecord>> {
        let query = format!("{EVIDENCE_SELECT} ORDER BY e.recorded_at ASC, e.id ASC");
        let rows = sqlx::query(&query)
            .fetch_all(&self.pool)
            .await
            .map_err(ledger_err)?;
        rows.iter().map(row_to_evidence).collect()
    }
}

#[async_trait]
impl OutboxLedger for PostgresLedger {
    async fn pending_outbox(&self, limit: usize) -> AiepResult<Vec<OutboxEntry>> {
        let rows = sqlx::query(
            "SELECT event_id, enqueued_at, published_at, attempts FROM event_outbox \
             WHERE published_at IS NULL ORDER BY enqueued_at ASC, event_id ASC LIMIT $1",
        )
        .bind(limit as i64)
        .fetch_all(&self.pool)
        .await
        .map_err(ledger_err)?;
        let mut entries = Vec::new();
        for row in rows {
            let attempts: i32 = row.try_get("attempts").map_err(ledger_err)?;
            entries.push(OutboxEntry {
                event_id: row.try_get("event_id").map_err(ledger_err)?,
                enqueued_at: row.try_get("enqueued_at").map_err(ledger_err)?,
                published_at: row.try_get("published_at").map_err(ledger_err)?,
                attempts: attempts as u32,
            });
        }
        Ok(entries)
    }

    async fn mark_published(&self, event_id: EventId) -> AiepResult<()> {
        let result = sqlx::query(
            "UPDATE event_outbox SET published_at = COALESCE(published_at, $2), \
             attempts = attempts + 1 WHERE event_id = $1",
        )
        .bind(event_id)
        .bind(utc_now())
        .execute(&self.pool)
        .await
        .map_err(ledger_err)?;
        if result.rows_affected() == 0 {
            return Err(AiepError::NotFound(format!("outbox entry {event_id}")));
        }
        Ok(())
    }
}

#[async_trait]
impl AuditLedger for PostgresLedger {
    async fn append_audit(&self, record: &AuditRecord) -> AiepResult<()> {
        record.validate()?;
        sqlx::query(
            "INSERT INTO audit_records (id, actor, action, subject, detail, recorded_at) \
             VALUES ($1, $2, $3, $4, $5, $6)",
        )
        .bind(record.id)
        .bind(&record.actor)
        .bind(&record.action)
        .bind(&record.subject)
        .bind(&record.detail)
        .bind(record.recorded_at)
        .execute(&self.pool)
        .await
        .map_err(ledger_err)?;
        Ok(())
    }

    async fn list_audit(&self) -> AiepResult<Vec<AuditRecord>> {
        let rows = sqlx::query("SELECT * FROM audit_records ORDER BY recorded_at ASC, id ASC")
            .fetch_all(&self.pool)
            .await
            .map_err(ledger_err)?;
        let mut records = Vec::new();
        for row in rows {
            let id: Uuid = row.try_get("id").map_err(ledger_err)?;
            let detail: Value = row.try_get("detail").map_err(ledger_err)?;
            records.push(AuditRecord {
                id,
                actor: row.try_get("actor").map_err(ledger_err)?,
                action: row.try_get("action").map_err(ledger_err)?,
                subject: row.try_get("subject").map_err(ledger_err)?,
                detail,
                recorded_at: row.try_get("recorded_at").map_err(ledger_err)?,
            });
        }
        Ok(records)
    }
}

/// Helper used by tests and the verifier to bind evidence to artifact content.
pub fn hash_bytes(bytes: &[u8]) -> String {
    sha256_hex(bytes)
}

#[cfg(test)]
mod tests {
    use super::*;
    use aiep_protocol::EventType;
    use serde_json::json;

    #[tokio::test]
    async fn in_memory_event_evidence_outbox_and_audit_roundtrip() {
        let ledger = InMemoryLedger::new();
        let correlation = new_id();
        let event = SystemEvent::new(
            EventType::TaskCreated,
            "test-producer",
            correlation,
            json!({"task_id": new_id()}),
        );
        ledger.append(&event).await.unwrap();
        assert_eq!(ledger.get(event.id).await.unwrap().unwrap(), event);
        assert_eq!(
            ledger.list_by_correlation(correlation).await.unwrap().len(),
            1
        );
        assert_eq!(ledger.list_by_type("task.created").await.unwrap().len(), 1);
        assert!(
            ledger.append(&event).await.is_err(),
            "duplicate event id must fail"
        );

        let pending = ledger.pending_outbox(10).await.unwrap();
        assert_eq!(pending.len(), 1);
        assert_eq!(pending[0].event_id, event.id);
        ledger.mark_published(event.id).await.unwrap();
        assert!(ledger.pending_outbox(10).await.unwrap().is_empty());
        assert_eq!(ledger.pending_outbox(10).await.unwrap().len(), 0);

        let artifact = ArtifactRef::from_bytes("json", "artifact.json", b"{\"ok\":true}");
        let evidence = EvidenceRecord::new(
            "config is valid",
            "unit-test",
            "test",
            hash_bytes(b"{\"ok\":true}"),
            VerificationStatus::Verified,
        )
        .with_artifact(artifact)
        .with_correlation(correlation);
        ledger.append_evidence(&evidence).await.unwrap();
        assert_eq!(
            ledger.get_evidence(evidence.id).await.unwrap().unwrap(),
            evidence
        );
        assert_eq!(ledger.list_evidence().await.unwrap().len(), 1);

        let audit = AuditRecord::new("tester", "authorize", "task:1", json!({"reason": "ok"}));
        ledger.append_audit(&audit).await.unwrap();
        assert_eq!(ledger.list_audit().await.unwrap(), vec![audit]);
    }

    #[tokio::test]
    async fn event_snapshot_and_audit_commit_as_one_memory_ledger_operation() {
        let ledger = InMemoryLedger::new();
        let correlation = new_id();
        let event = SystemEvent::new(
            EventType::TaskAuthorized,
            "aiep-runtime",
            correlation,
            json!({"task_id": new_id()}),
        );
        let audit = AuditRecord::new(
            "operator",
            "task.authorize",
            "task:test",
            json!({"reason": "approved"}),
        );
        let snapshot = json!({"tasks": {"task:test": "AUTHORIZED"}});

        ledger
            .append_with_snapshot_and_audit(&event, &snapshot, &audit)
            .await
            .unwrap();

        assert_eq!(ledger.get(event.id).await.unwrap(), Some(event.clone()));
        assert_eq!(ledger.list_audit().await.unwrap(), vec![audit.clone()]);
        assert_eq!(ledger.load_runtime_snapshot().await.unwrap(), Some(snapshot.clone()));
        let pending = ledger.pending_outbox(10).await.unwrap();
        assert_eq!(pending.len(), 1);
        assert_eq!(pending[0].event_id, event.id);

        // A duplicate audit identifier must reject the whole operation: the
        // second event and snapshot must not become visible independently.
        let rejected_event = SystemEvent::new(
            EventType::TaskAuthorized,
            "aiep-runtime",
            correlation,
            json!({"task_id": new_id()}),
        );
        assert!(ledger
            .append_with_snapshot_and_audit(
                &rejected_event,
                &json!({"tasks": {"replacement": true}}),
                &audit,
            )
            .await
            .is_err());
        assert_eq!(ledger.get(rejected_event.id).await.unwrap(), None);
        assert_eq!(ledger.list_audit().await.unwrap(), vec![audit]);
        assert_eq!(ledger.load_runtime_snapshot().await.unwrap(), Some(snapshot));
        assert_eq!(ledger.pending_outbox(10).await.unwrap().len(), 1);
    }

    #[tokio::test]
    async fn event_batch_rejects_duplicate_ids_without_publishing_partial_state() {
        let ledger = InMemoryLedger::new();
        let event = SystemEvent::new(
            EventType::TaskFailed,
            "aiep-runtime",
            new_id(),
            json!({"task_id": new_id()}),
        );
        let before = json!({"version": 1});
        ledger.save_runtime_snapshot(&before).await.unwrap();

        let result = ledger
            .append_batch_with_snapshot(&[event.clone(), event.clone()], &json!({"version": 2}))
            .await;
        assert!(result.is_err());
        assert!(ledger.list_all().await.unwrap().is_empty());
        assert!(ledger.pending_outbox(10).await.unwrap().is_empty());
        assert_eq!(ledger.load_runtime_snapshot().await.unwrap(), Some(before));
    }

    #[tokio::test]
    async fn invalid_or_duplicate_records_are_rejected() {
        let ledger = InMemoryLedger::new();
        let mut bad_event = SystemEvent::new(EventType::TaskCreated, "", new_id(), json!({}));
        assert!(ledger.append(&bad_event).await.is_err());
        bad_event.producer_id = "producer".into();
        bad_event.event_type = "bogus.event".into();
        assert!(ledger.append(&bad_event).await.is_err());

        let bad_evidence = EvidenceRecord::new(
            "",
            "source",
            "test",
            hash_bytes(b"x"),
            VerificationStatus::Proposed,
        );
        assert!(ledger.append_evidence(&bad_evidence).await.is_err());

        let bad_audit = AuditRecord::new("", "action", "subject", Value::Null);
        assert!(ledger.append_audit(&bad_audit).await.is_err());
        assert!(ledger.mark_published(new_id()).await.is_err());
    }

    #[tokio::test]
    #[ignore = "requires a PostgreSQL server in AIEP_TEST_DATABASE_URL"]
    async fn postgres_ledger_applies_migrations_and_enforces_append_only() {
        let database_url = std::env::var("AIEP_TEST_DATABASE_URL")
            .expect("AIEP_TEST_DATABASE_URL must be set for PostgreSQL tests");
        let ledger = PostgresLedger::connect(&database_url).await.unwrap();
        ledger.run_migrations().await.unwrap();
        ledger.run_migrations().await.unwrap();

        // Verify every required v0.1 table exists physically.
        let expected_tables = [
            "projects",
            "components",
            "component_versions",
            "agents",
            "agent_capabilities",
            "tasks",
            "task_dependencies",
            "task_attempts",
            "system_events",
            "event_outbox",
            "experiments",
            "experiment_runs",
            "experiment_metrics",
            "artifacts",
            "artifact_versions",
            "knowledge_claims",
            "evidence_records",
            "evaluations",
            "verification_reports",
            "architecture_candidates",
            "evolution_records",
            "approvals",
            "resource_usage",
            "audit_records",
            "runtime_snapshots",
        ];
        for table in expected_tables {
            let exists: Option<i32> = sqlx::query_scalar(
                "SELECT 1 FROM information_schema.tables \
                 WHERE table_schema = 'public' AND table_name = $1",
            )
            .bind(table)
            .fetch_optional(&ledger.pool)
            .await
            .unwrap();
            assert!(exists.is_some(), "missing table {table}");
        }

        let correlation = new_id();
        let event = SystemEvent::new(
            EventType::ExperimentCompleted,
            "pg-test",
            correlation,
            json!({"experiment_id": new_id()}),
        );
        ledger.append(&event).await.unwrap();
        assert_eq!(ledger.get(event.id).await.unwrap().unwrap(), event);
        assert_eq!(
            ledger.list_by_correlation(correlation).await.unwrap().len(),
            1
        );
        let pending = ledger.pending_outbox(100).await.unwrap();
        assert!(pending.iter().any(|entry| entry.event_id == event.id));
        ledger.mark_published(event.id).await.unwrap();
        let pending_after = ledger.pending_outbox(100).await.unwrap();
        assert!(!pending_after.iter().any(|entry| entry.event_id == event.id));

        // A successful batch publishes both events and the matching snapshot.
        let batch_correlation = new_id();
        let batch_events = vec![
            SystemEvent::new(
                EventType::TaskFailed,
                "pg-test",
                batch_correlation,
                json!({"task_id": new_id(), "batch_index": 0}),
            ),
            SystemEvent::new(
                EventType::TaskFailed,
                "pg-test",
                batch_correlation,
                json!({"task_id": new_id(), "batch_index": 1}),
            ),
        ];
        let batch_snapshot = json!({"batch": batch_correlation});
        ledger
            .append_batch_with_snapshot(&batch_events, &batch_snapshot)
            .await
            .unwrap();
        assert_eq!(ledger.list_by_correlation(batch_correlation).await.unwrap().len(), 2);
        assert_eq!(
            ledger.load_runtime_snapshot().await.unwrap(),
            Some(batch_snapshot.clone())
        );

        // A conflict on the second event must roll back the first event and snapshot.
        let first_candidate = SystemEvent::new(
            EventType::TaskFailed,
            "pg-test",
            batch_correlation,
            json!({"task_id": new_id(), "batch_index": "must-rollback"}),
        );
        assert!(ledger
            .append_batch_with_snapshot(
                &[first_candidate.clone(), event.clone()],
                &json!({"batch": "must-not-publish"}),
            )
            .await
            .is_err());
        assert_eq!(ledger.get(first_candidate.id).await.unwrap(), None);
        assert_eq!(
            ledger.load_runtime_snapshot().await.unwrap(),
            Some(batch_snapshot)
        );

        let artifact = ArtifactRef::from_bytes("json", "pg-artifact.json", b"{\"pg\":true}");
        let evidence = EvidenceRecord::new(
            "postgres persisted this evidence",
            "postgres-test",
            "integration",
            hash_bytes(b"{\"pg\":true}"),
            VerificationStatus::Verified,
        )
        .with_artifact(artifact.clone())
        .with_correlation(correlation);
        ledger.append_evidence(&evidence).await.unwrap();
        let loaded = ledger.get_evidence(evidence.id).await.unwrap().unwrap();
        assert_eq!(loaded, evidence);
        assert_eq!(
            ledger
                .get_artifact(artifact.artifact_id)
                .await
                .unwrap()
                .unwrap(),
            artifact
        );

        let audit = AuditRecord::new("pg-tester", "verify", "artifact:1", json!({"ok": true}));
        ledger.append_audit(&audit).await.unwrap();
        assert!(ledger
            .list_audit()
            .await
            .unwrap()
            .iter()
            .any(|item| item.id == audit.id));

        // Append-only trigger must physically block mutation.
        let update_result =
            sqlx::query("UPDATE audit_records SET actor = 'tampered' WHERE id = $1")
                .bind(audit.id)
                .execute(&ledger.pool)
                .await;
        assert!(update_result.is_err(), "audit_records must be append-only");
    }
}
