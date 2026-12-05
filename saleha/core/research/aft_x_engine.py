"""Saleha Core: Adaptive Field Topology Intelligence (AFT-X) Engine.

Implements the multi-layer non-conventional intelligence architecture:
1. Layer 0: Reality / Environment Interface (Observations, Actions, Feedback)
2. Layer 1: Information Field Engine (Continuous field diffusion, dissipation, injection):
       dF/dt = D * Laplacian(F) - lambda * F + I(x,t) + K(F, G)
3. Layer 2: Dynamic Topology Engine (Multi-factor routing metric & topological invariants):
       R(i, j) = alpha * S_sem + beta * S_struct + gamma * S_causal + delta * S_temp
4. Layer 3: Event-Driven Temporal State Engine (Sparse event transitions without busy-polling):
       X_{t+1} = Phi(X_t, e_i)
5. Layer 4: Distributed Intelligence Network (Specialist routing & consensus)
6. Layer 5: Recursive Evolution Engine (Multi-objective utility scoring):
       J(a_k) = w1 * Q_k + w2 * G_k + w3 * R_k - w4 * C_k - w5 * L_k

Composite State: X_t = (F_t, G_t, M_t, E_t, A_t, Theta_t)
"""

from __future__ import annotations

import hashlib
import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

# ============================================================================
# Layer 1: Continuous Information Field Engine
# ============================================================================

@dataclass
class InformationField:
    """
    Continuous information/energy field over a discrete concept manifold.

    dF/dt = D * Laplacian(F) - lambda * F + I(x,t) + K(F, G)
    """

    num_cells: int
    diffusion_coeff: float = 0.25  # D >= 0
    decay_rate: float = 0.05       # lambda >= 0
    coupling_coeff: float = 0.10   # K coupling strength
    field_values: List[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.field_values:
            self.field_values = [0.0] * self.num_cells
        elif len(self.field_values) != self.num_cells:
            raise ValueError(f"field_values length ({len(self.field_values)}) != num_cells ({self.num_cells})")

    def inject_energy(self, cell_idx: int, amount: float) -> None:
        """Injects external energy/information I(cell_idx, t)."""
        if 0 <= cell_idx < self.num_cells:
            self.field_values[cell_idx] += float(amount)

    def step_diffusion(
        self,
        dt: float = 1.0,
        adjacency: Optional[Mapping[int, Sequence[int]]] = None,
    ) -> List[float]:
        """
        Executes one forward Euler step of the discrete field diffusion equation.
        Laplacian(F)_i = sum_{j in neighbors(i)} (F_j - F_i).
        """
        new_values = list(self.field_values)

        for i in range(self.num_cells):
            neighbors = adjacency.get(i, []) if adjacency else [
                (i - 1) % self.num_cells,
                (i + 1) % self.num_cells,
            ]
            laplacian = sum(self.field_values[j] - self.field_values[i] for j in neighbors)
            decay = self.decay_rate * self.field_values[i]
            dF_dt = (self.diffusion_coeff * laplacian) - decay
            new_values[i] = max(0.0, self.field_values[i] + dF_dt * dt)

        self.field_values = new_values
        return self.field_values

    @property
    def total_energy(self) -> float:
        """Integral of field energy across all manifold cells."""
        return sum(self.field_values)


# ============================================================================
# Layer 2: Dynamic Topology Engine
# ============================================================================

@dataclass
class TopologyNode:
    node_id: str
    semantic_vec: List[float]
    node_type: str = "concept"  # "concept", "agent", "tool", "memory"
    activity_count: int = 0
    last_active_time: float = field(default_factory=time.time)


@dataclass
class TopologyEdge:
    source_id: str
    target_id: str
    weight: float = 1.0
    causal_transfer: float = 0.5
    last_interaction: float = field(default_factory=time.time)


class DynamicTopologyEngine:
    """
    Dynamic graph topology G = (V, E) with multi-factor routing metric:
    R(i, j) = alpha * S_sem + beta * S_struct + gamma * S_causal + delta * S_temp
    """

    def __init__(
        self,
        alpha: float = 0.35,  # Semantic weight
        beta: float = 0.25,   # Structural weight
        gamma: float = 0.25,  # Causal weight
        delta: float = 0.15,  # Temporal recency weight
    ) -> None:
        total = alpha + beta + gamma + delta
        if total <= 0:
            raise ValueError("Weights sum must be > 0")
        self.alpha = alpha / total
        self.beta = beta / total
        self.gamma = gamma / total
        self.delta = delta / total

        self.nodes: Dict[str, TopologyNode] = {}
        self.edges: Dict[Tuple[str, str], TopologyEdge] = {}
        self.adjacency: Dict[str, Set[str]] = {}

    def add_node(self, node_id: str, semantic_vec: List[float], node_type: str = "concept") -> None:
        self.nodes[node_id] = TopologyNode(
            node_id=node_id,
            semantic_vec=semantic_vec,
            node_type=node_type,
        )
        if node_id not in self.adjacency:
            self.adjacency[node_id] = set()

    def add_edge(self, u: str, v: str, weight: float = 1.0, causal_transfer: float = 0.5) -> None:
        if u not in self.nodes or v not in self.nodes:
            raise KeyError(f"Both nodes must exist in topology: {u}, {v}")
        self.edges[(u, v)] = TopologyEdge(
            source_id=u,
            target_id=v,
            weight=weight,
            causal_transfer=causal_transfer,
        )
        self.adjacency[u].add(v)

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        dot = sum(a * b for a, b in zip(vec1, vec2, strict=True))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        if norm1 <= 1e-9 or norm2 <= 1e-9:
            return 0.0
        return max(0.0, min(1.0, dot / (norm1 * norm2)))

    def _structural_similarity(self, u: str, v: str) -> float:
        """Jaccard similarity of graph neighborhoods."""
        nbrs_u = self.adjacency.get(u, set())
        nbrs_v = self.adjacency.get(v, set())
        union_len = len(nbrs_u.union(nbrs_v))
        if union_len == 0:
            return 0.0
        return len(nbrs_u.intersection(nbrs_v)) / union_len

    def compute_routing_score(self, u: str, v: str, current_time: Optional[float] = None) -> float:
        """
        Calculates multi-factor routing score R(u, v).
        """
        if u not in self.nodes or v not in self.nodes:
            return 0.0

        node_u = self.nodes[u]
        node_v = self.nodes[v]
        edge = self.edges.get((u, v))

        # 1. Semantic score
        s_sem = self._cosine_similarity(node_u.semantic_vec, node_v.semantic_vec)

        # 2. Structural score
        s_struct = self._structural_similarity(u, v)

        # 3. Causal score
        s_causal = edge.causal_transfer if edge else 0.1

        # 4. Temporal score (exponential decay based on delta t)
        t_now = current_time if current_time is not None else time.time()
        last_t = edge.last_interaction if edge else min(node_u.last_active_time, node_v.last_active_time)
        dt = max(0.0, t_now - last_t)
        s_temp = math.exp(-dt / 3600.0)  # 1 hour characteristic half-life

        r_score = (
            self.alpha * s_sem
            + self.beta * s_struct
            + self.gamma * s_causal
            + self.delta * s_temp
        )
        return round(r_score, 4)

    def compute_betti_numbers(self) -> Tuple[int, int]:
        """
        Computes 0th and 1st Betti numbers of the undirected skeleton of the topology graph:
        b_0 = Number of connected components
        b_1 = Number of independent cycles/loops (dim(H_1) = |E| - |V| + b_0)
        """
        visited: Set[str] = set()
        components = 0

        # Build undirected graph for homology calculation
        undirected_adj: Dict[str, Set[str]] = {node_id: set() for node_id in self.nodes}
        for (u, v) in self.edges:
            undirected_adj[u].add(v)
            undirected_adj[v].add(u)

        for node_id in self.nodes:
            if node_id not in visited:
                components += 1
                queue = [node_id]
                visited.add(node_id)
                while queue:
                    curr = queue.pop(0)
                    for nbr in undirected_adj.get(curr, set()):
                        if nbr not in visited:
                            visited.add(nbr)
                            queue.append(nbr)

        v_count = len(self.nodes)
        # Undirected edge count
        unique_edges = set(tuple(sorted([u, v])) for u, v in self.edges)
        e_count = len(unique_edges)

        b_0 = components
        b_1 = max(0, e_count - v_count + b_0)
        return b_0, b_1


# ============================================================================
# Layer 3: Event-Driven Temporal State Engine
# ============================================================================

@dataclass
class ComputationEvent:
    event_id: str
    event_type: str  # "energy_injection", "topology_mutate", "task_dispatch", "feedback"
    payload: Dict[str, Any]
    source: str
    priority: int = 1
    timestamp: float = field(default_factory=time.time)


@dataclass
class AFTCompositeState:
    step: int
    field_energy: float
    betti_numbers: Tuple[int, int]
    active_agent_count: int
    pending_events_count: int
    utility_score: float = 0.0


class EventDrivenTemporalEngine:
    """
    Event-native state transition engine:
    X_{t+1} = Phi(X_t, e_i)
    Advances computation strictly upon discrete event arrivals.
    """

    def __init__(self) -> None:
        self.event_queue: List[ComputationEvent] = []
        self.history: List[AFTCompositeState] = []
        self.step_counter: int = 0

    def push_event(self, event: ComputationEvent) -> None:
        self.event_queue.append(event)
        # Sort by priority descending, then timestamp ascending
        self.event_queue.sort(key=lambda e: (-e.priority, e.timestamp))

    def step(
        self,
        info_field: InformationField,
        topology: DynamicTopologyEngine,
    ) -> Optional[AFTCompositeState]:
        """
        Pops the highest priority event and applies state transition Phi.
        """
        if not self.event_queue:
            return None

        event = self.event_queue.pop(0)
        self.step_counter += 1

        # Event dispatch handlers
        if event.event_type == "energy_injection":
            cell = int(event.payload.get("cell", 0))
            amount = float(event.payload.get("amount", 1.0))
            info_field.inject_energy(cell, amount)
            info_field.step_diffusion()

        elif event.event_type == "topology_mutate":
            action = event.payload.get("action")
            if action == "add_edge":
                u = str(event.payload.get("u"))
                v = str(event.payload.get("v"))
                topology.add_edge(u, v)

        betti = topology.compute_betti_numbers()
        state = AFTCompositeState(
            step=self.step_counter,
            field_energy=round(info_field.total_energy, 4),
            betti_numbers=betti,
            active_agent_count=len(topology.nodes),
            pending_events_count=len(self.event_queue),
        )
        self.history.append(state)
        return state


# ============================================================================
# Layer 5: Recursive Evolution Engine (Utility Function J)
# ============================================================================

@dataclass
class ArchitectureCandidateSpec:
    candidate_id: str
    generation: int
    quality_score: float       # Q_k in [0.0, 1.0]
    generalization_score: float # G_k in [0.0, 1.0]
    robustness_score: float    # R_k in [0.0, 1.0]
    compute_cost: float        # C_k in [0.0, 1.0]
    latency: float             # L_k in [0.0, 1.0]
    metadata: Dict[str, Any] = field(default_factory=dict)


class RecursiveEvolutionEngine:
    """
    Formal multi-objective evaluation engine:
    J(a_k) = w1 * Q_k + w2 * G_k + w3 * R_k - w4 * C_k - w5 * L_k
    """

    def __init__(
        self,
        w_quality: float = 0.35,
        w_generalization: float = 0.25,
        w_robustness: float = 0.20,
        w_cost: float = 0.10,
        w_latency: float = 0.10,
    ) -> None:
        self.w_quality = w_quality
        self.w_generalization = w_generalization
        self.w_robustness = w_robustness
        self.w_cost = w_cost
        self.w_latency = w_latency
        self.candidates: List[ArchitectureCandidateSpec] = []

    def evaluate_utility(self, candidate: ArchitectureCandidateSpec) -> float:
        """
        Calculates scalar utility J(a_k).
        """
        j_val = (
            self.w_quality * candidate.quality_score
            + self.w_generalization * candidate.generalization_score
            + self.w_robustness * candidate.robustness_score
            - self.w_cost * candidate.compute_cost
            - self.w_latency * candidate.latency
        )
        return round(j_val, 4)

    def select_best_candidate(
        self, candidates: Sequence[ArchitectureCandidateSpec]
    ) -> Optional[ArchitectureCandidateSpec]:
        """
        Selects candidate maximizing formal utility function J(a_k).
        """
        if not candidates:
            return None
        return max(candidates, key=self.evaluate_utility)


# ============================================================================
# AFT-X Master Controller
# ============================================================================

class AFTXEngine:
    """
    Master coordinator for Adaptive Field Topology Intelligence (AFT-X).
    Integrates continuous information fields, dynamic graph topologies,
    event-native temporal state progression, and recursive utility scoring.
    """

    def __init__(self, num_field_cells: int = 16) -> None:
        self.field = InformationField(num_cells=num_field_cells)
        self.topology = DynamicTopologyEngine()
        self.temporal_engine = EventDrivenTemporalEngine()
        self.evolution_engine = RecursiveEvolutionEngine()

    def submit_event(self, event_type: str, payload: Dict[str, Any], source: str, priority: int = 1) -> str:
        event_id = hashlib.sha256(f"{event_type}_{time.time_ns()}".encode("utf-8")).hexdigest()[:16]
        event = ComputationEvent(
            event_id=event_id,
            event_type=event_type,
            payload=payload,
            source=source,
            priority=priority,
        )
        self.temporal_engine.push_event(event)
        return event_id

    def advance_simulation(self, max_steps: int = 10) -> List[AFTCompositeState]:
        """Runs the event loop until event queue is exhausted or max_steps reached."""
        states: List[AFTCompositeState] = []
        for _ in range(max_steps):
            st = self.temporal_engine.step(self.field, self.topology)
            if st is None:
                break
            states.append(st)
        return states
