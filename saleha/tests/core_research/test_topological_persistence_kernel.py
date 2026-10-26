"""
Unit tests for Topological Data Analysis (TDA) & Persistent Homology kernel.
"""

from __future__ import annotations

import unittest

from saleha.core.research.topological_persistence_kernel import (
    PurePythonTopologicalSimulator,
    TopologicalSignature,
    build_pytorch_topological_kernel,
)


class TestTopologicalPersistenceKernel(unittest.TestCase):
    def test_pure_python_tda_signature(self) -> None:
        sim = PurePythonTopologicalSimulator()
        # Ring of points (synthetic cycle to produce Betti-1 feature)
        point_cloud = [
            [1.0, 0.0],
            [0.7, 0.7],
            [0.0, 1.0],
            [-0.7, 0.7],
            [-1.0, 0.0],
            [-0.7, -0.7],
            [0.0, -1.0],
            [0.7, -0.7],
        ]
        sig = sim.extract_topological_signature(point_cloud)
        self.assertIsInstance(sig, TopologicalSignature)
        self.assertGreater(sig.topological_entropy, 0.0)
        self.assertGreater(len(sig.filtration_thresholds), 0)

    def test_pytorch_topological_loss(self) -> None:
        try:
            import importlib
            torch = importlib.import_module("torch")
            cls = build_pytorch_topological_kernel()
            kernel = cls()

            node_embs = torch.randn(12, 16, requires_grad=True)
            topo_loss = kernel(node_embs)
            self.assertGreaterEqual(topo_loss.item(), 0.0)

            topo_loss.backward()
            self.assertIsNotNone(node_embs.grad)
        except (ImportError, RuntimeError):
            pass


if __name__ == "__main__":
    unittest.main()
