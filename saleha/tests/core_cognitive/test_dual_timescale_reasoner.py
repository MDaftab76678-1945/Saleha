"""
Unit tests for DualTimescaleReasoningCore (HRM & TRM).
"""

from __future__ import annotations

import unittest

from saleha.core.cognitive.dual_timescale_reasoner import (
    DualTimescaleConfig,
    DualTimescaleOutput,
    PurePythonDualTimescaleSimulator,
    build_pytorch_dual_timescale_core,
    is_torch_available,
)


class TestDualTimescaleReasoner(unittest.TestCase):
    def test_pure_python_simulation(self) -> None:
        config = DualTimescaleConfig(d_model=8, l_steps_per_h=3, max_h_segments=4)
        sim = PurePythonDualTimescaleSimulator(config)
        anchor = [0.1, -0.2, 0.5, 0.0, -0.9, 0.4, 0.2, -0.1]
        
        out = sim.simulate(anchor)
        self.assertIsInstance(out, DualTimescaleOutput)
        self.assertEqual(len(out.final_state), 8)
        self.assertEqual(out.segments_executed, len(out.intermediate_states))
        self.assertEqual(len(out.halt_probabilities), out.segments_executed)
        for p in out.halt_probabilities:
            self.assertGreaterEqual(p, 0.0)
            self.assertLessEqual(p, 1.0)

    def test_adaptive_halting_threshold(self) -> None:
        config = DualTimescaleConfig(d_model=4, max_h_segments=5, halt_threshold=0.0)
        sim = PurePythonDualTimescaleSimulator(config)
        anchor = [1.0, 2.0, 3.0, 4.0]
        out = sim.simulate(anchor, halt_override=0.0)
        self.assertEqual(out.segments_executed, 1)
        self.assertTrue(out.converged)

    def test_pytorch_module_guard(self) -> None:
        if not is_torch_available():
            with self.assertRaises(RuntimeError):
                build_pytorch_dual_timescale_core()
        else:
            import importlib
            torch = importlib.import_module("torch")
            cls = build_pytorch_dual_timescale_core()
            core = cls(DualTimescaleConfig(d_model=16, l_steps_per_h=2, max_h_segments=2))
            x = torch.randn(2, 4, 16)
            out = core(x)
            self.assertEqual(out.final_state.shape, (2, 4, 16))
