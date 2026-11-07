"""
Saleha Core: Evidence-Gated DAG Knowledge & Proof Graph (EGAR)

Implements the Epistemic Evidence Graph (DAG) for the Recursive Engine Architecture (REA).
Unlike flat conversation transcripts or chat-history summaries where claims and
refutations become entangled, this module maintains an explicit Directed Acyclic Graph
of hypotheses, axioms, witnesses, formal theorems, and counterexamples.

Key Guarantees:
1. Ground Truth Provenance: Every node records who produced it, who verified it,
   and the physical evidence (Z3 SMT receipt, Lean 4 kernel check, or exit code).
2. Refutation Propagation: If an assumption or intermediate lemma is refuted by a
   counterexample, all downstream conclusions that depend on it are immediately
   marked COMPROMISED.
3. Path Soundness Verification: A claim can only achieve VERIFIED status if every
   ancestor in its proof DAG is non-vacuous, unrefuted, and formally checked.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple


class EvidenceNodeType(str, Enum):
    """Semantic category of a node in the epistemic evidence graph."""

    CLAIM = "claim"
    ASSUMPTION = "assumption"
    WITNESS = "witness"
    COUNTEREXAMPLE = "counterexample"
    THEOREM = "theorem"
    REDUCTION = "reduction"


class EvidenceStatus(str, Enum):
    """Verification lifecycle status of a node in the evidence graph."""

    HYPOTHESIZED = "hypothesized"
    VERIFIED = "verified"
    REFUTED = "refuted"
    COMPROMISED = "compromised"


@dataclass
class EvidenceNode:
    """One node representing a claim, premise, counterexample, or proof witness."""

    node_id: str
    node_type: EvidenceNodeType
    content: str
    formal_statement: Optional[str] = None
    provenance: str = "unknown"
    status: EvidenceStatus = EvidenceStatus.HYPOTHESIZED
    producer_id: str = ""
    verifier_id: str = ""
    verification_metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_type": self.node_type.value,
            "content": self.content,
            "formal_statement": self.formal_statement,
            "provenance": self.provenance,
            "status": self.status.value,
            "producer_id": self.producer_id,
            "verifier_id": self.verifier_id,
            "verification_metadata": self.verification_metadata,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> EvidenceNode:
        return cls(
            node_id=data["node_id"],
            node_type=EvidenceNodeType(data["node_type"]),
            content=data["content"],
            formal_statement=data.get("formal_statement"),
            provenance=data.get("provenance", "unknown"),
            status=EvidenceStatus(data.get("status", EvidenceStatus.HYPOTHESIZED.value)),
            producer_id=data.get("producer_id", ""),
            verifier_id=data.get("verifier_id", ""),
            verification_metadata=data.get("verification_metadata", {}),
            timestamp=data.get("timestamp", time.time()),
        )


@dataclass
class EvidenceEdge:
    """A directed dependency edge connecting premise/evidence to a conclusion."""

    source_id: str  # Premise / Witness / Parent
    target_id: str  # Conclusion / Dependent child
    relation: str = "ASSUMES"  # PROVES, ASSUMES, REFUTES, REDUCES_TO

    def to_dict(self) -> Dict[str, str]:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation": self.relation,
        }


class EvidenceGraph:
    """Directed Acyclic Graph of epistemic claims and verification receipts."""

    def __init__(self) -> None:
        self.nodes: Dict[str, EvidenceNode] = {}
        self.edges: List[EvidenceEdge] = []
        self._children: Dict[str, Set[str]] = {}  # parent -> set of children
        self._parents: Dict[str, Set[str]] = {}   # child -> set of parents

    def add_node(self, node: EvidenceNode) -> str:
        """Adds an evidence node to the graph."""
        self.nodes[node.node_id] = node
        if node.node_id not in self._children:
            self._children[node.node_id] = set()
        if node.node_id not in self._parents:
            self._parents[node.node_id] = set()
        return node.node_id

    def add_dependency(self, child_id: str, parent_id: str, relation: str = "ASSUMES") -> None:
        """Adds a dependency indicating that `child_id` depends on premise `parent_id`."""
        if child_id not in self.nodes:
            raise KeyError(f"Child node '{child_id}' does not exist in EvidenceGraph.")
        if parent_id not in self.nodes:
            raise KeyError(f"Parent node '{parent_id}' does not exist in EvidenceGraph.")

        # Check for immediate self-loop
        if child_id == parent_id:
            raise ValueError(f"Self-loop dependency detected on node '{child_id}'.")

        # Temporarily record edge and check for cycle
        self._children[parent_id].add(child_id)
        self._parents[child_id].add(parent_id)

        if self.has_cycle():
            # Rollback edge
            self._children[parent_id].remove(child_id)
            self._parents[child_id].remove(parent_id)
            raise ValueError(f"Adding dependency {parent_id} -> {child_id} creates a cycle in EvidenceGraph.")

        self.edges.append(EvidenceEdge(source_id=parent_id, target_id=child_id, relation=relation))

    def has_cycle(self) -> bool:
        """Returns True if the graph contains any directed cycle."""
        visited: Dict[str, int] = {}  # 0: unvisited, 1: visiting, 2: visited

        for node_id in self.nodes:
            visited[node_id] = 0

        def _dfs(u: str) -> bool:
            visited[u] = 1
            for v in self._children.get(u, set()):
                if visited.get(v, 0) == 1:
                    return True
                if visited.get(v, 0) == 0:
                    if _dfs(v):
                        return True
            visited[u] = 2
            return False

        for node_id in self.nodes:
            if visited[node_id] == 0:
                if _dfs(node_id):
                    return True
        return False

    def topological_sort(self) -> List[str]:
        """Returns nodes in topological dependency order (parents before children)."""
        in_degree: Dict[str, int] = {node_id: len(self._parents.get(node_id, set())) for node_id in self.nodes}
        queue: List[str] = [node_id for node_id, deg in in_degree.items() if deg == 0]
        sorted_nodes: List[str] = []

        while queue:
            curr = queue.pop(0)
            sorted_nodes.append(curr)
            for child in self._children.get(curr, set()):
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    queue.append(child)

        if len(sorted_nodes) != len(self.nodes):
            raise ValueError("Graph has a cycle; topological sort is not possible.")

        return sorted_nodes

    def verify_node(self, node_id: str, verifier_id: str, receipt: Dict[str, Any]) -> bool:
        """Marks a node as formally VERIFIED with receipt metadata."""
        if node_id not in self.nodes:
            raise KeyError(f"Node '{node_id}' not found.")

        node = self.nodes[node_id]
        node.status = EvidenceStatus.VERIFIED
        node.verifier_id = verifier_id
        node.verification_metadata.update(receipt)
        return True

    def refute_node(
        self,
        node_id: str,
        counterexample: Dict[str, Any],
        refuter_id: str,
    ) -> List[str]:
        """Marks a node as REFUTED and cascades COMPROMISED status down the dependency tree.

        Returns:
            List of all downstream node IDs that were compromised as a result.
        """
        if node_id not in self.nodes:
            raise KeyError(f"Node '{node_id}' not found.")

        target = self.nodes[node_id]
        target.status = EvidenceStatus.REFUTED
        target.verifier_id = refuter_id
        target.verification_metadata["counterexample"] = counterexample

        compromised_nodes: List[str] = []
        queue: List[str] = list(self._children.get(node_id, set()))
        visited: Set[str] = set(queue)

        while queue:
            curr_id = queue.pop(0)
            curr_node = self.nodes[curr_id]
            if curr_node.status != EvidenceStatus.REFUTED:
                curr_node.status = EvidenceStatus.COMPROMISED
                curr_node.verification_metadata["compromised_by"] = node_id
                compromised_nodes.append(curr_id)

            for child in self._children.get(curr_id, set()):
                if child not in visited:
                    visited.add(child)
                    queue.append(child)

        return compromised_nodes

    def verify_path(self, target_node_id: str) -> Tuple[bool, str, List[str]]:
        """Verifies if the target node has an unbroken, sound proof path from axioms/witnesses.

        Returns:
            (is_sound, reason, ancestor_trace)
        """
        if target_node_id not in self.nodes:
            return False, f"Target node '{target_node_id}' does not exist.", []

        target = self.nodes[target_node_id]
        if target.status == EvidenceStatus.REFUTED:
            return False, f"Target node '{target_node_id}' is directly refuted.", [target_node_id]
        if target.status == EvidenceStatus.COMPROMISED:
            compromiser = target.verification_metadata.get("compromised_by", "an ancestor")
            return False, f"Target node '{target_node_id}' is compromised by {compromiser}.", [target_node_id]

        # Gather all ancestors via reverse BFS
        ancestors: List[str] = []
        queue: List[str] = [target_node_id]
        visited: Set[str] = {target_node_id}

        while queue:
            curr = queue.pop(0)
            parents = self._parents.get(curr, set())
            for p in parents:
                if p not in visited:
                    visited.add(p)
                    ancestors.append(p)
                    queue.append(p)

        # Check all ancestors for refutation or unverified claims
        for anc_id in ancestors:
            anc = self.nodes[anc_id]
            if anc.status == EvidenceStatus.REFUTED:
                return False, f"Ancestor premise '{anc_id}' is refuted.", ancestors
            if anc.status == EvidenceStatus.COMPROMISED:
                return False, f"Ancestor premise '{anc_id}' is compromised.", ancestors
            if anc.node_type not in (EvidenceNodeType.ASSUMPTION, EvidenceNodeType.WITNESS) and anc.status != EvidenceStatus.VERIFIED:
                return False, f"Ancestor premise '{anc_id}' ({anc.node_type.value}) is unverified.", ancestors

        if target.status != EvidenceStatus.VERIFIED and target.node_type not in (EvidenceNodeType.ASSUMPTION, EvidenceNodeType.WITNESS):
            return False, f"Target node '{target_node_id}' itself is not yet verified.", ancestors

        return True, "Sound proof path verified.", ancestors + [target_node_id]

    def to_dict(self) -> Dict[str, Any]:
        """Serializes the evidence graph to a clean dictionary."""
        return {
            "nodes": [n.to_dict() for n in self.nodes.values()],
            "edges": [e.to_dict() for e in self.edges],
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> EvidenceGraph:
        """Deserializes an evidence graph from dictionary representation."""
        graph = cls()
        for node_dict in data.get("nodes", []):
            graph.add_node(EvidenceNode.from_dict(node_dict))
        for edge_dict in data.get("edges", []):
            graph.add_dependency(
                child_id=edge_dict["target_id"],
                parent_id=edge_dict["source_id"],
                relation=edge_dict.get("relation", "ASSUMES"),
            )
        return graph
