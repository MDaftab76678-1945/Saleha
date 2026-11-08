"""
Unit tests for Saleha Live In-Memory Micro-LoRA Surgery Engine.

Verifies:
1. Exact closed-form rank-r patch synthesis on failing target input.
2. Invariant 1: Target correction residual < 1e-5.
3. Invariant 2: Subspace orthogonality and non-target capability preservation.
4. Hot in-memory patch stack: apply, forward patching, and O(1) rollback.
5. Integration with LoopedTransformerEngine.
"""

from __future__ import annotations

import pytest

from saleha.core.cognitive.recurrent_depth_engine import (
    LoopedTransformerEngine,
    RecurrentDepthConfig,
)
from saleha.core.training.live_micro_lora import (
    LiveMicroLoRAEngine,
    MicroLoRAPatch,
    _dot_product,
    _mat_vec_mul,
    _vec_norm,
)


class TestLiveMicroLoRAEngine:
    """Verifies closed-form in-memory weight surgery."""

    def test_exact_closed_form_target_correction(self) -> None:
        engine = LiveMicroLoRAEngine(default_alpha=1.0)
        x_fail = [1.0, 2.0, 0.0]
        y_current = [0.0, 0.0]
        y_target = [3.0, 6.0]

        patch = engine.synthesize_closed_form_patch(
            target_layer="layer_0",
            x_fail=x_fail,
            y_target=y_target,
            y_current=y_current,
            rank_r=1,
        )
        assert patch.rank_r == 1
        assert patch.residual_error < 1e-6

        engine.apply_patch(patch)
        patched_y = engine.compute_patched_forward("layer_0", x_fail, y_current)

        assert pytest.approx(patched_y[0], rel=1e-5) == y_target[0]
        assert pytest.approx(patched_y[1], rel=1e-5) == y_target[1]

    def test_non_target_invariance_preservation(self) -> None:
        engine = LiveMicroLoRAEngine(default_alpha=1.0)
        x_fail = [1.0, 0.0, 0.0]
        y_current = [1.0, 1.0]
        y_target = [5.0, 5.0]

        patch = engine.synthesize_closed_form_patch(
            target_layer="layer_0",
            x_fail=x_fail,
            y_target=y_target,
            y_current=y_current,
            rank_r=1,
        )
        engine.apply_patch(patch)

        # Purely orthogonal non-target input: dot(x_fail, x_clean) == 0
        x_clean = [0.0, 3.0, 4.0]
        y_clean_base = [2.0, 2.0]

        patched_clean_y = engine.compute_patched_forward("layer_0", x_clean, y_clean_base)

        # Non-target input must be completely unaffected (zero catastrophic forgetting)
        assert patched_clean_y == y_clean_base

    def test_patch_application_verification_result(self) -> None:
        engine = LiveMicroLoRAEngine(default_alpha=1.0)
        x_fail = [2.0, 0.0]
        y_current = [0.0, 0.0]
        y_target = [4.0, 2.0]

        patch = engine.synthesize_closed_form_patch(
            target_layer="mlp",
            x_fail=x_fail,
            y_target=y_target,
            y_current=y_current,
            rank_r=1,
        )
        engine.apply_patch(patch)

        clean_inputs = [[0.0, 5.0], [0.0, -2.0]]
        res = engine.verify_patch_invariants(
            patch=patch,
            x_fail=x_fail,
            y_target=y_target,
            y_current=y_current,
            clean_inputs=clean_inputs,
        )

        assert res.success is True
        assert res.target_corrected is True
        assert res.residual_error < 1e-6
        assert res.non_target_invariance == 1.0

    def test_rollback_patch(self) -> None:
        engine = LiveMicroLoRAEngine()
        x_fail = [1.0, 1.0]
        y_current = [0.0, 0.0]
        y_target = [2.0, 2.0]

        patch = engine.synthesize_closed_form_patch("layer_0", x_fail, y_target, y_current)
        engine.apply_patch(patch)
        assert len(engine.list_active_patches()) == 1

        # Patched forward changes output
        patched_y = engine.compute_patched_forward("layer_0", x_fail, y_current)
        assert patched_y != y_current

        # Rollback removes patch and restores baseline
        reverted = engine.rollback_patch(patch.patch_id)
        assert reverted is True
        assert len(engine.list_active_patches()) == 0

        restored_y = engine.compute_patched_forward("layer_0", x_fail, y_current)
        assert restored_y == y_current

    def test_integration_with_looped_transformer(self) -> None:
        cfg = RecurrentDepthConfig(d_model=8, core_layers=2, max_recurrent_loops=3)
        lora_engine = LiveMicroLoRAEngine()

        # Target patch on recurrent core
        x_latent = [1.0] * 8
        y_cur = [0.0] * 8
        y_tar = [0.5] * 8
        patch = lora_engine.synthesize_closed_form_patch("recurrent_core", x_latent, y_tar, y_cur)
        lora_engine.apply_patch(patch)

        engine = LoopedTransformerEngine(config=cfg, seed=777, micro_lora_engine=lora_engine)
        res = engine.forward([1, 2, 3])

        assert res.actual_loops > 0
        assert len(res.probabilities) == cfg.vocab_size

