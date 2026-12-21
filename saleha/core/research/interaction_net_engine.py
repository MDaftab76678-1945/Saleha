"""Saleha Core: Lafont Interaction Net Graph Particle Reduction Engine.

Implements Yves Lafont's Interaction Combinators (1997):
A confluent, stackless, environment-free graph-rewriting runtime where
computation proceeds purely through constant-time O(1) particle interactions
between principal ports:
1. Annihilation: Matching nodes (CON <-> CON, DUP <-> DUP) cancel out instantly.
2. Commutation: Non-matching nodes (CON <-> DUP) duplicate each other orthogonally.
3. Erasure: ERA nodes dissolve trees in linear O(1) steps with zero garbage collection.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple


class NodeType(str, Enum):
    """The foundational node types of Lafont's Interaction Combinators."""
    CON = "CON"  # Constructor (gamma)
    DUP = "DUP"  # Duplicator (delta)
    ERA = "ERA"  # Eraser (epsilon)
    NUM = "NUM"  # Value / Leaf particle


@dataclass
class PortRef:
    """A port pointer referencing a specific node and port slot."""
    node_id: int
    slot: int  # 0: Principal, 1: Aux1, 2: Aux2

    def __hash__(self) -> int:
        return hash((self.node_id, self.slot))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PortRef):
            return False
        return self.node_id == other.node_id and self.slot == other.slot


@dataclass
class INode:
    """A single particle in the interaction graph."""
    id: int
    node_type: NodeType
    label: int = 0  # Label for multi-index duplicators
    value: int = 0  # Numerical payload for NUM particles
    # ports: slot 0 (principal), slot 1 (aux1), slot 2 (aux2)
    ports: Dict[int, Optional[PortRef]] = field(default_factory=lambda: {0: None, 1: None, 2: None})


@dataclass
class InteractionNetReport:
    """Execution telemetry from an interaction net reduction session."""
    session_id: str
    initial_nodes: int
    final_nodes: int
    total_steps: int
    annihilations: int
    commutations: int
    erasures: int
    active_pairs_remaining: int
    duration_ns: int
    duration_ms: float
    is_normal_form: bool
    reclaimed_nodes_count: int


class LafontInteractionEngine:
    """
    Sovereign Interaction Net Graph Rewriting Engine.
    Executes graph particle reductions with zero call stacks, zero activation frames,
    and guaranteed Church-Rosser confluence.
    """

    def __init__(self) -> None:
        self.nodes: Dict[int, INode] = {}
        self._next_id: int = 1
        self.annihilations: int = 0
        self.commutations: int = 0
        self.erasures: int = 0
        self.total_steps: int = 0

    def create_node(self, node_type: NodeType, label: int = 0, value: int = 0) -> INode:
        """Instantiates a new particle node in the interaction space."""
        nid = self._next_id
        self._next_id += 1
        node = INode(id=nid, node_type=node_type, label=label, value=value)
        self.nodes[nid] = node
        return node

    def link(self, node_a: int, slot_a: int, node_b: int, slot_b: int) -> None:
        """Establishes a bidirectional wire between two ports."""
        if node_a not in self.nodes or node_b not in self.nodes:
            raise KeyError(f"Cannot link non-existent nodes: {node_a} <-> {node_b}")

        self.nodes[node_a].ports[slot_a] = PortRef(node_id=node_b, slot=slot_b)
        self.nodes[node_b].ports[slot_b] = PortRef(node_id=node_a, slot=slot_a)

    def unlink(self, node_id: int, slot: int) -> Optional[PortRef]:
        """Disconnects a wire from a port slot."""
        if node_id not in self.nodes:
            return None
        target = self.nodes[node_id].ports.get(slot)
        if target and target.node_id in self.nodes:
            self.nodes[target.node_id].ports[target.slot] = None
        self.nodes[node_id].ports[slot] = None
        return target

    def find_active_pairs(self) -> List[Tuple[int, int]]:
        """
        Finds all active pairs in the graph.
        An active pair is formed when two nodes are connected at their principal ports (slot 0).
        """
        pairs: List[Tuple[int, int]] = []
        visited: Set[int] = set()

        for nid, node in self.nodes.items():
            if nid in visited:
                continue
            p0 = node.ports.get(0)
            if p0 and p0.slot == 0 and p0.node_id in self.nodes and p0.node_id != nid:
                other_id = p0.node_id
                pairs.append((min(nid, other_id), max(nid, other_id)))
                visited.add(nid)
                visited.add(other_id)

        return pairs

    def reduce_step(self) -> bool:
        """
        Executes a single atomic O(1) graph interaction step on the first active pair found.
        Returns True if a reduction rule was fired, False if net is in normal form.
        """
        pairs = self.find_active_pairs()
        if not pairs:
            return False

        id_a, id_b = pairs[0]
        node_a = self.nodes[id_a]
        node_b = self.nodes[id_b]

        self.total_steps += 1

        # Rule 1: Erasure (ERA meets any node)
        if node_a.node_type == NodeType.ERA or node_b.node_type == NodeType.ERA:
            self._reduce_erasure(id_a, id_b)
            self.erasures += 1
            return True

        # Rule 2: Annihilation (matching node types and labels meet at principal ports)
        if node_a.node_type == node_b.node_type and node_a.label == node_b.label:
            self._reduce_annihilation(id_a, id_b)
            self.annihilations += 1
            return True

        # Rule 3: Commutation (different node types meet at principal ports, e.g. CON <-> DUP)
        self._reduce_commutation(id_a, id_b)
        self.commutations += 1
        return True

    def _reduce_annihilation(self, id_a: int, id_b: int) -> None:
        """
        Annihilates two matching nodes:
        Slot 1 of A connects to Slot 1 of B; Slot 2 of A connects to Slot 2 of B.
        Both nodes are purged with zero residual memory footprint.
        """
        aux1_a = self.nodes[id_a].ports.get(1)
        aux2_a = self.nodes[id_a].ports.get(2)
        aux1_b = self.nodes[id_b].ports.get(1)
        aux2_b = self.nodes[id_b].ports.get(2)

        # Remove both nodes
        del self.nodes[id_a]
        del self.nodes[id_b]

        # Reconnect wires directly: aux1_a <-> aux1_b
        if aux1_a and aux1_b and aux1_a.node_id in self.nodes and aux1_b.node_id in self.nodes:
            self.link(aux1_a.node_id, aux1_a.slot, aux1_b.node_id, aux1_b.slot)

        # Reconnect wires directly: aux2_a <-> aux2_b
        if aux2_a and aux2_b and aux2_a.node_id in self.nodes and aux2_b.node_id in self.nodes:
            self.link(aux2_a.node_id, aux2_a.slot, aux2_b.node_id, aux2_b.slot)

    def _reduce_commutation(self, id_a: int, id_b: int) -> None:
        """
        Commutes two non-matching nodes (e.g. CON meeting DUP) according to Lafont's rule:
        Nodes duplicate each other outward.
        - b1.p0 connects to aux1_a, b2.p0 connects to aux2_a
        - a1.p0 connects to aux1_b, a2.p0 connects to aux2_b
        - auxiliaries of a and b cross-connect:
          a1.aux1 <-> b1.aux1, a1.aux2 <-> b2.aux1
          a2.aux1 <-> b1.aux2, a2.aux2 <-> b2.aux2
        """
        type_a = self.nodes[id_a].node_type
        label_a = self.nodes[id_a].label
        type_b = self.nodes[id_b].node_type
        label_b = self.nodes[id_b].label

        aux1_a = self.nodes[id_a].ports.get(1)
        aux2_a = self.nodes[id_a].ports.get(2)
        aux1_b = self.nodes[id_b].ports.get(1)
        aux2_b = self.nodes[id_b].ports.get(2)

        # Remove original nodes
        del self.nodes[id_a]
        del self.nodes[id_b]

        # Spawn two new nodes of type B (b1, b2) with label B
        b1 = self.create_node(node_type=type_b, label=label_b)
        b2 = self.create_node(node_type=type_b, label=label_b)

        # Spawn two new nodes of type A (a1, a2) with label A
        a1 = self.create_node(node_type=type_a, label=label_a)
        a2 = self.create_node(node_type=type_a, label=label_a)

        # Cross-connect auxiliary ports between new a and b nodes
        self.link(a1.id, 1, b1.id, 1)
        self.link(a1.id, 2, b2.id, 1)
        self.link(a2.id, 1, b1.id, 2)
        self.link(a2.id, 2, b2.id, 2)

        # Connect principal ports (slot 0) outward to original external wires
        if aux1_a and aux1_a.node_id in self.nodes:
            self.link(b1.id, 0, aux1_a.node_id, aux1_a.slot)
        if aux2_a and aux2_a.node_id in self.nodes:
            self.link(b2.id, 0, aux2_a.node_id, aux2_a.slot)
        if aux1_b and aux1_b.node_id in self.nodes:
            self.link(a1.id, 0, aux1_b.node_id, aux1_b.slot)
        if aux2_b and aux2_b.node_id in self.nodes:
            self.link(a2.id, 0, aux2_b.node_id, aux2_b.slot)

    def _reduce_erasure(self, id_a: int, id_b: int) -> None:
        """
        Erases an active pair containing an ERA particle.
        If ERA meets ERA, both dissolve. If ERA meets a binary node, two ERAs replace it.
        """
        era_id = id_a if self.nodes[id_a].node_type == NodeType.ERA else id_b
        target_id = id_b if era_id == id_a else id_a

        target_node = self.nodes[target_id]
        aux1 = target_node.ports.get(1)
        aux2 = target_node.ports.get(2)

        del self.nodes[era_id]
        del self.nodes[target_id]

        # Spawn two new ERAs targeting the auxiliary ports of the destroyed node
        if aux1 and aux1.node_id in self.nodes:
            era1 = self.create_node(NodeType.ERA)
            self.link(era1.id, 0, aux1.node_id, aux1.slot)

        if aux2 and aux2.node_id in self.nodes:
            era2 = self.create_node(NodeType.ERA)
            self.link(era2.id, 0, aux2.node_id, aux2.slot)

    def reduce_to_normal_form(self, max_steps: int = 1000) -> InteractionNetReport:
        """
        Executes interaction net reductions until no active pairs remain (normal form reached)
        or max_steps budget is reached.
        """
        start_ns = time.perf_counter_ns()
        initial_node_count = len(self.nodes)
        session_id = f"inet_{uuid.uuid4().hex[:8]}"

        step = 0
        while step < max_steps:
            acted = self.reduce_step()
            if not acted:
                break
            step += 1

        duration_ns = time.perf_counter_ns() - start_ns
        remaining_pairs = len(self.find_active_pairs())
        final_node_count = len(self.nodes)

        reclaimed = max(0, initial_node_count - final_node_count)

        return InteractionNetReport(
            session_id=session_id,
            initial_nodes=initial_node_count,
            final_nodes=final_node_count,
            total_steps=self.total_steps,
            annihilations=self.annihilations,
            commutations=self.commutations,
            erasures=self.erasures,
            active_pairs_remaining=remaining_pairs,
            duration_ns=duration_ns,
            duration_ms=round(duration_ns / 1_000_000.0, 3),
            is_normal_form=(remaining_pairs == 0),
            reclaimed_nodes_count=reclaimed,
        )

    def compile_duplication_benchmark(self, depth: int = 2) -> None:
        """
        Synthesizes ``depth`` independent closed CON-DUP active pairs, each
        with ERA boundaries on all auxiliary ports, to benchmark repeated
        graph reduction work.
        """
        if not isinstance(depth, int) or isinstance(depth, bool) or depth < 1:
            raise ValueError("depth must be a positive integer")

        for _ in range(depth):
            con = self.create_node(NodeType.CON)
            dup = self.create_node(NodeType.DUP)

            # Wire principal ports together to create the initial active pair
            self.link(con.id, 0, dup.id, 0)

            # Build closed boundary by attaching ERAs to all auxiliary ports
            era1 = self.create_node(NodeType.ERA)
            era2 = self.create_node(NodeType.ERA)
            era3 = self.create_node(NodeType.ERA)
            era4 = self.create_node(NodeType.ERA)

            self.link(con.id, 1, era1.id, 0)
            self.link(con.id, 2, era2.id, 0)
            self.link(dup.id, 1, era3.id, 0)
            self.link(dup.id, 2, era4.id, 0)
