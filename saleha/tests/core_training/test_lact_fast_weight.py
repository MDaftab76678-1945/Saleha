"""
Unit tests for LaCT & MesaNet fast-weight engine and Newton-Schulz orthogonalization.
"""

from __future__ import annotations

import unittest

from saleha.core.training.lact_fast_weight import (
    build_pytorch_lact_layer,
    is_torch_available,
    newton_schulz_orthogonalize_py,
)


class TestLaCTFastWeight(unittest.TestCase):
    def test_newton_schulz_pure_python(self) -> None:
        # 3x3 test matrix
        mat = [
            [2.0, 0.5, 0.0],
            [0.1, 1.5, 0.2],
            [0.0, 0.3, 1.8],
        ]
        ortho = newton_schulz_orthogonalize_py(mat, steps=5)
        self.assertEqual(len(ortho), 3)
        self.assertEqual(len(ortho[0]), 3)

        # In an orthogonal matrix, row dot products should be close to 1 on diagonal and 0 off diagonal
        dot_00 = sum(ortho[0][c] * ortho[0][c] for c in range(3))
        dot_01 = sum(ortho[0][c] * ortho[1][c] for c in range(3))
        self.assertAlmostEqual(dot_00, 1.0, delta=0.25)
        self.assertAlmostEqual(dot_01, 0.0, delta=0.25)

    def test_pytorch_lact_guard(self) -> None:
        if not is_torch_available():
            with self.assertRaises(RuntimeError):
                build_pytorch_lact_layer()
        else:
            import importlib
            torch = importlib.import_module("torch")
            cls = build_pytorch_lact_layer()
            layer = cls(d_model=64, fast_rank=16, chunk_size=8)
            x = torch.randn(2, 16, 64)
            out = layer(x)
            self.assertEqual(out.shape, (2, 16, 64))
