"""
Unit tests for Gated DeltaNet and Householder Reflection Matrix Memory.
"""

from __future__ import annotations

import unittest

from saleha.core.memory.gated_deltanet_memory import (
    PurePythonHouseholderMemorySimulator,
    build_pytorch_deltanet_kernel,
    is_torch_available,
)


class TestGatedDeltaNetMemory(unittest.TestCase):
    def test_pure_python_householder_erasure(self) -> None:
        mem = PurePythonHouseholderMemorySimulator(key_dim=4, val_dim=4)
        k1 = [1.0, 0.0, 0.0, 0.0]
        v1 = [5.0, 5.0, 5.0, 5.0]

        # 1. Write variable binding: k1 -> v1
        mem.write_and_erase(k1, v1, alpha=1.0, beta=1.0)
        readout_1 = mem.query(k1)
        for r, expected in zip(readout_1, v1, strict=True):
            self.assertAlmostEqual(r, expected, places=4)

        # 2. Overwrite variable binding: k1 -> v2 (surgical erasure of v1)
        v2 = [99.0, 99.0, 99.0, 99.0]
        old_val = mem.write_and_erase(k1, v2, alpha=1.0, beta=1.0)
        for old, v_orig in zip(old_val, v1, strict=True):
            self.assertAlmostEqual(old, v_orig, places=4)

        # Readout must now be v2, not v1 + v2
        readout_2 = mem.query(k1)
        for r, expected in zip(readout_2, v2, strict=True):
            self.assertAlmostEqual(r, expected, places=4)

    def test_pytorch_deltanet_guard(self) -> None:
        if not is_torch_available():
            with self.assertRaises(RuntimeError):
                build_pytorch_deltanet_kernel()
        else:
            import importlib
            torch = importlib.import_module("torch")
            cls = build_pytorch_deltanet_kernel()
            kernel = cls(d_model=32, n_heads=4, head_dim=8)
            x = torch.randn(2, 6, 32)
            out = kernel(x)
            self.assertEqual(out.shape, (2, 6, 32))
