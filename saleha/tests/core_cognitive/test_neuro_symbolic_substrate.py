"""
Unit and mathematical property tests for Non-Autoregressive Neuro-Symbolic Cognitive Substrate.
Validates:
1. H-JEPA continuous topological state mapping & VICReg loss computation.
2. Neural ODE continuous RK4 dynamics & energy-based trajectory optimization.
3. Symbolic invariant manifold hard constraint projection.
4. OWM fast-weight null-space plasticity & non-catastrophic forgetting proof.
5. End-to-end cognitive substrate convergence cycle.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from saleha.core.cognitive.neuro_symbolic_substrate import (
    CognitiveSubstrate,
    ContinuousWorldModel,
    DualWeightPlasticityEngine,
    SymbolicConstraintProjector,
    TopologicalEncoder,
    cognitive_substrate,
)


class TestNeuroSymbolicSubstrate(unittest.TestCase):
    def setUp(self) -> None:
        self.substrate = CognitiveSubstrate(input_dim=16, latent_dim=8, action_dim=4)

    def test_topological_encoder_and_vicreg_loss(self) -> None:
        encoder = TopologicalEncoder(input_dim=16, latent_dim=8)
        raw_x = [0.5, -0.2, 0.9, 0.1]
        latent = encoder.encode(raw_x)

        self.assertEqual(latent.dimension, 8)
        self.assertEqual(len(latent.vector), 8)
        # Bounded between -1 and 1 via tanh
        for val in latent.vector:
            self.assertTrue(-1.0 <= val <= 1.0)

        # VICReg loss computation
        batch_z = [encoder.encode([i * 0.1] * 4).vector for i in range(5)]
        batch_z_prime = [encoder.encode([i * 0.1 + 0.05] * 4).vector for i in range(5)]
        loss = encoder.compute_vicreg_loss(batch_z, batch_z_prime)
        self.assertGreater(loss, 0.0)

    def test_continuous_neural_ode_rk4_and_energy_planning(self) -> None:
        model = ContinuousWorldModel(latent_dim=8, action_dim=4)
        z0 = [0.1] * 8
        u = [0.5, -0.5, 0.2, 0.0]

        # RK4 single step
        z1 = model.rk4_step(z0, u, dt=0.1)
        self.assertEqual(len(z1), 8)
        self.assertNotEqual(z0, z1)

        # Continuous energy trajectory optimization toward target state
        z_target = [0.8] * 8
        best_u, energy = model.optimize_action_energy(z0, z_target, horizon=3, steps=10)
        self.assertEqual(len(best_u), 4)
        self.assertIsInstance(energy, float)
        self.assertGreaterEqual(energy, 0.0)

    def test_symbolic_constraint_projection_enforces_safety(self) -> None:
        projector = SymbolicConstraintProjector(
            bounds_min=[-1.0, -0.5, 0.0, -2.0],
            bounds_max=[1.0, 0.5, 1.0, 2.0],
        )

        # Unsafe candidate action violating multiple limits
        unsafe_action = [2.5, -1.8, -0.5, 0.5]
        res = projector.project_onto_safe_manifold(unsafe_action)

        self.assertTrue(res.projected)
        self.assertGreater(res.barrier_violation, 0.0)
        # Clamped exactly to safe manifold boundaries
        self.assertEqual(res.safe_action[0], 1.0)
        self.assertEqual(res.safe_action[1], -0.5)
        self.assertEqual(res.safe_action[2], 0.0)
        self.assertEqual(res.safe_action[3], 0.5)

        # Safe candidate remains completely unchanged
        safe_action = [0.2, 0.1, 0.5, 1.0]
        res_safe = projector.project_onto_safe_manifold(safe_action)
        self.assertFalse(res_safe.projected)
        self.assertEqual(res_safe.safe_action, safe_action)

    def test_owm_fast_weights_mathematical_zero_forgetting(self) -> None:
        plasticity = DualWeightPlasticityEngine(in_dim=8, out_dim=8, lr_fast=0.2)
        z_old = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]

        # Train on z_old by registering it in the null-space projector
        plasticity.update_null_space_projector(z_old)

        # New observation in identical old subspace direction
        dw_norm = plasticity.update_fast_weights(
            z_t=z_old,
            surprise_gradient=[0.5] * 8,
        )

        # Mathematical guarantee: update along existing subspace is 0 (Zero Catastrophic Forgetting)
        self.assertAlmostEqual(dw_norm, 0.0, places=5)

        # New orthogonal observation acquires plastic weight modification
        z_new = [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        dw_new = plasticity.update_fast_weights(
            z_t=z_new,
            surprise_gradient=[0.3] * 8,
        )
        self.assertGreater(dw_new, 0.0)

        # Sleep-wake consolidation
        plasticity.sleep_wake_consolidation()
        for row in plasticity.w_fast:
            for val in row:
                self.assertEqual(val, 0.0)

    def test_end_to_end_substrate_cycle(self) -> None:
        raw_stream = [0.2, 0.4, 0.8, -0.1, 0.5]
        goal = [0.5] * 8

        result = self.substrate.process_cycle(raw_stream, goal)

        self.assertEqual(len(result.latent_state), 8)
        self.assertEqual(len(result.unconstrained_action), 4)
        self.assertEqual(len(result.safe_action), 4)
        self.assertEqual(len(result.predicted_next_latent), 8)
        self.assertGreaterEqual(result.surprise_metric, 0.0)

    def test_plasticity_checkpoint_persistence_and_zero_forgetting(self) -> None:
        plasticity = DualWeightPlasticityEngine(in_dim=8, out_dim=8, lr_fast=0.25)
        z_seen = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        plasticity.update_null_space_projector(z_seen)

        # Apply plastic fast-weight update on an orthogonal feature
        z_novel = [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        plasticity.update_fast_weights(z_novel, [0.4] * 8)

        # Forward output before saving
        eval_probe = [0.5, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        y_before = plasticity.compute_forward(eval_probe)

        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt_path = Path(tmpdir) / "plasticity_ckpt.json"
            plasticity.save_checkpoint(ckpt_path)
            self.assertTrue(ckpt_path.exists())

            # Load into fresh engine
            restored = DualWeightPlasticityEngine(in_dim=8, out_dim=8, lr_fast=0.25)
            restored.load_checkpoint(ckpt_path)

            # Assert identical forward output
            y_after = restored.compute_forward(eval_probe)
            for v1, v2 in zip(y_before, y_after, strict=True):
                self.assertAlmostEqual(v1, v2, places=6)

            # Assert mathematical zero-forgetting invariant is preserved across reload
            dw_norm_seen = restored.update_fast_weights(z_seen, [0.8] * 8)
            self.assertAlmostEqual(dw_norm_seen, 0.0, places=5)

    def test_substrate_checkpoint_roundtrip(self) -> None:
        raw_stream = [0.1, 0.2, 0.3, 0.4]
        goal = [0.6] * 8
        self.substrate.process_cycle(raw_stream, goal)

        with tempfile.TemporaryDirectory() as tmpdir:
            ckpt_path = Path(tmpdir) / "substrate_state.json"
            self.substrate.save_checkpoint(ckpt_path)
            self.assertTrue(ckpt_path.is_file())

            fresh_sub = CognitiveSubstrate(input_dim=16, latent_dim=8, action_dim=4)
            fresh_sub.load_checkpoint(ckpt_path)

            self.assertEqual(len(fresh_sub.plasticity.historical_keys), len(self.substrate.plasticity.historical_keys))

            # Non-existent checkpoint raises FileNotFoundError
            with self.assertRaises(FileNotFoundError):
                fresh_sub.load_checkpoint(Path(tmpdir) / "does_not_exist.json")

    def test_global_singleton_constructs(self) -> None:
        self.assertIsInstance(cognitive_substrate, CognitiveSubstrate)


if __name__ == "__main__":
    unittest.main()
