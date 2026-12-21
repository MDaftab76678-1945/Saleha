# COSMIC-REA Unified Architecture Specification v1.0

Scope: Local-first sovereign multi-agent and recursive computational intelligence specification grounded in the implemented Python core modules. No external cloud dependency is required (`SALEHA_LOCAL_ONLY=1` compatible).

## 1. Six-Loop Recursive Architecture

Rather than one monolithic `Think -> Act -> Evaluate -> Improve` loop, COSMIC-REA separates six coupled loops so no proposer unilaterally certifies its own improvement:

1. **Solver Loop (`F_solver`)**: Task execution and hypothesis generation (`saleha/core/aft/unified_engine.py`, `saleha/core/rsi/problem_state.py`).
2. **Improver Loop (`F_improver`)**: Same-parent exploration and AST integration (`ExploreThenIntegrateSelector`, `SolverImproverEvaluator`).
3. **Independent Verifier Loop (`RVD`)**: Plateau tracking (`coverage`, `selection_accuracy`, `realized_accuracy`, `plateau_gap`, `ECE`) and retrospective verifier distillation gated by a one-use validation split (`RetrospectiveVerifier`).
4. **Organizational Evolution Loop (`ASGM`)**: Multi-agent role graph evolution under strict non-inheritance of capabilities (`ASGMOrganizationEvolver`) plus compute-matched comparison (`ComputeMatchedEvaluator`).
5. **Transactional Runtime Loop (`RSInfer` principles)**: Resident state SHA-256 identity separated from hot-reloadable stateless modules with warm check, cold-start check, atomic epoch swap, and rollback (`TransactionalRuntimeEngine`).
6. **Memory & Integrity Loop**: Schema-versioned tool experiences (`ToolSchemaRegistry`), read-after-write verification (`ReadAfterWriteVerifier`), epistemic compaction (`ContextCompactor`), provenance-preserving folding (`MemFolderStore`), counterfactual drift detection (`DriftGuardAnalyzer`), matched-control hazard regression (`MatchedControlRunner`), and bounded compositional safety (`CompositionalSafetyChecker`).

## 2. Three Engines Over Shared Foundation (UCIS)

Implemented in `saleha/core/rsi/ucis_substrate.py`:

- **Shared Foundation**:
  - `RTRHCausalTimeline`: separates physical time `t_physical`, discrete order `n_order`, causal partial order `<`, and observer state `O`, detecting clock-skew inversions while preserving causal ordering.
  - `UniversalRepresentationEngine`: transforms states across `VECTOR`, `GRAPH`, `TOPOLOGICAL` (via `PurePythonTopologicalSimulator`), and `SYMBOLIC` forms with explicit distortion estimates.
- **Engine 1 -- Intelligence Creation**:
  - `CapabilityGene` and `CapabilityGenome`: executable DAG-based Computational DNA compiled via `SAFE_PRIMITIVE_OPS` (no `eval`/`exec`), with mutation and recombination.
  - `NoveltyMeasurer`: n-gram Jaccard novelty scoring against prior capability archive.
- **Engine 2 -- Intelligence Operation**:
  - `DynamicFieldSpace`: 2D activation diffusion/decay field.
  - `DynamicModelPopulation`: cost-aware specialist routing and underperformer pruning.
  - Organism layers: `EpigeneticLayer` (context activation), `ImmuneLayer` (fault quarantine), `MetabolismController` (20% essential reserve).
- **Engine 3 -- Intelligence Evolution**:
  - `LearningBeyondWeightsTracker`: measures verified deltas across `representation`, `algorithm`, `memory`, `topology`, and `organization`.
  - `UCISOrchestrator`: gates candidate genome promotion strictly via an independent scoring callback.

## 3. Core Data Contracts & Equations

- Evidence-grounded problem state: `P_t = (B_t, H_t, E_t, S_t, C_t, R_t)` in `ProblemState`.
- Confidence updates use bounded Bayesian log-odds over `EvidenceItem` records weighted by `EpistemicStatus` (`VALIDATED > SUPPORTED > UNVERIFIED/UNKNOWN`).
- Verification plateau gap: `plateau_gap = candidate_coverage - realized_accuracy`.
- Drift risk score: weighted combination of positive policy violation delta, positive outcome degradation, and action flip rate.
- Scheduler energy accounting: `E_task = E_compute + E_memory + E_communication + E_idle`.

## 4. Explicit Limitations & Non-Claims

- Bounded compositional safety (`CompositionalSafetyChecker`) audits finite agent message graphs only; it does not claim universal undecidable safety verification.
- `ClassicalReservoirBaseline` is a classical dynamical system analogue compared with random Fourier features; it makes no claim of quantum advantage.
- `UCISOrchestrator` demonstrates computational mechanism search over safe primitives, not unrestricted foundation-model weight self-modification.
- Scientific benchmark validation on large external suites and independent replications remain future milestones.

## 5. Local Hardware Execution Plan

- Keep local Ollama prompts under the 2048-4096 token ceiling using `qwen2.5-coder:3b` for surgical AST diffs and `qwen3.5:4b` for multi-step planning.
- Run deterministic AST checks, `ProblemState` updates, `ToolSchemaRegistry`, and `TransactionalRuntimeEngine` locally at zero token cost.
- Gate every change with:
  ```bash
  PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/core_rsi/ saleha/tests/core_aft/ -q
  ```
