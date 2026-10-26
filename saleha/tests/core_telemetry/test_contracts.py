"""Tests for saleha.core.telemetry typed contracts and protocol adherence."""
from __future__ import annotations

import pytest

from saleha.core.telemetry import (
    AuditLog,
    AuditLogProtocol,
    HardwareProfiler,
    HardwareProfilerProtocol,
    MetricsTracker,
    MetricsTrackerProtocol,
    SessionTracer,
    SessionTracerProtocol,
    TokenAnalyticsEngine,
    TokenAnalyticsProtocol,
    audit_log,
    metrics_tracker,
    session_tracer,
    token_analytics,
)


def test_session_tracer_protocol_adherence() -> None:
    tracer = SessionTracer()
    assert isinstance(tracer, SessionTracerProtocol)
    assert isinstance(session_tracer, SessionTracerProtocol)

    with tracer.span("test_span", attributes={"test": True}) as span:
        assert span.name == "test_span"
        span.add_event("event_1", {"key": "val"})

    assert len(tracer.current_trace.spans) >= 1
    d = tracer.export_dict()
    assert "spans" in d


def test_audit_log_protocol_adherence(tmp_path) -> None:
    log_file = tmp_path / "audit.jsonl"
    logger = AuditLog(path=str(log_file))
    assert isinstance(logger, AuditLogProtocol)
    assert isinstance(audit_log, AuditLogProtocol)

    logger.record(code="print('hello')", allowed=True, reason="safe", executed=True, success=True, exit_code=0)
    events = logger.recent(n=10)
    assert len(events) >= 1
    assert events[-1]["allowed"] is True


def test_token_analytics_protocol_adherence() -> None:
    engine = TokenAnalyticsEngine()
    assert isinstance(engine, TokenAnalyticsProtocol)
    assert isinstance(token_analytics, TokenAnalyticsProtocol)

    rec = engine.record_invocation(
        prompt_tokens=100,
        completion_tokens=50,
        response_time_sec=0.5,
        model="qwen2.5-coder:3b",
    )
    assert rec.prompt_tokens == 100
    assert rec.completion_tokens == 50
    assert engine.total_prompt_tokens >= 100


def test_metrics_tracker_protocol_adherence(tmp_path) -> None:
    metrics_file = tmp_path / "metrics.jsonl"
    tracker = MetricsTracker(storage_path=str(metrics_file))
    assert isinstance(tracker, MetricsTrackerProtocol)
    assert isinstance(metrics_tracker, MetricsTrackerProtocol)

    tracker.record("run_completed", success=True, attempts=1, model="local")
    events = tracker.tail(limit=5)
    assert len(events) >= 1
    assert events[-1]["event"] == "run_completed"


def test_hardware_profiler_protocol_adherence() -> None:
    profiler = HardwareProfiler()
    assert isinstance(profiler, HardwareProfilerProtocol)

    snapshot = profiler.snapshot()
    assert snapshot is not None
    assert hasattr(snapshot, "cpu_percent")
    assert hasattr(snapshot, "mem_used_mb")
