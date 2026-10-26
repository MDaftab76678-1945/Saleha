# `saleha/core/daemons`

Background autonomous worker services, watchdog health monitors, and task schedulers.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `continuous_learning_daemon.py`
Saleha Core: Continuous Background Self-Improvement & DPO Daemon.

- **Classes**: `DaemonCycleResult`, `ContinuousLearningDaemon`

### `saleha_watchdog.py`
Saleha Hardware Watchdog & Kernel Self-Preservation Sentinel.

- **Classes**: `WorkerHeartbeatState`, `SalehaHardwareWatchdog`

### `sidecar_daemon.py`
Saleha Core: Floating Mini-Sidecar Desktop Daemon & Widget

- **Classes**: `SidecarHandler`, `SidecarDaemon`

### `task_scheduler.py`
TaskSchedulerEngine: JSON-persisted 5-field cron task registry.

- **Classes**: `ScheduledTask`, `TaskSchedulerEngine`
- **Key Functions**: `cron_matches()`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.daemons` and registered in the centralized lazy loader `saleha/core/__init__.py`.
