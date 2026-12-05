# ENRI Foundational Theory v1.0

**The Mathematical and Computational Foundations of Event-Native Recursive Intelligence (COSMIC-REA)**

> Status: Proposed Research Program (not an established scientific claim).
> Scope: Formal theory, existing Saleha substrate mapping, and Milestone 01 (`ENRI Core v0.1`) specification.

---

## 1. Operational Definition of Intelligence

Conventional machine learning models intelligence as a static input-output mapping:

$$y = f_\theta(x)$$

Under **Event-Native Recursive Intelligence (ENRI)**, intelligence is modeled as an evolving dynamical system:

> **Operational Definition:** Intelligence is the capacity of a computational system to construct, maintain, test, and reorganize internal models of its environment and itself, while preserving coherent behavior under changing conditions and limited resources.

This definition requires six measurable capabilities:
1. Constructing an internal model of the environment.
2. Discovering unknown structural and causal relationships.
3. Predicting future states from current state and candidate actions.
4. Comparing predictions against actual observations to compute diagnostic prediction errors.
5. Reorganizing internal models, topology, and computational structure.
6. Preserving identity, safety, and behavioral reliability across structural changes.

---

## 2. Mathematical State-Space Representation

At discrete step $t$, the global ENRI state is a 5-tuple:

$$\mathcal{I}(t) = \left(G_t, M_t, P_t, E_t, R_t\right)$$

where:
- $G_t = (V_t, E_t^{graph}, W_t)$: Dynamic knowledge topology (vertices, directed/hypergraph relations, weights).
- $M_t$: Adaptive multi-layer memory (working, episodic, semantic, and structural conflict state).
- $P_t = \{P_1, \dots, P_n\}$: Active population of computational processes / radial capabilities.
- $E_t$: Ordered, content-addressed event history.
- $R_t$: Available computational resource budget (CPU, memory, latency, token/API quota).

The state transition operator $\Phi$ advances the system on an incoming event $e_t$ under current policy $\theta_t$:

$$\mathcal{I}_{t+1} = \Phi(\mathcal{I}_t, e_t, \theta_t)$$

### Multi-Timescale Separation

Not all state components update at the same frequency:
1. **Microstate (ms to s):** Event ingestion, activation, immediate conflict detection.
2. **Cognitive state (s to min):** Planning, hypothesis generation, causal intervention.
3. **Learning state (min to days):** Memory consolidation, weight/policy calibration.
4. **Evolutionary state (days to months):** Digital DNA genome mutation, twin evaluation, verified promotion.

---

## 3. Event Calculus and Temporal Model

Tokens are replaced as the primary computational primitive by typed, ordered **Events**:

$$e_i = (s_i, a_i, o_i, \tau_i, \gamma_i)$$

- $s_i$: Subject (source component or entity).
- $a_i$: Action / event kind (e.g., `observation_received`, `relation_discovered`, `prediction_failed`, `memory_conflict`, `mutation_proposed`).
- $o_i$: Object / target entity or payload.
- $\tau_i = (n_i, t_i)$: Dual clock -- logical event sequence number $n_i$ and physical wall-clock timestamp $t_i$.
- $\gamma_i$: Context metadata and causal parent event IDs.

**Event-Triggered Compute Invariant:** Computation activates only on meaningful events or deadline/verification triggers, subject to resource budget $R_t$, rather than unbounded polling.

---

## 4. Dynamic Topology and Geometric Memory

Knowledge is not stored solely as flat vectors. ENRI organizes knowledge across four structural levels:
1. **Vector space:** Semantic similarity and hyperdimensional associative binding (`HDCMemoryStore`).
2. **Graph:** Pairwise typed relations (`G = (V, E)`).
3. **Hypergraph:** Joint multi-entity relations ($k$-ary interactions).
4. **Simplicial / Sheaf structure:** Higher-order consistency and obstruction detection (`CellularSheafLaplacianEngine`).

### Topology Structural Cost

To prevent unbounded node/edge growth, topology updates $\Delta G_t$ minimize a structural objective:

$$J_G = L_{\text{prediction}} + \lambda_1 C_{\text{complexity}} + \lambda_2 C_{\text{instability}}$$

Connections that do not improve predictive accuracy or reduce dissonance are pruned.

### Prediction Error Propagation Engine (PEPE)

Prediction error $\epsilon_t = o_t - \hat{o}_t$ is classified into diagnostic error classes rather than collapsed into a scalar loss:
- `data_error` -> verify observation
- `memory_error` -> resolve memory conflict
- `model_error` -> revise hypothesis
- `causal_error` -> revise causal graph
- `reasoning_error` -> audit reasoning pathway
- `architecture_error` -> propose Digital DNA mutation

---

## 5. Causal Inference Architecture

Correlational pattern matching is insufficient for intervention. ENRI models state dynamics via structural causal transitions:

$$X_{t+1} = f(X_t, U_t, \epsilon_t)$$

where $U_t$ is an explicit intervention ($\text{do}(V = v')$). Average Causal Effect (ACE) measures whether an intervention genuinely flips a failure state to a passing state (`CausalInterventionalDebugger`).

---

## 6. Digital DNA and Co-Evolution (Model C)

### Three Models of Intelligence-Architecture Relationship
- **Model A:** Architecture defines intelligence (static).
- **Model B:** Intelligence continuously modifies architecture (unconstrained).
- **Model C (Selected Research Direction):** Intelligence and architecture **co-evolve** as a coupled dynamical system with neither permanently primary, bounded by invariant safety and identity checks.

### Executable Genome Specification

$$D = (M, T, P, K, R, V)$$

- $M$: Module definitions
- $T$: Topological connections
- $P$: Operational parameters and policies
- $K$: Capability declarations
- $R$: Resource requirements and budgets
- $V$: Content-addressed version and lineage hash

### Acceptance Gate

A proposed policy/architecture mutation $\Delta \theta_t$ (yielding $\theta_{t+1} = \theta_t + \Delta \theta_t$) is accepted if and only if:

$$\text{Performance}(\theta_{t+1}) > \text{Performance}(\theta_t)$$
$$\text{Safety}(\theta_{t+1}) \geq S_{\min}$$
$$\text{ResourceCost}(\theta_{t+1}) \leq B$$

All mutations run in an isolated Digital Twin before promotion and support deterministic rollback.

---

## 7. Distributed Cognition and Stability

Global cognitive capability $\mathcal{C}$ emerges from interacting specialized processes:

$$\mathcal{C} = F(P_1, P_2, \dots, P_n, G, E)$$

Three architectural baselines are compared experimentally:
- **A (Centralized):** Single coordinator controls all workers.
- **B (Decentralized):** Peer-to-peer local messaging.
- **C (Hybrid Emergent -- Preferred):** Local autonomy, shared evolving state, sparse Global Workspace blackboard, and BFT quorum consensus (`OctopusUnifiedMesh`).

### Lyapunov & Continuity Invariants

Across recursive self-modifications, the system must preserve:
1. Historical provenance (content-addressed lineage).
2. Memory integrity and conflict auditability.
3. Permission boundaries and fail-closed safety.
4. Resource budget non-violation ($ResourceCost \leq B$).
5. Limit-cycle / thrashing prevention.

---

## 8. Existing Saleha Substrate Mapping

An audit of the repository shows several ENRI layers already exist as standalone engines, and the unified event-native simulator and cross-layer state loop are now implemented in `saleha/core/enri/`:

| ENRI Layer / Component | Existing Saleha Module(s) | Current Status |
| :--- | :--- | :--- |
| **Event Engine** | `saleha/core/swarm/agent_message_bus.py`, `saleha/core/enri/event_engine.py` | Pub/sub broker and typed event calculus $(s, a, o, \tau, \gamma)$ with replay state $\mathcal{I}(t)$ implemented (Pass 67). |
| **Topology & Sheaf** | `saleha/core/research/sheaf_laplacian_engine.py`, `saleha/core/enri/topology_engine.py` | Sheaf Laplacian, hypergraph edges, and persistent homology summary coupled into `saleha/core/enri/` (Pass 67). |
| **Adaptive Memory** | `saleha/core/memory/hdc_memory.py`, `saleha/core/enri/adaptive_memory.py` | 10,000-D HDC memory and adaptive consolidation loop implemented in `saleha/core/enri/` (Pass 67). |
| **Causal & Active Inference** | `saleha/core/cognitive/active_inference_controller.py`, `saleha/core/verification/causal_debugger.py`, `saleha/core/enri/substrate_bridge.py` | VFE minimization & do-calculus debugger wired into ENRI via `substrate_bridge.py` and `cognitive_dispatcher.py` (Pass 67). |
| **Digital DNA & Twin** | `saleha/core/identity/digital_dna.py`, `digital_twin.py`, `evolution.py` | Content-addressed DNA, isolated Twin, and evidence-gated promotion exist (Passes 62-64). |
| **RSI & COSMIC-REA** | `saleha/core/rsi/cosmic_rea_engine.py`, `sovereign_rsi_kernel.py` | PIKB, SERA rubrics, and fail-closed gates exist. |
| **Distributed Cognition** | `saleha/core/swarm/octopus_unified_mesh.py` | 9-brain GWT blackboard with 6/8 BFT quorum & `VOTE_ABSTAIN` exists. |
| **Resource Adaptation** | `saleha/core/platform/free_tier.py` | Persisted quota ledger & multi-provider 429 switching exist (Pass 65). |
| **AOR & AFT** | `saleha/core/aft/`, `rust/crates/aor-ck/`, `rust/saleha-executor/` | Execution kernel & AFT bridge exist. |

---

## 9. Falsifiable Experimental Program (E1-E10)

Every experiment requires a conventional baseline, an ENRI variant, identical datasets, repeated runs, resource measurements, and ablation tests:

- **E1:** Event-native vs token-native processing (accuracy, latency).
- **E2:** Dynamic vs static topology (generalization).
- **E3:** Hypergraph vs ordinary graph (higher-order reasoning).
- **E4:** Persistent topology memory (retrieval stability).
- **E5:** Causal intervention reasoning (counterfactual accuracy).
- **E6:** Digital DNA evolution (cross-task improvement).
- **E7:** Architecture mutation (stability and rollback recovery).
- **E8:** Distributed cognition (coordination benefit over single model).
- **E9:** Event-triggered computation (compute and energy cost).
- **E10:** Resource-adaptive intelligence (quality under strict hardware budgets).

---

## 10. Milestone 01: ENRI Core v0.1 Specification

Before coupling Ollama or external LLMs, **ENRI Core v0.1** (`saleha/core/enri/`) implements a deterministic, zero-LLM simulator to verify the core computational invariants:

1. `event_engine.py`: Deterministic, content-addressed event log $(s, a, o, \tau, \gamma)$ with replay.
2. `topology_engine.py`: Dynamic graph topology $G_t = (V, E, W)$ with structural cost $J_G$ and pruning.
3. `adaptive_memory.py`: Keyed episodic/semantic memory with explicit conflict detection and resolution.
4. `digital_dna.py`: Lightweight ENRI genome $D = (M, T, P, K, R, V)$ with reversible mutations and rollback.
5. `recursive_evaluator.py`: PEPE error classification and acceptance gate ($\Delta\text{Perf} > 0$, $\text{Safety} \geq S_{\min}$, $\text{Cost} \leq B$).
6. `resource_controller.py`: Hard resource budget $B$ enforcement (refuses steps that exceed budget).
7. `enri_simulator.py`: Closed-loop deterministic $\Phi(\mathcal{I}_t, e_t, \theta_t)$ runner.

### Milestone 01 Success Criteria
- Event history is deterministic and reproducible.
- State transitions $\Phi$ are deterministic given identical $(\mathcal{I}_0, [e_0, \dots, e_k], \theta_0)$.
- Memory conflicts are explicitly detected and recorded.
- Topology updates and $J_G$ cost are measurable.
- Architecture mutations are reversible; failed modifications roll back cleanly.
- Resource budget $B$ is never violated.
