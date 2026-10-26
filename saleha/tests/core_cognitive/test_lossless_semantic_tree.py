"""
Unit tests for Lossless Semantic Tree (LST) and CST query engine.
"""

from __future__ import annotations

import unittest

from saleha.core.cognitive.lossless_semantic_tree import (
    LSTParser,
    LosslessSemanticTree,
    LSTNode,
    QueryCapture,
)


SAMPLE_CODE = '''# Header comment
def calculate_metrics(alpha, beta=10):
    # Computation step
    x = alpha * 2
    return x + beta

class OptimizationEngine:
    total_runs = 0
'''


class TestLosslessSemanticTree(unittest.TestCase):
    def test_parse_and_lossless_fidelity(self) -> None:
        lst = LSTParser.parse(SAMPLE_CODE)
        self.assertIsInstance(lst, LosslessSemanticTree)
        self.assertEqual(lst.to_source(), SAMPLE_CODE)
        self.assertEqual(lst.root.node_type, "module")

    def test_structural_queries(self) -> None:
        lst = LSTParser.parse(SAMPLE_CODE)
        func_captures = lst.query("(function_definition name: @func)")
        self.assertTrue(any(c.text == "calculate_metrics" for c in func_captures))

        class_captures = lst.query("(class_definition name: @class)")
        self.assertTrue(any(c.text == "OptimizationEngine" for c in class_captures))

        var_captures = lst.query("(assignment left: @var)")
        self.assertTrue(any(c.text in ("x", "total_runs") for c in var_captures))

    def test_find_by_type(self) -> None:
        lst = LSTParser.parse(SAMPLE_CODE)
        funcs = lst.find_by_type("function_definition")
        self.assertEqual(len(funcs), 1)
        self.assertIn("calculate_metrics", funcs[0].text)


if __name__ == "__main__":
    unittest.main()
