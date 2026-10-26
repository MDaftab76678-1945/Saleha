"""
Unit tests for Syntax-Code Graph (SCG) engine.
"""

from __future__ import annotations

import unittest

from saleha.core.cognitive.syntax_code_graph import (
    SCGGraph,
    SCGNode,
    SCGParser,
)


SAMPLE_CODE = """
x = 5
y = x + 2
z = y * x
"""


class TestSyntaxCodeGraph(unittest.TestCase):
    def test_build_graph_structure(self) -> None:
        graph = SCGParser.build_graph(SAMPLE_CODE)
        self.assertIsInstance(graph, SCGGraph)
        self.assertGreater(graph.num_nodes, 0)
        self.assertGreater(graph.num_edges, 0)

        # Ensure all 3 edge types are represented
        edge_types = set(e.edge_type for e in graph.edges)
        self.assertIn("AST_CHILD", edge_types)
        self.assertIn("NEXT_TOKEN", edge_types)
        self.assertIn("DATA_FLOW", edge_types)

    def test_tensor_conversion(self) -> None:
        graph = SCGParser.build_graph(SAMPLE_CODE)
        t_data = graph.to_tensor_data()
        self.assertEqual(len(t_data["node_features"]), graph.num_nodes)
        self.assertEqual(len(t_data["edge_index"][0]), graph.num_edges)
        self.assertEqual(len(t_data["edge_attr"]), graph.num_edges)

    def test_torch_export_if_available(self) -> None:
        graph = SCGParser.build_graph(SAMPLE_CODE)
        try:
            import importlib
            torch = importlib.import_module("torch")
            x, edge_index, edge_attr = graph.to_torch_tensors()
            self.assertEqual(x.shape[0], graph.num_nodes)
            self.assertEqual(edge_index.shape[1], graph.num_edges)
            self.assertEqual(edge_attr.shape[1], 3)
        except (ImportError, RuntimeError):
            pass


if __name__ == "__main__":
    unittest.main()
