# `saleha/core/telemetry`

Double-entry token ledgers, performance profiling, latency histograms, and audit logs.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `audit_log.py`
Saleha Core: Security Audit Log

- **Classes**: `AuditLog`

### `hardware_profiler.py`
Saleha Core: Hardware Profiler (v1.6 -- deep, psutil-powered)

- **Classes**: `HardwareSnapshot`, `HardwareProfiler`
- **Key Functions**: `get_profiler()`

### `latency_histogram.py`
Zero-Allocation Nanosecond Latency & Jitter Histogram Tracker for Saleha Platform.

- **Classes**: `NanosecondLatencyHistogram`

### `metrics.py`
Saleha Core: Structured Metrics (B3 -- Observability)

- **Classes**: `MetricsTracker`

### `performance_profiler.py`
Saleha Core: Continuous Performance & Memory Profiler

- **Classes**: `ProfileMetrics`, `PerformanceProfiler`

### `session_tracer.py`
Saleha Core: Structured Observability & OpenTelemetry-Compatible Session Tracer

- **Classes**: `TraceEvent`, `TraceSpan`, `SessionTrace`, `SessionTracer`

### `stats_tracker.py`
Saleha Core: Stats Tracker (New file -- fixes the persistence gap)

- **Classes**: `ModelStats`, `StatsTracker`

### `token_analytics.py`
Saleha Core: Token Economics & Cloud Cost Analytics Engine

- **Classes**: `InvocationRecord`, `TokenAnalyticsEngine`

### `token_ledger.py`
Saleha Core: Double-Entry Token Economics & ROI Ledger (TokenLedger)

- **Classes**: `LedgerEntry`, `TokenLedger`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.telemetry` and registered in the centralized lazy loader `saleha/core/__init__.py`.
