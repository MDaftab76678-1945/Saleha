-- AIEP v0.1 initial PostgreSQL schema.
-- All identifiers are UUIDs; timestamps are timezone-aware.

CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS components (
    id UUID PRIMARY KEY,
    project_id UUID REFERENCES projects(id),
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS component_versions (
    id UUID PRIMARY KEY,
    component_id UUID NOT NULL REFERENCES components(id),
    version TEXT NOT NULL,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (component_id, version)
);

CREATE TABLE IF NOT EXISTS agents (
    id UUID PRIMARY KEY,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT,
    resource_limits JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_capabilities (
    agent_id UUID NOT NULL REFERENCES agents(id),
    capability_id UUID NOT NULL,
    capability_version TEXT NOT NULL,
    PRIMARY KEY (agent_id, capability_id, capability_version)
);

CREATE TABLE IF NOT EXISTS tasks (
    id UUID PRIMARY KEY,
    title TEXT NOT NULL,
    objective TEXT NOT NULL,
    constraints JSONB NOT NULL DEFAULT '[]'::jsonb,
    priority INTEGER NOT NULL DEFAULT 128,
    deadline TIMESTAMPTZ,
    resource_budget JSONB NOT NULL,
    status TEXT NOT NULL,
    correlation_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_status_priority ON tasks(status, priority);
CREATE INDEX IF NOT EXISTS idx_tasks_correlation_id ON tasks(correlation_id);

CREATE TABLE IF NOT EXISTS task_dependencies (
    task_id UUID NOT NULL REFERENCES tasks(id),
    depends_on_task_id UUID NOT NULL REFERENCES tasks(id),
    PRIMARY KEY (task_id, depends_on_task_id)
);

CREATE TABLE IF NOT EXISTS task_attempts (
    id UUID PRIMARY KEY,
    task_id UUID NOT NULL REFERENCES tasks(id),
    attempt_number INTEGER NOT NULL,
    agent_id UUID NOT NULL,
    status TEXT NOT NULL,
    lease_id UUID,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    UNIQUE (task_id, attempt_number)
);

CREATE TABLE IF NOT EXISTS artifacts (
    id UUID PRIMARY KEY,
    kind TEXT NOT NULL,
    location TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS artifact_versions (
    id UUID PRIMARY KEY,
    artifact_id UUID NOT NULL REFERENCES artifacts(id),
    version TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE (artifact_id, version)
);

CREATE TABLE IF NOT EXISTS system_events (
    id UUID PRIMARY KEY,
    correlation_id UUID NOT NULL,
    causation_id UUID,
    producer_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    schema_version INTEGER NOT NULL,
    occurred_at TIMESTAMPTZ NOT NULL,
    payload JSONB NOT NULL,
    evidence_refs JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_system_events_correlation_id ON system_events(correlation_id);
CREATE INDEX IF NOT EXISTS idx_system_events_event_type ON system_events(event_type);

CREATE TABLE IF NOT EXISTS event_outbox (
    event_id UUID PRIMARY KEY REFERENCES system_events(id),
    enqueued_at TIMESTAMPTZ NOT NULL,
    published_at TIMESTAMPTZ,
    attempts INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_event_outbox_pending ON event_outbox(published_at, enqueued_at);

CREATE TABLE IF NOT EXISTS experiments (
    id UUID PRIMARY KEY,
    hypothesis TEXT NOT NULL,
    baseline_artifact_id UUID NOT NULL,
    candidate_artifact_id UUID NOT NULL,
    protocol TEXT NOT NULL,
    variables JSONB NOT NULL DEFAULT '[]'::jsonb,
    acceptance_criteria JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS experiment_runs (
    id UUID PRIMARY KEY,
    experiment_id UUID NOT NULL REFERENCES experiments(id),
    role TEXT NOT NULL,
    metrics JSONB NOT NULL DEFAULT '[]'::jsonb,
    reproducibility_hash TEXT NOT NULL,
    environment JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS experiment_metrics (
    run_id UUID NOT NULL REFERENCES experiment_runs(id),
    name TEXT NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    unit TEXT,
    PRIMARY KEY (run_id, name)
);

CREATE TABLE IF NOT EXISTS knowledge_claims (
    id UUID PRIMARY KEY,
    claim TEXT NOT NULL,
    status TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence_records (
    id UUID PRIMARY KEY,
    claim TEXT NOT NULL,
    source TEXT NOT NULL,
    kind TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    artifact_id UUID REFERENCES artifacts(id),
    recorded_at TIMESTAMPTZ NOT NULL,
    correlation_id UUID,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_evidence_records_correlation_id ON evidence_records(correlation_id);

CREATE TABLE IF NOT EXISTS evaluations (
    id UUID PRIMARY KEY,
    subject_kind TEXT NOT NULL,
    subject_ref TEXT NOT NULL,
    score DOUBLE PRECISION NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS verification_reports (
    id UUID PRIMARY KEY,
    subject_artifact_id UUID NOT NULL,
    passed BOOLEAN NOT NULL,
    verifier_version TEXT NOT NULL,
    report JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_verification_reports_subject ON verification_reports(subject_artifact_id);

CREATE TABLE IF NOT EXISTS architecture_candidates (
    id UUID PRIMARY KEY,
    parent_version TEXT NOT NULL,
    candidate_version TEXT NOT NULL,
    change_spec JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS evolution_records (
    id UUID PRIMARY KEY,
    candidate_id UUID NOT NULL REFERENCES architecture_candidates(id),
    decision TEXT NOT NULL,
    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    id UUID PRIMARY KEY,
    subject_kind TEXT NOT NULL,
    subject_ref TEXT NOT NULL,
    actor TEXT NOT NULL,
    decision TEXT NOT NULL,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS resource_usage (
    id UUID PRIMARY KEY,
    task_id UUID,
    agent_id UUID,
    cpu_ms BIGINT NOT NULL DEFAULT 0,
    memory_mb BIGINT NOT NULL DEFAULT 0,
    tokens BIGINT NOT NULL DEFAULT 0,
    cost_units DOUBLE PRECISION NOT NULL DEFAULT 0,
    recorded_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_records (
    id UUID PRIMARY KEY,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    subject TEXT NOT NULL,
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    recorded_at TIMESTAMPTZ NOT NULL
);

-- Append-only enforcement for immutable ledgers.
CREATE OR REPLACE FUNCTION aiep_forbid_mutation() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'append-only table % cannot be modified', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS system_events_append_only ON system_events;
CREATE TRIGGER system_events_append_only
    BEFORE UPDATE OR DELETE ON system_events
    FOR EACH ROW EXECUTE FUNCTION aiep_forbid_mutation();

DROP TRIGGER IF EXISTS audit_records_append_only ON audit_records;
CREATE TRIGGER audit_records_append_only
    BEFORE UPDATE OR DELETE ON audit_records
    FOR EACH ROW EXECUTE FUNCTION aiep_forbid_mutation();


-- Single authoritative runtime snapshot, committed atomically with each event.
CREATE TABLE IF NOT EXISTS runtime_snapshots (
    snapshot_key TEXT PRIMARY KEY,
    snapshot JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT runtime_snapshots_primary_key CHECK (snapshot_key = 'primary')
);
