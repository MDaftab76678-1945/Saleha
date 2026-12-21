# AIEP / IES v0.1 -- Adaptive Intelligence Engineering Platform Specification

Status: Python vertical core implemented in `saleha/core/aiep/`; native Rust crate integration mapped to existing workspace crates below.

## 1. Six Planes & Twelve IES Layers Mapping

| Plane | IES Layers | Python Implementation | Existing Rust Workspace Counterparts |
| --- | --- | --- | --- |
| Interface | User / API / CLI | `saleha/cli/` | `rust/crates/agent-sdk` |
| Meta-Intelligence Control | Layer 01, 04, 11 | `MetaControlPlane`, `CognitiveEngineRegistry` (`saleha/core/aiep/`) | `rust/crates/agent-inference-router`, `rust/intent-kernel` |
| Cognitive Plane | Layer 01, 09 | `CognitiveEngine` protocol (`contracts.py`), `CognitiveArchitectureFactory` | `rust/crates/agent-cognition`, `rust/crates/agent-snn-core` |
| Knowledge Plane | Layer 02, 03 | `AIEPKnowledgeStore` 5-tier SQLite store + contradiction detection (`storage.py`) | `rust/crates/agent-memory-dag`, `rust/crates/agent-causal` |
| Execution Plane | Layer 05, 06, 12 | `DurableTaskRuntime` + checkpoints + `DurableEventBus` (`storage.py`, `contracts.py`) | `rust/crates/aor-ck`, `rust/crates/agent-runtime`, `rust/saleha-executor` |
| Evaluation & Evolution | Layer 07, 08, 10 | `AIEPEvaluationEngine`, `InternalSimulationLab`, plus `saleha/core/rsi/` | `rust/crates/agent-pcc-verifier`, `rust/crates/saleha-benchmarks` |

## 2. Four Core Foundational Contracts

1. `CognitiveEngine` (`saleha/core/aiep/contracts.py`): model-independent protocol with `engine_id()`, `capabilities()`, `estimate_cost(req)`, and `solve(req)`.
2. `DurableTaskRuntime` (`saleha/core/aiep/storage.py`): SQLite WAL persistence across `projects`, `tasks`, `checkpoints`, `events`, and `artifacts` tables with enforced state transitions (`Created -> Planned -> Ready -> Running -> Verifying -> Completed / Failed / Recovery / Archived`).
3. `AIEPKnowledgeStore` (`saleha/core/aiep/storage.py`): five memory tiers (`episodic`, `semantic`, `procedural`, `project`, `evidence`) with mandatory `source`, `scope`, and contradiction classification (`direct_conflict` vs `scope_dependent`) -- never silently overwriting opposing claims.
4. `AIEPEvaluationEngine` (`saleha/core/aiep/platform.py`): independent `output_check`, `execution_check`, and `generalization_check`; rejects self-approval; computes `VerifiedImprovement = accepted / total_proposed`.

## 3. Event Protocol

All events conform to `<family>.<subject>.<verb>` across seven validated families:
`task`, `cognition`, `knowledge`, `execution`, `evaluation`, `evolution`, `resource`.
Each `EventEnvelope` stores `event_id`, `event_type`, `producer`, `correlation_id`, `task_id`, `payload`, and `timestamp_ms`.

## 4. Architecture Factory & Simulation Laboratory

- `CognitiveArchitectureFactory`: enumerates candidate pipelines `A = (M, R, S, V, K)` and selects by `utility_per_cost = score / max(0.01, cost_units)`.
- `InternalSimulationLab`: runs `priority_queue`, `work_stealing`, and `adaptive_hybrid` schedulers on identical synthetic workloads measuring `makespan_units`, `throughput`, and `worker_load_imbalance`.

## 5. Verification Command

```bash
PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/core_aiep/ -q
```
