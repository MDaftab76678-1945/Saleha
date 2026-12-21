# Investing Project -- Master Engineering Ledger v0.2

Status: Reconciled against repository files on disk.
Evidence rule: `reported`, `implemented`, and `scientifically_demonstrated` are kept strictly separate.
Historical chat claims without recovered source files remain `UNRESOLVED`.

## 1. Workstream Register

| ID | Workstream | Status | Evidence Level | Repository Paths / Notes |
| --- | --- | --- | --- | --- |
| WS-01 | COSMIC-REA / REA / RSI | `IMPLEMENTED` | `implemented` | `saleha/core/rsi/cosmic_rea_engine.py`, `saleha/core/rsi/sovereign_rsi_kernel.py`, `saleha/core/rsi/problem_state.py`, `saleha/core/rsi/six_loop_architecture.py`, `saleha/core/rsi/ucis_substrate.py` |
| WS-02 | ENRI | `IMPLEMENTED` | `implemented` | `saleha/core/enri/` (historical ENRI v0.2 chat transcript not recovered) |
| WS-03 | AFT | `IMPLEMENTED` | `implemented` | `saleha/core/aft/unified_engine.py`, `saleha/core/aft/integrity_guards.py` (foundation model training open) |
| WS-04 | AOR | `IMPLEMENTED` | `implemented` | `saleha/core/aft/aor_live_bridge.py`, `saleha/core/aft/integrity_guards.py`, `saleha/core/aiep/rust_runtime_bridge.py` (`aor-ck` source parity verified 8/8; `saleha rsi rust-check` reports `can_link=True` and `cargo build` produces the native binaries) |
| WS-05 | RTRH v0.9 -> v1.0 | `IMPLEMENTED` | `implemented` | New v1.0 formal transition simulator `RTRHSimulator` in `saleha/core/research/frontier_tracks_v1.py` + `RTRHCausalTimeline` in `ucis_substrate.py` (original historical 11/11 transcript not recovered; computational model only) |
| WS-06 | Digital DNA / Brain | `IMPLEMENTED` | `implemented` | `saleha/core/enri/digital_dna.py`, `saleha/core/identity/digital_dna.py`, `saleha/core/identity/unified_dna.py`, `saleha/core/rsi/ucis_substrate.py` (canonical adapter implemented) |
| WS-07 | Nerul Quantum -> v1.0 | `IMPLEMENTED` | `implemented` | New v1.0 exact 1-6 qubit classical statevector simulator `NerulQuantumSim` in `saleha/core/research/frontier_tracks_v1.py` + `ClassicalReservoirBaseline` (original transcript not recovered; no quantum advantage claimed) |
| WS-08 | Geometry / Topology | `IMPLEMENTED` | `implemented` | `saleha/core/research/topological_persistence_kernel.py`, `CGTIDRepresentationComparator` in `saleha/core/rsi/research_ledger.py` |
| WS-09 | Neuromorphic / SSM | `IMPLEMENTED` | `implemented` | `EventDrivenSchedulerBench` in `saleha/core/rsi/research_ledger.py`, `saleha/core/enri/event_engine.py` |
| WS-10 | Security Discovery | `IMPLEMENTED` | `implemented` | `MatchedControlRunner`, `CompositionalSafetyChecker`, `DriftGuardAnalyzer` in `saleha/core/aft/integrity_guards.py`; `saleha/core/security/firmware_corpus.py` (`SEC-07` synthetic paired firmware fixtures; real vendor firmware dumps absent) |
| WS-11 | RTI | `IMPLEMENTED` | `implemented` | `ProblemState` + `RTI-01..07` catalog in `saleha/core/rsi/research_ledger.py` |
| WS-12 | HAPE | `IMPLEMENTED` | `implemented` | `HumanAgencyPreservationEngine` in `saleha/core/rsi/research_ledger.py` |
| WS-13 | HCEE | `IMPLEMENTED` | `implemented` | `HumanCapabilityEvolutionEngine` in `saleha/core/rsi/research_ledger.py` |
| WS-14 | Anthropic studies review -> v1.0 | `IMPLEMENTED` | `implemented` | New v1.0 structured evidence engine `AIOutcomeEvidenceAnalyzer` in `saleha/core/research/frontier_tracks_v1.py` (no external study dataset bundled) |
| WS-15 | Political information integrity -> v1.0 | `IMPLEMENTED` | `implemented` | New v1.0 claim provenance ledger `ProvenanceIntegrityEngine` in `saleha/core/research/frontier_tracks_v1.py` (no external political dataset bundled) |
| NAIF-v0.1 | NAIF v0.1 -> v1.0 | `IMPLEMENTED` | `implemented` | New v1.0 `NAIFEngine` in `saleha/core/research/frontier_tracks_v1.py` (original historical 4/4 definition not recovered) |
| CQ-v0.1 | CQ v0.1 -> v1.0 | `IMPLEMENTED` | `implemented` | New v1.0 `CQEngine` in `saleha/core/research/frontier_tracks_v1.py` (original historical 5/5 definition not recovered) |

## 2. Experiment Register

- `RTI-01..07`: Registered in `saleha/core/rsi/research_ledger.py` (`default_rti_and_sec_catalog`).
- `SEC-01..06`: Locally runnable integrity and safety checks implemented in `saleha/core/aft/integrity_guards.py`.
- `SEC-07`: Synthetic reproducible embedded-C/config paired fixture corpus implemented in `saleha/core/security/firmware_corpus.py` (real third-party vendor firmware dumps still absent).

## 3. Verification Commands

```bash
PYTHONIOENCODING=utf-8 python -m pytest saleha/tests/core_rsi/ saleha/tests/core_aft/ saleha/tests/core_research/test_frontier_tracks_v1.py -q
python .agents/scripts/preflight_lint.py
```

## 4. Open Engineering Gaps

- Foundation model weight architecture and training objective for AFT.
- Historical specification recovery for `NAIF v0.1`, `CQ v0.1`, `RTRH v0.9`, and `Nerul Quantum`.
- Rust native linking requires a linker (`link.exe` from MSVC, or `gcc`/`clang`/`lld-link`) on `PATH`. Verified resolved on this machine: `saleha rsi rust-check` reports `can_link=True` and `cargo build --release` produces the native binaries; `AIEPRustWorkspaceBridge` still fails honestly on machines without a linker.
- Reproducible firmware corpus for `SEC-07`.
- Large real-graph benchmark datasets for `CGTIDRepresentationComparator`.
