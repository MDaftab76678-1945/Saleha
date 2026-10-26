"""
Saleha Core: Syntax-Code Graph (SCG) Engine.

Fuses Abstract Syntax Tree (AST), linear token flow, and data-flow (use-def chains)
into a unified directed graph suitable for Graph Neural Networks (GNNs),
Type-4 clone detection, and relational code reasoning.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class SCGNode:
    """A node in the Syntax-Code Graph."""
    node_id: int
    node_type: str
    text: str
    is_token: bool = False
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SCGEdge:
    """A typed directed edge in the Syntax-Code Graph."""
    source_id: int
    target_id: int
    edge_type: str  # "AST_CHILD" | "NEXT_TOKEN" | "DATA_FLOW"


@dataclass
class SCGGraph:
    """Complete in-memory Syntax-Code Graph."""
    nodes: List[SCGNode]
    edges: List[SCGEdge]
    num_nodes: int
    num_edges: int

    def get_adjacency_list(self) -> Dict[int, List[Tuple[int, str]]]:
        """Returns adjacency map: source -> list of (target, edge_type)."""
        adj: Dict[int, List[Tuple[int, str]]] = {n.node_id: [] for n in self.nodes}
        for e in self.edges:
            adj.setdefault(e.source_id, []).append((e.target_id, e.edge_type))
        return adj

    def to_tensor_data(self) -> Dict[str, Any]:
        """
        Converts the graph into numerical tensor matrices.
        Returns node_features, edge_index, and edge_attr in raw lists/tuples
        for zero-dependency runtime execution.
        """
        unique_types = sorted(list(set(n.node_type for n in self.nodes)))
        type_to_idx = {t: i for i, t in enumerate(unique_types)}
        num_types = len(unique_types)

        # Node features: One-hot type (dim: num_types) + is_token flag (1 dim) + text length normalized (1 dim)
        feat_dim = num_types + 2
        node_features: List[List[float]] = []
        for n in self.nodes:
            vec = [0.0] * feat_dim
            vec[type_to_idx[n.node_type]] = 1.0
            vec[num_types] = 1.0 if n.is_token else 0.0
            vec[num_types + 1] = min(1.0, len(n.text) / 32.0)
            node_features.append(vec)

        # Edge index [2, E] and edge attr [E, 3]
        edge_types = ["AST_CHILD", "NEXT_TOKEN", "DATA_FLOW"]
        edge_type_map = {t: i for i, t in enumerate(edge_types)}

        edge_index: Tuple[List[int], List[int]] = ([], [])
        edge_attr: List[List[float]] = []

        for e in self.edges:
            edge_index[0].append(e.source_id)
            edge_index[1].append(e.target_id)

            e_vec = [0.0, 0.0, 0.0]
            if e.edge_type in edge_type_map:
                e_vec[edge_type_map[e.edge_type]] = 1.0
            edge_attr.append(e_vec)

        return {
            "node_features": node_features,
            "edge_index": edge_index,
            "edge_attr": edge_attr,
            "num_nodes": self.num_nodes,
            "num_edges": self.num_edges,
            "feature_dim": feat_dim,
        }

    def to_torch_tensors(self) -> Tuple[Any, Any, Any]:
        """
        Converts graph data into PyTorch tensors:
        (x [N, D], edge_index [2, E], edge_attr [E, 3]).
        Requires torch to be available.
        """
        import importlib
        torch = importlib.import_module("torch")

        data = self.to_tensor_data()
        x = torch.tensor(data["node_features"], dtype=torch.float32)
        edge_index = torch.tensor(data["edge_index"], dtype=torch.long)
        edge_attr = torch.tensor(data["edge_attr"], dtype=torch.float32)
        return x, edge_index, edge_attr


class SCGParser:
    """
    Parses Python source code into a 3-way Syntax-Code Graph (SCG).
    """

    @classmethod
    def build_graph(cls, source_code: str) -> SCGGraph:
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            tree = ast.Module(body=[], type_ignores=[])

        nodes: List[SCGNode] = []
        edges: List[SCGEdge] = []
        token_nodes: List[int] = []
        last_var_def: Dict[str, int] = {}  # var_name -> last node_id

        def traverse(ast_node: ast.AST, parent_id: Optional[int] = None) -> int:
            current_id = len(nodes)
            node_type = type(ast_node).__name__

            text = ""
            if isinstance(ast_node, ast.Name):
                text = ast_node.id
            elif isinstance(ast_node, ast.Constant):
                text = str(ast_node.value)
            elif isinstance(ast_node, ast.FunctionDef):
                text = ast_node.name
            elif isinstance(ast_node, ast.arg):
                text = ast_node.arg
            elif hasattr(ast_node, "name"):
                text = str(getattr(ast_node, "name"))

            is_token = len(list(ast.iter_child_nodes(ast_node))) == 0
            scg_node = SCGNode(
                node_id=current_id,
                node_type=node_type,
                text=text,
                is_token=is_token,
            )
            nodes.append(scg_node)

            # 1. AST_CHILD edge
            if parent_id is not None:
                edges.append(SCGEdge(source_id=parent_id, target_id=current_id, edge_type="AST_CHILD"))

            # 2. Sequential token flow
            if is_token and text:
                token_nodes.append(current_id)

            # 3. Data-Flow edge tracking (reaching definitions & use-def)
            if isinstance(ast_node, ast.Name):
                var_name = ast_node.id
                if var_name in last_var_def:
                    edges.append(
                        SCGEdge(
                            source_id=last_var_def[var_name],
                            target_id=current_id,
                            edge_type="DATA_FLOW",
                        )
                    )
                last_var_def[var_name] = current_id

            for child in ast.iter_child_nodes(ast_node):
                traverse(child, parent_id=current_id)

            return current_id

        traverse(tree)

        # 4. Add NEXT_TOKEN edges across sequential leaf tokens
        for i in range(len(token_nodes) - 1):
            edges.append(
                SCGEdge(
                    source_id=token_nodes[i],
                    target_id=token_nodes[i + 1],
                    edge_type="NEXT_TOKEN",
                )
            )

        return SCGGraph(
            nodes=nodes,
            edges=edges,
            num_nodes=len(nodes),
            num_edges=len(edges),
        )


__all__ = [
    "SCGNode",
    "SCGEdge",
    "SCGGraph",
    "SCGParser",
]
