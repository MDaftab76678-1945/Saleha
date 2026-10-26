"""Unit tests for CPGContextSlicer and 3-Tier Hierarchical Context Slicing."""

import unittest

from saleha.core.cognitive.cpg_context_slicer import (
    CPGContextSlicer,
    HierarchicalContextSlice,
    cpg_context_slicer,
)

SAMPLE_CODE = '''import os
import sys

GLOBAL_CONFIG = {"debug": True}

def helper_alpha(x: int) -> int:
    """Helper alpha docstring."""
    return x * 2

def helper_beta(y: int) -> int:
    """Helper beta calls helper_alpha."""
    return helper_alpha(y) + 1

def target_worker(data: list) -> int:
    """Main target function under test."""
    total = 0
    for item in data:
        total += helper_beta(item)
    return total

def unrelated_gamma(z: str) -> str:
    """Completely independent function."""
    return z.upper()

class ServiceContainer:
    """Service container class."""
    def __init__(self, name: str):
        self.name = name

    def execute(self) -> None:
        """Execute method."""
        pass
'''


class TestCPGContextSlicer(unittest.TestCase):
    def setUp(self) -> None:
        self.slicer = CPGContextSlicer()

    def test_extract_symbol_outline(self) -> None:
        outline = self.slicer.extract_symbol_outline(SAMPLE_CODE)
        self.assertIn("def helper_alpha(x):", outline)
        self.assertIn("def helper_beta(y):", outline)
        self.assertIn("def target_worker(data):", outline)
        self.assertIn("class ServiceContainer:", outline)
        self.assertIn("def execute(self):", outline)
        # Should NOT include function body implementations
        self.assertNotIn("return x * 2", outline)

    def test_extract_call_graph_slice(self) -> None:
        slice_2hop = self.slicer.extract_call_graph_slice(SAMPLE_CODE, target_symbol="target_worker", depth=2)
        # helper_beta is direct callee (1 hop)
        self.assertIn("helper_beta", slice_2hop)
        # helper_alpha is indirect callee (2 hops)
        self.assertIn("helper_alpha", slice_2hop)
        # unrelated_gamma is not connected
        self.assertNotIn("unrelated_gamma", slice_2hop)

    def test_slice_hierarchical_structure(self) -> None:
        res: HierarchicalContextSlice = self.slicer.slice_hierarchical(
            SAMPLE_CODE,
            target_symbol="target_worker",
            max_tokens=32768,
        )
        self.assertEqual(res.target_symbol, "target_worker")
        self.assertTrue(len(res.tier1_outline) > 0)
        self.assertTrue(len(res.tier2_call_graph) > 0)
        self.assertTrue(len(res.tier3_working_slice) > 0)
        self.assertGreater(res.total_tokens_est, 0)

        # Render prompt context markdown check
        rendered = res.render_prompt_context()
        self.assertIn("### Tier 1: Repository & Global Symbol Outlines", rendered)
        self.assertIn("### Tier 2: Call-Graph Blast Radius", rendered)
        self.assertIn("### Tier 3: Active Working Slice", rendered)
        self.assertIn("def target_worker", rendered)

    def test_singleton_export(self) -> None:
        self.assertIsInstance(cpg_context_slicer, CPGContextSlicer)


if __name__ == "__main__":
    unittest.main()
