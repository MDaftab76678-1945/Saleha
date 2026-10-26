# `saleha/core/verification`

Formal Z3 SMT solvers, differentiable hinge-loss bounds, SBFL fault localizers, and causal debuggers.

## Architectural Invariants

- **Zero Fabrication**: No hardcoded test passes or synthetic verdicts; all outputs derive from verified execution.
- **Local-First Safety**: Operates deterministically on local runtimes without mandatory external cloud dependencies.
- **Windows & cp1252 Safe**: Uses `pathlib.Path` and strict UTF-8 with ASCII/English fallbacks to prevent console crashes.

## Subsystem Modules

### `apex_97_validator.py`
Saleha Core: Apex-97 benchmark **targets**. Not a certification.

- **Classes**: `ApexDomainTarget`, `Apex97CertificationReport`, `Apex97Validator`

### `causal_debugger.py`
Saleha Core: Pearl's Causal Interventional Debugger (Do-Calculus Engine)

- **Classes**: `CounterfactualFlip`, `CausalDiagnosis`, `CausalInterventionalDebugger`

### `concurrency_checker.py`
Saleha Core: Concurrency checker -- static checks for Python race and deadlock

- **Classes**: `Finding`, `ConcurrencyReport`, `_FunctionScan`
- **Key Functions**: `check_source()`, `check_paths()`

### `cross_check.py`
Cross-checking: choose among model-written solutions using model-written tests

- **Classes**: `CrossCheckResult`
- **Key Functions**: `cross_check()`

### `differentiable_smt_verifier.py`
Saleha Core: Differentiable SMT Neural-Symbolic Verification Engine.

- **Classes**: `SMTVerificationResult`, `PurePythonSMTSimulator`
- **Key Functions**: `build_pytorch_differentiable_smt()`

### `formal_smt_verifier.py`
Saleha Core: SMT-backed division-safety and index-bounds verifier.

- **Classes**: `DivisionCheck`, `IndexBoundsCheck`, `FormalProofContract`, `FormalSMTVerifier`

### `formal_verifier.py`
Saleha Core: AST invariant checks, and a Lean 4 proof scaffold generator.

- **Classes**: `InvariantProof`, `FormalProofReport`, `Lean4ProofResult`, `FormalVerifier`
- **Key Functions**: `lean_toolchain_available()`

### `mutation_pin.py`
Saleha Core: mutation pin -- do the tests pin a change down, or would they

- **Classes**: `Mutant`, `PinReport`
- **Key Functions**: `mutants_for()`, `changed_lines()`, `pin()`

### `non_autoregressive_synthesizer.py`
Saleha Core: Non-Autoregressive Parallel Synthesizer & Formal SMT Engine.

- **Classes**: `SynthesisSlot`, `SynthesisResult`, `NonAutoregressiveSynthesizer`

### `oracle_check.py`
Brute-force oracle checking (ALGO-style) for small models.

- **Classes**: `OracleVerdict`
- **Key Functions**: `entry_point()`, `applicable()`, `differential_check()`

### `proof_receipt.py`
Saleha Core: Proof Receipt -- is this code change actually proven?

- **Classes**: `TestRun`, `Receipt`
- **Key Functions**: `make_receipt()`, `render_markdown()`, `save()`

### `quality_guard.py`
Saleha Core: AST-based code quality checks.

- **Classes**: `QualityIssue`, `QualityReport`, `QualityGuard`

### `safety_guard.py`
Saleha Core: Safety Guard & Intent Parser (v1.1 - Fixed Unicode & Health Matching)

- **Classes**: `SafetyResult`, `SafetyGuard`

### `sbfl_fault_localizer.py`
Saleha Core: Spectrum-Based & Reasoning-Guided Fault Localization Engine (SBFL / RGFL)

- **Classes**: `SuspiciousStatement`, `TestExecutionRecord`, `SBFLFaultLocalizer`

### `security_scanner.py`
Saleha Core: Deep AST Security SAST & Vulnerability Scanner

- **Classes**: `RuleInfo`, `SecurityVulnerability`, `ScanReport`, `ASTSecurityVisitor`, `ASTSecurityScanner`

### `task_evidence.py`
Saleha Core: Evidence-Based Task Completion

- **Classes**: `TaskState`, `EvidenceKind`, `Evidence`, `BudgetExceeded`, `ResourceBudget`, `CompletionVerdict`, +1 more
- **Key Functions**: `verify_file_exists()`, `verify_python_syntax()`, `verify_tests_pass()`

### `ttc_solver.py`
Saleha Core: Test-Time Compute (TTC) Multi-Trajectory Solver

- **Classes**: `CandidateTrajectory`, `TTCSolveResult`, `TTCTrajectorySolver`

### `verified_search.py`
Verified search: draw candidates concurrently, stop at the first one an

- **Classes**: `NoCandidate`, `Outcome`, `Verification`, `CandidateSource`, `Verifier`, `CandidateOutcome`, +2 more

### `work_ledger.py`
Saleha Core: Verifiable Work Ledger

- **Classes**: `ClaimKind`, `Verdict`, `Claim`, `Entry`, `WorkLedger`

### `z3_policy_prover.py`
Mathematical Policy Prover via Z3 SMT Solver (2026-2027 Frontier Moat).

- **Classes**: `PolicyVerdict`, `MathematicalProofCertificate`, `Z3PolicyProver`

## Usage & Contracts

Modules in this package are exposed via `saleha.core.verification` and registered in the centralized lazy loader `saleha/core/__init__.py`.
