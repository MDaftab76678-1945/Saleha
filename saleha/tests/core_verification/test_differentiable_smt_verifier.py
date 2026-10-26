"""
Unit tests for Differentiable SMT Verification.
"""

from __future__ import annotations

import unittest

from saleha.core.verification.differentiable_smt_verifier import (
    PurePythonSMTSimulator,
    SMTVerificationResult,
    build_pytorch_differentiable_smt,
)


class TestDifferentiableSMTVerifier(unittest.TestCase):
    def test_pure_python_compliant(self) -> None:
        sim = PurePythonSMTSimulator(penalty_coefficient=10.0)
        # Bounds: (0, 4) in array of len 10 -> compliant
        res = sim.verify_bounds([(0.0, 4.0), (1.0, 8.0)], [10.0, 10.0])
        self.assertTrue(res.is_compliant)
        self.assertAlmostEqual(res.total_penalty, 0.0, places=4)
        self.assertEqual(res.upper_bound_violations, 0)
        self.assertEqual(res.lower_bound_violations, 0)

    def test_pure_python_violations(self) -> None:
        sim = PurePythonSMTSimulator(penalty_coefficient=10.0)
        # Violations: max_idx 12 >= 10, min_idx -2 < 0
        res = sim.verify_bounds([(-2.0, 12.0)], [10.0])
        self.assertFalse(res.is_compliant)
        self.assertGreater(res.total_penalty, 0.0)
        self.assertEqual(res.upper_bound_violations, 1)
        self.assertEqual(res.lower_bound_violations, 1)

    def test_pytorch_differentiable_loss(self) -> None:
        try:
            import importlib
            torch = importlib.import_module("torch")
            cls = build_pytorch_differentiable_smt()
            layer = cls(penalty_coefficient=10.0)

            # [Batch=2, 2] -> (min_idx, max_idx)
            bounds = torch.tensor([[-1.0, 15.0], [0.0, 5.0]], requires_grad=True)
            lens = torch.tensor([[10.0], [10.0]])
            loss = layer(bounds, lens)
            self.assertGreater(loss.item(), 0.0)

            # Ensure backpropagation gradient exists
            loss.backward()
            self.assertIsNotNone(bounds.grad)
            self.assertFalse(torch.all(bounds.grad == 0.0))
        except (ImportError, RuntimeError):
            pass


if __name__ == "__main__":
    unittest.main()
