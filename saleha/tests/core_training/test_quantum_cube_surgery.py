"""
Tests for Quantum Cube TT-SVD Tensor Surgery and factorization utilities.
"""

from __future__ import annotations

import unittest

from saleha.core.training.quantum_cube_surgery import (
    apply_quantum_cube_surgery,
    factorize_into_3d_cube,
    get_quantum_cube_classes,
)


class TestQuantumCubeSurgery(unittest.TestCase):
    def test_factorize_into_3d_cube_known_dimensions(self) -> None:
        test_dimensions = [768, 1536, 2048, 4096, 8960]
        for dim in test_dimensions:
            d1, d2, d3 = factorize_into_3d_cube(dim)
            self.assertEqual(d1 * d2 * d3, dim, f"Failed product check for dim {dim}")
            self.assertGreater(d1, 0)
            self.assertGreater(d2, 0)
            self.assertGreater(d3, 0)

    def test_factorize_cube_spread_is_minimized(self) -> None:
        # For a perfect power like 64 (4*4*4)
        factors = factorize_into_3d_cube(64)
        self.assertEqual(factors[0] * factors[1] * factors[2], 64)
        self.assertEqual(factors, (4, 4, 4))

    def test_invalid_model_structure_raises(self) -> None:
        # If model does not have a transformer layers attribute
        class FakeModel:
            pass

        # If torch is not available, get_quantum_cube_classes raises RuntimeError;
        # if torch is available, it raises ValueError due to invalid structure.
        try:
            with self.assertRaises((ValueError, RuntimeError)):
                apply_quantum_cube_surgery(FakeModel())
        except RuntimeError:
            pass


if __name__ == "__main__":
    unittest.main()
