# `saleha/core/harness`

Real-execution test evaluation harnesses, SWE-bench runner, and ground-truth verdict engines.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `agent_bench.py`
Saleha Core: agent benchmark -- can `saleha agent` fix a real bug in a small repo?

- **Classes**: `AgentTask`, `AgentOutcome`, `AgentBenchReport`
- **Key Functions**: `run_hidden_test()`, `check_task()`, `run_task()`, `run_bench()`

### `approval_gate.py`
Saleha Core: Human-In-The-Loop Approval Gate

- **Classes**: `ApprovalDecision`, `ApprovalGate`
- **Key Functions**: `normalize_action()`, `canonical_action()`, `get_action_risk_level()`, `unregistered_action()`, `get_mode()`, `requires_approval()`, +1 more

### `benchmark_harness.py`
Saleha Core: Autonomous Benchmark & Evaluation Harness (SiliconCopilot-Eval)

- **Classes**: `BenchmarkTask`, `TaskEvalResult`, `BenchmarkSummary`, `BenchmarkHarness`

### `benchmark_reporter.py`
Saleha Core: Benchmark Score Reporter

- **Classes**: `BenchmarkRun`, `BenchmarkReporter`

### `code_executor.py`
Saleha Core: Code Executor (Security-Hardened Version)

- **Classes**: `ExecutionResult`, `CodeExecutor`

### `evaluator.py`
Saleha Core: Local Model Benchmark Evaluator

- **Classes**: `BenchmarkTask`, `BenchmarkScore`, `ModelBenchmarkEvaluator`

### `hard_task_bench.py`
Saleha Core: harder task benchmark with a train / held-out split.

- **Classes**: `HardTask`
- **Key Functions**: `tasks_for()`

### `real_task_bench.py`
Saleha Core: the honest local task benchmark.

- **Classes**: `Task`, `TaskOutcome`, `BenchRunReport`
- **Key Functions**: `ollama_host()`, `generate()`, `extract_code()`, `run_in_subprocess()`, `verify_tests_can_fail()`, `run_benchmark()`, +1 more

### `sandbox_runner.py`
Saleha Core: Isolated Process & Container Sandbox Execution Engine (SandboxRunner)

- **Classes**: `SandboxResult`, `SandboxRunner`

### `self_audit.py`
What Saleha can actually do, measured rather than claimed.

- **Classes**: `ProbeResult`, `AuditReport`
- **Key Functions**: `run_audit()`, `claim_of()`, `compare_claims()`, `uncovered_modules()`

### `swe_bench_exporter.py`
Saleha Core: export a benchmark run to SWE-bench prediction format.

- **Classes**: `SWEBenchPrediction`, `SWEBenchExporter`

### `swe_bench_harness.py`
Saleha Core: a small self-check that the sandbox executor runs known-good code.

- **Classes**: `SWEBenchTask`, `SelfCheckResult`, `SandboxSelfCheck`

### `swe_bench_runner.py`
Saleha Core: SWE-bench Lite Prediction Generator

- **Classes**: `SWEBenchPrediction`
- **Key Functions**: `build_prompt()`, `build_agent_goal()`, `synth_newfile_patch()`, `real_diff_from_repo()`, `iter_instances()`, `write_predictions()`, +1 more

### `swe_leaderboard.py`
Saleha Core: run the local task benchmark and record the score.

- **Classes**: `TaskResult`, `LocalTaskBenchmark`

### `swebench_runner.py`
Saleha Core: SWE-Bench-style Benchmark Harness (SWEBenchRunner)

- **Classes**: `SWEBenchTask`, `SWEBenchTaskOutcome`, `SWEBenchBenchmarkReport`, `SWEBenchRunner`

### `test_arbiter.py`
Decides whether a failing assertion in model-written code blames the test or the code.

- **Classes**: `FailingExpectation`, `ArbitrationVerdict`
- **Key Functions**: `extract_failing_expectation()`, `arbitrate_failure()`

### `test_runner.py`
Saleha Core: Real Test Runner (A1 -- honesty gap fix)

- **Classes**: `SuiteFailure`, `TestSuiteResult`, `TestRunner`
- **Key Functions**: `strip_main_guard()`, `sanitize_test_code()`, `new_result_marker()`, `build_runner_script()`, `strip_embedded_testcases()`, `strip_redefinitions()`

### `verdict.py`
Saleha Core: a test pass that only real execution can produce.

- **Classes**: `RunTicket`, `Failure`, `Verified`, `NotVerified`
- **Key Functions**: `subject_digest()`, `open_run()`, `judge_suite_output()`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.harness` and registered in the centralized lazy loader `saleha/core/__init__.py`.
