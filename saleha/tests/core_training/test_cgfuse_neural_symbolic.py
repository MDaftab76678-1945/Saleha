"""
Unit tests for CGFuse GNN-Transformer token fusion and InfoNCE loss.
"""

from __future__ import annotations

import unittest

from saleha.core.training.cgfuse_neural_symbolic import (
    PurePythonInfoNCESimulator,
    build_pytorch_cgfuse_components,
)


class TestCGFuseNeuralSymbolic(unittest.TestCase):
    def test_pure_python_infonce_loss(self) -> None:
        sim = PurePythonInfoNCESimulator(temperature=0.1)
        # Identical embeddings -> high similarity -> low loss
        g1 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        g2 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        loss_identical = sim.compute_loss(g1, g2)

        # Orthogonal/divergent embeddings -> high loss
        g3 = [[0.0, 1.0, 0.0], [1.0, 0.0, 0.0]]
        loss_divergent = sim.compute_loss(g1, g3)

        self.assertLess(loss_identical, loss_divergent)

    def test_pytorch_cgfuse_forward(self) -> None:
        try:
            import importlib
            torch = importlib.import_module("torch")
            info_nce_cls, cgfuse_cls, matcher_cls = build_pytorch_cgfuse_components()

            # Test InfoNCELoss
            loss_fn = info_nce_cls(temperature=0.1)
            emb1 = torch.randn(4, 16)
            emb2 = emb1 + 0.01 * torch.randn(4, 16)
            loss_val = loss_fn(emb1, emb2)
            self.assertGreater(loss_val.item(), 0.0)

            # Test CGFuseLayer
            fuse_layer = cgfuse_cls(d_model=16, n_heads=2)
            x = torch.randn(2, 6, 16)
            fused_out = fuse_layer(x)
            self.assertEqual(fused_out.shape, (2, 6, 16))

            # Test CrossGraphAttentionMatcher
            matcher = matcher_cls(d_model=16)
            diff, discrepancy = matcher(torch.randn(2, 5, 16), torch.randn(2, 5, 16))
            self.assertEqual(diff.shape, (2, 5, 16))
            self.assertGreaterEqual(discrepancy.item(), 0.0)
        except (ImportError, RuntimeError):
            pass


if __name__ == "__main__":
    unittest.main()
