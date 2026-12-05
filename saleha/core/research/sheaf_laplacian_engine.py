"""Saleha Core: Topological Cellular Sheaf Laplacian Multi-Agent Agreement Engine.

Implements Robert Ghrist and Michael Robinson's Cellular Sheaf Theory on graphs:
1. Agent Stalks: Stalk vector spaces F(v) on vertices, representing heterogeneous agent belief states.
2. Edge Stalks & Restriction Maps: F(e) on edges with linear coordinate transforms F_{v <= e}.
3. Sheaf Coboundary Operator: delta: C^0(G, F) -> C^1(G, F) calculating semantic discrepancies.
4. Sheaf Laplacian: L_F = delta^T delta (positive semi-definite block matrix).
5. Harmonic Global Sections: ker(L_F) = H^0(G, F) representing true multi-agent consensus.
6. Sheaf Dirichlet Energy: E(x) = x^T L_F x = ||delta x||^2, measuring global dissonance.
7. Cohomological Obstruction Locator: Identifies the exact edge causing consensus deadlock.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class SheafEdge:
    """A directed edge in the sheaf graph with linear restriction maps."""
    source_id: str
    target_id: str
    source_restriction: List[List[float]]  # d_e x d_v matrix
    target_restriction: List[List[float]]  # d_e x d_v matrix
    edge_dim: int


@dataclass
class SheafConsensusResult:
    """Diagnostic report from Sheaf Laplacian evaluation and harmonic diffusion."""
    session_id: str
    total_agents: int
    total_edges: int
    initial_dirichlet_energy: float
    final_dirichlet_energy: float
    is_harmonic_consensus: bool
    obstruction_edges: List[Tuple[str, str, float]]
    diffusion_steps_executed: int
    duration_ms: float


class CellularSheafLaplacianEngine:
    """
    Topological Consensus and Dissonance Detection Engine.
    Uses cellular sheaf cohomology to mathematically verify whether distributed multi-agent
    opinions admit a global consensus section H^0(G, F), or possess irreconcilable topological defects.
    """

    def __init__(self, default_dim: int = 2):
        self.default_dim = default_dim
        self.vertices: Dict[str, int] = {}  # agent_id -> dimension
        self.edges: List[SheafEdge] = []

    def add_agent(self, agent_id: str, dim: Optional[int] = None) -> None:
        """Registers an agent node with its belief stalk dimension."""
        self.vertices[agent_id] = dim or self.default_dim

    def add_sheaf_edge(
        self,
        source_id: str,
        target_id: str,
        source_restriction: Optional[List[List[float]]] = None,
        target_restriction: Optional[List[List[float]]] = None,
        edge_dim: Optional[int] = None,
    ) -> None:
        """
        Adds a directed edge between two agents with linear coordinate transforms.
        Defaults to identity restriction maps (trivial sheaf / standard Laplacian).
        """
        dim = edge_dim or self.default_dim
        # Default to identity matrix of size (dim x dim)
        identity = [[1.0 if r == c else 0.0 for c in range(dim)] for r in range(dim)]

        src_res = source_restriction if source_restriction is not None else identity
        tgt_res = target_restriction if target_restriction is not None else identity

        self.edges.append(SheafEdge(
            source_id=source_id,
            target_id=target_id,
            source_restriction=src_res,
            target_restriction=tgt_res,
            edge_dim=dim,
        ))

    def evaluate_coboundary(self, agent_states: Dict[str, List[float]]) -> Dict[int, List[float]]:
        """
        Computes the sheaf coboundary (delta x)_e for each edge:
        (delta x)_e = F_{target <= e}(x_target) - F_{source <= e}(x_source)
        """
        coboundary_residuals: Dict[int, List[float]] = {}

        for idx, edge in enumerate(self.edges):
            src_state = agent_states.get(edge.source_id, [0.0] * edge.edge_dim)
            tgt_state = agent_states.get(edge.target_id, [0.0] * edge.edge_dim)

            # Matrix-vector products
            src_proj = self._mat_vec_mul(edge.source_restriction, src_state)
            tgt_proj = self._mat_vec_mul(edge.target_restriction, tgt_state)

            # Residual difference on edge stalk
            residual = [tgt_proj[i] - src_proj[i] for i in range(edge.edge_dim)]
            coboundary_residuals[idx] = residual

        return coboundary_residuals

    def compute_dirichlet_energy(self, agent_states: Dict[str, List[float]]) -> float:
        """
        Calculates Sheaf Dirichlet Energy E(x) = sum_e ||(delta x)_e||^2.
        Zero energy mathematically certifies global consensus H^0(G, F).
        """
        residuals = self.evaluate_coboundary(agent_states)
        energy = 0.0
        for res in residuals.values():
            energy += sum(val * val for val in res)
        return energy

    def detect_obstructions(
        self, agent_states: Dict[str, List[float]], threshold: float = 1e-4
    ) -> List[Tuple[str, str, float]]:
        """
        Pinpoints edges with high residual norm, isolating the exact pairs of agents
        whose internal models clash (topological obstruction cocycles).
        """
        residuals = self.evaluate_coboundary(agent_states)
        obstructions: List[Tuple[str, str, float]] = []

        for idx, res in residuals.items():
            norm_sq = sum(val * val for val in res)
            if norm_sq > threshold:
                edge = self.edges[idx]
                obstructions.append((edge.source_id, edge.target_id, round(norm_sq, 6)))

        obstructions.sort(key=lambda item: item[2], reverse=True)
        return obstructions

    def diffuse_to_consensus(
        self,
        initial_states: Dict[str, List[float]],
        learning_rate: float = 0.05,
        max_steps: int = 150,
        energy_tolerance: float = 1e-5,
    ) -> Tuple[Dict[str, List[float]], SheafConsensusResult]:
        """
        Diffuses agent opinions via discrete Sheaf Laplacian gradient descent:
        x_{k+1} = x_k - alpha * L_F x_k.
        Drives agent states towards the nearest harmonic global section in ker(L_F).
        """
        start_ns = time.perf_counter_ns()
        session_id = f"sheaf_{uuid.uuid4().hex[:8]}"

        # Copy states to avoid mutating caller inputs
        current_states = {k: list(v) for k, v in initial_states.items()}
        init_energy = self.compute_dirichlet_energy(current_states)

        step_count = 0
        while step_count < max_steps:
            current_energy = self.compute_dirichlet_energy(current_states)
            if current_energy < energy_tolerance:
                break

            # Calculate gradient step for each agent
            grad: Dict[str, List[float]] = {
                aid: [0.0] * self.vertices.get(aid, self.default_dim)
                for aid in self.vertices
            }

            for edge in self.edges:
                src_state = current_states.get(edge.source_id, [0.0] * edge.edge_dim)
                tgt_state = current_states.get(edge.target_id, [0.0] * edge.edge_dim)

                src_proj = self._mat_vec_mul(edge.source_restriction, src_state)
                tgt_proj = self._mat_vec_mul(edge.target_restriction, tgt_state)

                residual = [tgt_proj[i] - src_proj[i] for i in range(edge.edge_dim)]

                # Backproject to source: grad_src = - F_{src}^T * residual
                src_grad_contrib = self._mat_transpose_vec_mul(edge.source_restriction, residual)
                for i in range(len(src_grad_contrib)):
                    grad[edge.source_id][i] -= src_grad_contrib[i]

                # Backproject to target: grad_tgt = + F_{tgt}^T * residual
                tgt_grad_contrib = self._mat_transpose_vec_mul(edge.target_restriction, residual)
                for i in range(len(tgt_grad_contrib)):
                    grad[edge.target_id][i] += tgt_grad_contrib[i]

            # Update states: x = x - learning_rate * grad
            for aid in self.vertices:
                dim = self.vertices[aid]
                for i in range(dim):
                    current_states[aid][i] -= learning_rate * grad[aid][i]

            step_count += 1

        final_energy = self.compute_dirichlet_energy(current_states)
        duration_ms = (time.perf_counter_ns() - start_ns) / 1_000_000.0

        obstructions = self.detect_obstructions(current_states, threshold=energy_tolerance)

        result = SheafConsensusResult(
            session_id=session_id,
            total_agents=len(self.vertices),
            total_edges=len(self.edges),
            initial_dirichlet_energy=round(init_energy, 6),
            final_dirichlet_energy=round(final_energy, 6),
            is_harmonic_consensus=(final_energy < energy_tolerance),
            obstruction_edges=obstructions,
            diffusion_steps_executed=step_count,
            duration_ms=round(duration_ms, 3),
        )

        return current_states, result

    @staticmethod
    def _mat_vec_mul(mat: List[List[float]], vec: List[float]) -> List[float]:
        """Multiplies matrix M by vector v."""
        rows = len(mat)
        cols = len(mat[0]) if rows > 0 else 0
        out = [0.0] * rows
        for r in range(rows):
            s = 0.0
            for c in range(min(cols, len(vec))):
                s += mat[r][c] * vec[c]
            out[r] = s
        return out

    @staticmethod
    def _mat_transpose_vec_mul(mat: List[List[float]], vec: List[float]) -> List[float]:
        """Multiplies transpose of matrix M by vector v."""
        rows = len(mat)
        cols = len(mat[0]) if rows > 0 else 0
        out = [0.0] * cols
        for c in range(cols):
            s = 0.0
            for r in range(min(rows, len(vec))):
                s += mat[r][c] * vec[r]
            out[c] = s
        return out

