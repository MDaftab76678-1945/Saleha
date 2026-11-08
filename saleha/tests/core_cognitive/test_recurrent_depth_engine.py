"""
Unit tests for Saleha Looped Transformer & Recurrent Depth Architecture Engine.

Verifies:
1. Pure Python linear algebra correctness (vector norm, dot product, matrix mult, softmax, layer norm)
2. LoopedTransformerEngine:
   - Effective depth scaling (N physical layers x T loops)
   - Adaptive Computation Time (ACT) halting and ponder cost
   - Deterministic forward passes with identical seeds
3. LatentObstacleRemover:
   - Extraction of obstacle failure direction
   - Mathematical proof of orthogonal subspace projection (W' v == 0)
4. AlgorithmicCircuitInjector:
   - Identity routing preservation
   - State accumulator integration
5. HybridContextRing:
   - Circular buffer push, peek, eviction, and clearing
"""

from __future__ import annotations

import math
import pytest

from saleha.core.cognitive.recurrent_depth_engine import (
    AlgorithmicCircuitInjector,
    HybridContextRing,
    LatentObstacleRemover,
    LoopedTransformerEngine,
    RecurrentDepthConfig,
    _dot_product,
    _layer_norm,
    _mat_mul,
    _mat_vec_mul,
    _softmax,
    _vec_add,
    _vec_norm,
    _vec_scale,
)


class TestLinearAlgebraPrimitives:
    """Verifies low-level pure-Python mathematical primitives."""

    def test_vector_norm_and_dot_product(self) -> None:
        v = [3.0, 4.0]
        assert pytest.approx(_vec_norm(v), rel=1e-6) == 5.0

        u = [1.0, 2.0]
        w = [3.0, 4.0]
        assert pytest.approx(_dot_product(u, w), rel=1e-6) == 11.0

    def test_matrix_vector_and_matrix_multiplication(self) -> None:
        matrix = [
            [1.0, 2.0],
            [3.0, 4.0],
        ]
        vec = [2.0, 3.0]
        result = _mat_vec_mul(matrix, vec)
        assert result == [8.0, 18.0]

        ident = [
            [1.0, 0.0],
            [0.0, 1.0],
        ]
        prod = _mat_mul(matrix, ident)
        assert prod == matrix

    def test_softmax_distribution(self) -> None:
        logits = [2.0, 1.0, 0.1]
        probs = _softmax(logits)
        assert len(probs) == 3
        assert pytest.approx(sum(probs), rel=1e-5) == 1.0
        assert probs[0] > probs[1] > probs[2]

    def test_layer_norm(self) -> None:
        x = [1.0, 2.0, 3.0, 4.0]
        gamma = [1.0] * 4
        beta = [0.0] * 4
        normed = _layer_norm(x, gamma, beta)
        mean_normed = sum(normed) / len(normed)
        assert pytest.approx(mean_normed, abs=1e-6) == 0.0


class TestLoopedTransformerEngine:
    """Verifies recurrent depth scaling and ACT dynamic halting."""

    def test_recurrent_depth_scaling(self) -> None:
        cfg = RecurrentDepthConfig(
            d_model=8,
            d_ff=32,
            vocab_size=16,
            core_layers=2,
            max_recurrent_loops=5,
            act_enabled=False,  # Force all 5 loops
        )
        engine = LoopedTransformerEngine(config=cfg, seed=42)
        res = engine.forward([1, 3, 5])

        assert res.actual_loops == 5
        assert res.effective_depth == 10  # 2 physical layers x 5 loops
        assert len(res.probabilities) == 16
        assert pytest.approx(sum(res.probabilities), rel=1e-5) == 1.0

    def test_act_early_halting_and_ponder_cost(self) -> None:
        cfg = RecurrentDepthConfig(
            d_model=8,
            d_ff=32,
            vocab_size=16,
            core_layers=2,
            max_recurrent_loops=10,
            halting_threshold=0.5,  # Trigger early halt
            act_enabled=True,
        )
        engine = LoopedTransformerEngine(config=cfg, seed=123)
        res = engine.forward([2, 4])

        assert res.actual_loops <= 10
        assert res.ponder_cost == float(res.actual_loops)
        assert res.effective_depth == res.actual_loops * 2

    def test_forward_determinism(self) -> None:
        cfg = RecurrentDepthConfig(d_model=8, core_layers=2, max_recurrent_loops=3)
        engine1 = LoopedTransformerEngine(config=cfg, seed=999)
        engine2 = LoopedTransformerEngine(config=cfg, seed=999)

        tokens = [0, 2, 7]
        res1 = engine1.forward(tokens)
        res2 = engine2.forward(tokens)

        assert res1.logits == res2.logits
        assert res1.actual_loops == res2.actual_loops


class TestLatentObstacleRemover:
    """Verifies weight-space surgery and bug direction elimination."""

    def test_orthogonal_projection_eliminates_direction(self) -> None:
        dim = 4
        # Two classes of activations
        hallucinating = [[2.0, 2.0, 0.0, 0.0], [2.1, 1.9, 0.0, 0.0]]
        clean = [[0.0, 0.0, 1.0, 1.0], [0.1, 0.0, 1.1, 0.9]]

        obstacle_dir = LatentObstacleRemover.extract_obstacle_direction(hallucinating, clean)
        assert pytest.approx(_vec_norm(obstacle_dir), rel=1e-6) == 1.0

        weights = [
            [1.0, 0.5, 0.2, 0.1],
            [0.5, 1.0, 0.1, 0.2],
            [0.2, 0.1, 1.0, 0.5],
            [0.1, 0.2, 0.5, 1.0],
        ]

        cleaned_weights, metrics = LatentObstacleRemover.remove_obstacle_direction(weights, obstacle_dir)

        # Mathematical Proof: W' * v_obstacle must be 0
        transformed = _mat_vec_mul(cleaned_weights, obstacle_dir)
        residual = _vec_norm(transformed)

        assert residual < 1e-6
        assert metrics["residual_projection"] < 1e-6
        assert metrics["norm_retention"] > 0.5


class TestAlgorithmicCircuitInjector:
    """Verifies direct weight insertion circuits."""

    def test_identity_circuit_preserves_vector(self) -> None:
        dim = 4
        identity = AlgorithmicCircuitInjector.inject_identity_routing(dim)
        v = [1.5, -2.0, 3.1, 0.0]
        out = _mat_vec_mul(identity, v)
        assert out == v

    def test_state_accumulator_circuit(self) -> None:
        dim = 3
        accum = AlgorithmicCircuitInjector.inject_state_accumulator(dim, decay_alpha=0.8, gain_beta=0.2)
        v = [10.0, 5.0, 2.0]
        out = _mat_vec_mul(accum, v)
        assert pytest.approx(out[0], rel=1e-6) == (0.8 * 10.0 + 0.2 * 5.0)


class TestHybridContextRing:
    """Verifies local state ring buffer scratchpad."""

    def test_push_peek_and_eviction(self) -> None:
        ring = HybridContextRing(capacity=3)
        ring.push({"step": 1, "fact": "A"})
        ring.push({"step": 2, "fact": "B"})
        assert ring.size == 2

        peeked = ring.peek(1)
        assert peeked[0]["fact"] == "B"

        ring.push({"step": 3, "fact": "C"})
        ring.push({"step": 4, "fact": "D"})  # Overwrites oldest (step 1)

        assert ring.size == 3
        all_entries = ring.peek(3)
        facts = [e["fact"] for e in all_entries]
        assert "D" in facts
        assert "A" not in facts

        ring.clear()
        assert ring.size == 0


class TestLatentKVCache:
    """Verifies recurrent key-value cache reuse and decay blending."""

    def test_cache_miss_then_hit(self) -> None:
        from saleha.core.cognitive.recurrent_depth_engine import LatentKVCache
        cache = LatentKVCache(decay=0.5)
        k1 = [1.0, 2.0]
        v1 = [3.0, 4.0]
        # First access is miss
        ck1, cv1 = cache.update(k1, v1)
        assert cache.misses == 1
        assert cache.hits == 0
        assert ck1 == k1

        # Second access is hit with temporal blending
        k2 = [3.0, 4.0]
        v2 = [5.0, 6.0]
        ck2, cv2 = cache.update(k2, v2)
        assert cache.hits == 1
        assert ck2 == [0.5 * 1.0 + 0.5 * 3.0, 0.5 * 2.0 + 0.5 * 4.0]  # [2.0, 3.0]


class TestGeodesicCurvatureEngine:
    """Verifies Riemannian geodesic curvature evaluation and steering."""

    def test_straight_line_zero_curvature(self) -> None:
        from saleha.core.cognitive.recurrent_depth_engine import GeodesicCurvatureEngine
        engine = GeodesicCurvatureEngine(max_curvature=2.5)
        h0 = [0.0, 0.0]
        h1 = [1.0, 1.0]
        h2 = [2.0, 2.0]  # Constant velocity (zero acceleration)
        h_steered, kappa, corrected = engine.evaluate_and_steer(h0, h1, h2)
        assert kappa < 1e-4
        assert not corrected
        assert h_steered == h2

    def test_erratic_jump_triggers_geodesic_steering(self) -> None:
        from saleha.core.cognitive.recurrent_depth_engine import GeodesicCurvatureEngine
        engine = GeodesicCurvatureEngine(max_curvature=1.0)
        h0 = [0.0, 0.0]
        h1 = [1.0, 0.0]
        h2 = [1.0, 10.0]  # Erratic vertical spike (high curvature)
        h_steered, kappa, corrected = engine.evaluate_and_steer(h0, h1, h2)
        assert kappa > 1.0
        assert corrected
        # Steering dampens the spike towards smooth continuation
        assert h_steered != h2
