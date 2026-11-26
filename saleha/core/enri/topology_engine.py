"""Dynamic Topology Engine for ENRI Core v0.1.

Maintains evolving graph G_t = (V, E, W) with structural cost:
    J_G = L_prediction + lambda_1 * C_complexity + lambda_2 * C_instability
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Set, Tuple


def _uf_find(parent: Dict[str, str], x: str) -> str:
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


@dataclass
class TopologyEdge:
    """Directed weighted relation in the knowledge topology."""

    source: str
    target: str
    relation: str
    weight: float = 1.0
    updates: int = 1


@dataclass(frozen=True)
class HypergraphEdge:
    """Joint k-ary relation connecting 2 or more entities simultaneously."""

    nodes: Tuple[str, ...]
    relation: str
    weight: float = 1.0


@dataclass(frozen=True)
class PersistencePoint:
    """Topological Betti summary at a given weight filtration threshold."""

    threshold: float
    active_edges: int
    betti_0_components: int
    betti_1_cycles: int


@dataclass(frozen=True)
class TopologyMetrics:
    """Measurable snapshot of topology state and structural cost."""

    node_count: int
    edge_count: int
    complexity_cost: float
    instability_cost: float
    structural_cost: float


class TopologyEngine:
    """Dynamic knowledge topology with cost-guided pruning and snapshots."""

    def __init__(self, lambda_complexity: float = 0.05, lambda_instability: float = 0.1) -> None:
        self.lambda_complexity = lambda_complexity
        self.lambda_instability = lambda_instability
        self._nodes: Set[str] = set()
        self._edges: Dict[Tuple[str, str, str], TopologyEdge] = {}
        self._hyperedges: Dict[Tuple[Tuple[str, ...], str], HypergraphEdge] = {}
        self._churn_count: int = 0

    def add_hyperedge(
        self,
        nodes: Tuple[str, ...],
        relation: str,
        weight: float = 1.0,
    ) -> HypergraphEdge:
        """Register a joint k-ary hyperedge across multiple entities."""
        ordered = tuple(sorted(set(nodes)))
        if len(ordered) < 2 or not relation:
            raise ValueError("Hyperedge requires at least 2 distinct nodes and a relation")
        for n in ordered:
            self.add_node(n)
        he = HypergraphEdge(nodes=ordered, relation=relation, weight=float(weight))
        self._hyperedges[(ordered, relation)] = he
        self._churn_count += 1
        return he

    def hyperedges(self) -> Tuple[HypergraphEdge, ...]:
        """Return all registered hyperedges in deterministic order."""
        return tuple(self._hyperedges[k] for k in sorted(self._hyperedges))

    def persistent_homology_summary(
        self,
        thresholds: Tuple[float, ...] = (0.2, 0.5, 0.8),
    ) -> Tuple[PersistencePoint, ...]:
        """Compute Betti-0 (components) and Betti-1 (cycles) across weight thresholds."""
        results: List[PersistencePoint] = []
        nodes = sorted(self._nodes)
        for thr in thresholds:
            active = [e for e in self._edges.values() if e.weight >= thr]
            parent: Dict[str, str] = {n: n for n in nodes}

            for e in active:
                ra, rb = _uf_find(parent, e.source), _uf_find(parent, e.target)
                if ra != rb:
                    parent[ra] = rb

            betti_0 = len({_uf_find(parent, n) for n in nodes}) if nodes else 0
            # For an undirected graph projection, cycle rank beta_1 = |E| - |V| + beta_0.
            betti_1 = max(0, len(active) - len(nodes) + betti_0)
            results.append(
                PersistencePoint(
                    threshold=float(thr),
                    active_edges=len(active),
                    betti_0_components=betti_0,
                    betti_1_cycles=betti_1,
                )
            )
        return tuple(results)

    def add_node(self, node_id: str) -> None:
        """Register a concept or process node."""
        if not node_id:
            raise ValueError("node_id must be non-empty")
        if node_id not in self._nodes:
            self._nodes.add(node_id)
            self._churn_count += 1

    def upsert_edge(
        self,
        source: str,
        target: str,
        relation: str = "relates_to",
        weight: float = 1.0,
    ) -> TopologyEdge:
        """Add or update a weighted relation between two nodes."""
        if not source or not target or not relation:
            raise ValueError("source, target, and relation must be non-empty")
        self.add_node(source)
        self.add_node(target)
        key = (source, target, relation)
        existing = self._edges.get(key)
        if existing is None:
            edge = TopologyEdge(source=source, target=target, relation=relation, weight=float(weight))
            self._edges[key] = edge
            self._churn_count += 1
            return edge
        existing.weight = float(weight)
        existing.updates += 1
        self._churn_count += 1
        return existing

    def neighbors(self, node_id: str) -> List[TopologyEdge]:
        """Return outgoing edges from node_id in deterministic order."""
        out = [edge for (src, _, _), edge in self._edges.items() if src == node_id]
        out.sort(key=lambda e: (e.target, e.relation))
        return out

    def prune_below(self, min_weight: float) -> int:
        """Remove weak edges below min_weight and return count removed."""
        to_remove = [key for key, edge in self._edges.items() if edge.weight < min_weight]
        for key in to_remove:
            del self._edges[key]
            self._churn_count += 1
        return len(to_remove)

    def measure(self, prediction_loss: float = 0.0) -> TopologyMetrics:
        """Compute J_G = L_prediction + lambda_1 * C_complexity + lambda_2 * C_instability."""
        node_count = len(self._nodes)
        edge_count = len(self._edges)
        complexity_cost = float(node_count + 2 * edge_count)
        instability_cost = float(self._churn_count) / max(1, node_count + edge_count)
        structural_cost = (
            float(prediction_loss)
            + self.lambda_complexity * complexity_cost
            + self.lambda_instability * instability_cost
        )
        return TopologyMetrics(
            node_count=node_count,
            edge_count=edge_count,
            complexity_cost=complexity_cost,
            instability_cost=instability_cost,
            structural_cost=structural_cost,
        )

    def snapshot(self) -> Dict[str, object]:
        """Return a deterministic serializable snapshot of the topology."""
        edges = sorted(
            (
                {
                    "source": e.source,
                    "target": e.target,
                    "relation": e.relation,
                    "weight": e.weight,
                    "updates": e.updates,
                }
                for e in self._edges.values()
            ),
            key=lambda item: (item["source"], item["target"], item["relation"]),
        )
        return {
            "nodes": sorted(self._nodes),
            "edges": edges,
            "churn_count": self._churn_count,
        }

    def restore(self, snap: Dict[str, object]) -> None:
        """Restore topology state from a snapshot."""
        nodes = snap.get("nodes", [])
        edges = snap.get("edges", [])
        churn = snap.get("churn_count", 0)
        self._nodes = set(nodes) if isinstance(nodes, list) else set()
        self._edges = {}
        if isinstance(edges, list):
            for item in edges:
                if isinstance(item, dict):
                    src = str(item["source"])
                    tgt = str(item["target"])
                    rel = str(item["relation"])
                    self._edges[(src, tgt, rel)] = TopologyEdge(
                        source=src,
                        target=tgt,
                        relation=rel,
                        weight=float(item["weight"]),
                        updates=int(item["updates"]),
                    )
        self._churn_count = int(churn) if isinstance(churn, (int, float)) else 0
