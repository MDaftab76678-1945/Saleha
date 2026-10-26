# `saleha/core/loop`

Deliberation engines, self-healing reflection loops, MCTS test-time search, and autonomous solvers.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `action_menu.py`
Saleha Core: Action Menu Loop -- choose an action instead of writing one.

- **Classes**: `MenuOption`, `MenuStep`, `MenuResult`, `ActionMenuLoop`

### `agentic_loop.py`
Saleha Core: Agentic Tool-Use Loop (ReAct) -- v1.1 keystone

- **Classes**: `ThinkingAgent`, `LoopStep`, `LoopResult`, `AgentLoop`
- **Key Functions**: `discover_test_command()`

### `darwin_godel_machine.py`
Darwin Gödel Machine (DGM): Stepping-Stone Archive Self-Evolution Engine.

- **Classes**: `DGMAgentNode`, `DGMEvolutionCertificate`, `DarwinSteppingStoneArchive`, `DarwinGodelMachine`

### `debugger_repl.py`
Saleha Core: Interactive AI REPL & Live Debugger

- **Classes**: `REPLExecutionResult`, `StatefulREPL`

### `decide.py`
Saleha Core: decide -- typed answers about code, proven wherever they can be.

- **Classes**: `Decision`
- **Key Functions**: `is_proven()`, `is_pinned()`, `is_flaky()`, `is_real_bug()`, `ask()`

### `deliberation_engine.py`
Saleha Core: Multi-Agent Deliberation & Consensus Engine

- **Classes**: `DeliberationCritique`, `DeliberationResult`, `DeliberationEngine`

### `fault_localizer.py`
Saleha Core: spectrum-based fault localization -- which source lines does the

- **Classes**: `Suspect`
- **Key Functions**: `ochiai()`, `rank()`, `localize()`, `window()`, `excerpt()`, `describe()`

### `fix_flow.py`
Saleha Core: fix flow -- from "the tests fail" to a proven fix, in one command.

- **Classes**: `FixResult`
- **Key Functions**: `is_generated()`, `split_command()`, `failing_tests()`, `build_goal()`, `focused_command()`, `fix_repo()`, +5 more

### `harness_squared_engine.py`
Saleha Core: Harness² Recursive Agent Self-Evolution Engine (2026 Frontier).

- **Classes**: `HarnessConfig`, `InnerTaskOutcome`, `HarnessMutation`, `EvolutionCycleResult`, `HarnessSquaredEngine`

### `local_supremacy.py`
Saleha Core: Local Supremacy Engine (Small Beating Large).

- **Classes**: `CandidateEvaluation`, `ReflexionRepair`, `SupremacyResult`, `LocalSupremacyEngine`

### `mcts_search_engine.py`
Saleha Core: Test-Time MCTS-Style Candidate Scoring & Tree Search Engine.

- **Classes**: `MCTSNode`, `MCTSExecutionResult`, `MCTSSearchEngine`

### `observation_folding.py`
Saleha Core: Observation Folding & Smart Truncation Middleware.

- **Classes**: `CulpritFrame`, `FoldedObservation`, `ObservationFolder`

### `parallel_solver.py`
Saleha Core: Parallel Candidate Solving

- **Classes**: `Candidate`, `SolveResult`, `ParallelSolver`
- **Key Functions**: `extract_code()`, `should_parallelise()`

### `recursive_solver.py`
Saleha Core: Recursive Intelligence Network & Multi-Path Problem Solver

- **Classes**: `ReasoningPath`, `RecursiveSolveResult`, `RecursiveSolver`

### `recursive_tournament.py`
Saleha Core: Recursive Tournament Voting (RTV) & Test-Time Search Engine.

- **Classes**: `TournamentContender`, `MatchResult`, `TournamentResult`, `ASTMetricsAnalyzer`, `RecursiveTournamentJudge`, `RecursiveTournamentEngine`

### `repair_search.py`
Saleha Core: repair search -- fix a bug without a model when the fix is one

- **Classes**: `Candidate`, `SearchResult`, `_Source`
- **Key Functions**: `hints()`, `learned_edits()`, `plan()`, `search()`

### `self_correction.py`
Saleha Core: Verified Iterative Self-Correction & Lyapunov Stability Engine.

- **Classes**: `CorrectionIteration`, `CorrectionResult`, `VerifiedSelfCorrectionEngine`

### `self_evolving_loop.py`
Saleha Core: Continuous Self-Evolving Learning Loop (Self-Play & Active Distillation)

- **Classes**: `EvolvingBufferStats`, `SelfEvolvingLoop`

### `self_healing.py`
Saleha Core: Self-Healing & Error Reflexion Engine.

- **Classes**: `HealingResult`, `SelfHealingEngine`

### `self_improve.py`
Saleha Self-Improvement Engine.

- **Classes**: `SelfImproveResult`
- **Key Functions**: `find_untested_module()`, `run_self_improvement_cycle()`, `read_log()`, `run_self_improvement_batch()`, `get_self_improvement_status()`

### `self_loop.py`
Saleha improves Saleha: the autonomous daily loop's building blocks.

- **Classes**: `SelfLoopError`
- **Key Functions**: `market_scan()`, `health_check()`, `daily_review()`, `latest_review()`, `register_selfloop_tools()`

### `structured_reasoner.py`
Saleha Core: Structured Cognitive Reasoning & XML Tool Calling Engine

- **Classes**: `StructuredToolCall`, `GroundedCitation`, `ParsedCognitiveTurn`, `StructuredReasoner`

### `test_time_compute_engine.py`
Saleha Core: Test-Time Compute Scaling & Multi-Rollout Verification Engine (2026 Frontier Standard)

- **Classes**: `CandidateRollout`, `TestTimeComputeResult`, `TestTimeComputeEngine`

### `tot_orchestrator.py`
Saleha Core: Tree-of-Thoughts (ToT) Dynamic Branching & Self-Evolving Heuristics Engine

- **Classes**: `ThoughtNode`, `ToTResult`, `TreeOfThoughtsOrchestrator`, `_LazyToTOrchestrator`

### `tourist_solver.py`
Saleha Core: Tourist Solver -- think first, then prove, in as few model calls

- **Classes**: `ModelCallError`, `Attempt`, `SolveResult`, `Understanding`
- **Key Functions**: `understand()`, `run_tests()`, `stress_test()`, `solve()`, `as_dict()`

### `trace_localizer.py`
Saleha Core: stack-trace localization -- the source lines a failing test run

- **Key Functions**: `suspects_from_output()`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.loop` and registered in the centralized lazy loader `saleha/core/__init__.py`.
