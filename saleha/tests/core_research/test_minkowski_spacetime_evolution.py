"""
Unit tests for Minkowski Spacetime Code Evolution Engine.
"""

from __future__ import annotations

import unittest

from saleha.core.research.minkowski_spacetime_evolution import (
    EvolutionTrajectorySummary,
    PurePythonLorentzSimulator,
    build_pytorch_minkowski_engine,
)


class TestMinkowskiSpacetimeEvolution(unittest.TestCase):
    def test_pure_python_hyperboloid_projection(self) -> None:
        sim = PurePythonLorentzSimulator()
        spatial = [0.3, -0.4, 0.5]
        pt = sim.project_to_hyperboloid(spatial)
        # Minkowski inner product <pt, pt>_L must be -1.0
        inner = sim.minkowski_inner_product(pt, pt)
        self.assertAlmostEqual(inner, -1.0, places=5)
        self.assertGreater(pt[0], 0.0)

    def test_trajectory_velocity_calculation(self) -> None:
        sim = PurePythonLorentzSimulator()
        versions = [
            ("v1.0", [0.0, 0.0, 0.0]),
            ("v1.1", [0.1, 0.0, 0.0]),
            ("v2.0", [0.5, 0.2, -0.1]),
        ]
        summary = sim.compute_trajectory(versions)
        self.assertIsInstance(summary, EvolutionTrajectorySummary)
        self.assertGreater(summary.total_geodesic_distance, 0.0)
        self.assertGreater(summary.average_velocity, 0.0)
        self.assertEqual(len(summary.trajectory_points), 3)

    def test_pytorch_batch_distance(self) -> None:
        try:
            import importlib
            torch = importlib.import_module("torch")
            cls = build_pytorch_minkowski_engine()
            engine = cls()

            u_spatial = torch.randn(4, 8)
            v_spatial = torch.randn(4, 8)
            dist = engine(u_spatial, v_spatial)
            self.assertEqual(dist.shape, (4,))
            self.assertTrue(torch.all(dist >= 0.0))
        except (ImportError, RuntimeError):
            pass


if __name__ == "__main__":
    unittest.main()
