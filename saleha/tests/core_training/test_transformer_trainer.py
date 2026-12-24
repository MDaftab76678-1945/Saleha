"""Tests for the PyTorch transformer trainer (CPU, tiny models)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

import pytest

pytest.importorskip("torch")

import torch  # noqa: E402

from saleha.core.training.transformer_arch import build_model  # noqa: E402
from saleha.core.training.transformer_spec import TransformerArchConfig  # noqa: E402
from saleha.core.training.transformer_trainer import (  # noqa: E402
    TrainConfig,
    TransformerTrainer,
    load_training_state,
    save_training_state,
    train_transformer,
)


def _tiny(**overrides: Any) -> TransformerArchConfig:
    base: Dict[str, Any] = {
        "vocab_size": 32,
        "d_model": 16,
        "n_layers": 1,
        "n_heads": 4,
        "n_kv_heads": 2,
        "ffn_dim": 32,
        "max_seq_len": 16,
        "dropout": 0.0,
    }
    base.update(overrides)
    return TransformerArchConfig(**base)


def _tokens(length: int = 64) -> List[int]:
    return [((i * 7 + 3) % 11) for i in range(length)]


def _model(config: TransformerArchConfig, seed: int = 0) -> Any:
    torch.manual_seed(seed)
    return build_model(config)


def test_train_config_validation() -> None:
    with pytest.raises(ValueError, match="steps"):
        TrainConfig(steps=0)
    with pytest.raises(ValueError, match="batch_size"):
        TrainConfig(batch_size=0)
    with pytest.raises(ValueError, match="seq_len"):
        TrainConfig(seq_len=1)
    with pytest.raises(ValueError, match="lr"):
        TrainConfig(lr=0.0)
    with pytest.raises(ValueError, match="weight_decay"):
        TrainConfig(weight_decay=-0.1)
    with pytest.raises(ValueError, match="grad_clip"):
        TrainConfig(grad_clip=-1.0)
    with pytest.raises(ValueError, match="warmup_steps"):
        TrainConfig(steps=2, warmup_steps=3)
    with pytest.raises(ValueError, match="min_lr_ratio"):
        TrainConfig(min_lr_ratio=1.5)
    with pytest.raises(ValueError, match="grad_accum_steps"):
        TrainConfig(grad_accum_steps=0)
    with pytest.raises(ValueError, match="seed"):
        TrainConfig(seed=True)


def test_training_reduces_loss_and_accounts_tokens() -> None:
    model = _model(_tiny(d_model=32, ffn_dim=64), seed=1)
    tokens = _tokens(200)
    config = TrainConfig(
        steps=40, batch_size=4, seq_len=8, lr=3e-3, warmup_steps=4, seed=0,
    )
    result = train_transformer(model, tokens, config)
    assert result.steps == 40
    assert len(result.history) == 40
    assert result.final_loss is not None and math.isfinite(result.final_loss)
    assert result.final_loss < result.history[0]["loss"]
    assert result.tokens_seen == 40 * 4 * 8
    assert result.tokens_seen == int(sum(item["tokens"] for item in result.history))
    assert result.eval is None
    for item in result.history:
        assert math.isfinite(item["loss"])
        assert item["loss"] >= item["lm_loss"] - 1e-9


def test_evaluate_reports_perplexity_and_restores_mode() -> None:
    model = _model(_tiny(), seed=2)
    tokens = _tokens(64)
    trainer = TransformerTrainer(
        model, tokens, TrainConfig(steps=1, seq_len=4, warmup_steps=0))
    model.eval()
    metrics = trainer.evaluate(tokens)
    assert model.training is False
    assert metrics["tokens"] == 15 * 4
    assert metrics["windows"] == 15
    assert metrics["loss"] > 0 and math.isfinite(metrics["loss"])
    assert metrics["perplexity"] == pytest.approx(math.exp(metrics["loss"]))
    model.train()
    trainer.evaluate(tokens)
    assert model.training is True
    with pytest.raises(ValueError, match="requires token ids"):
        trainer.evaluate(None)
    with pytest.raises(ValueError, match="at least seq_len"):
        trainer.evaluate([1, 2, 3])
    with pytest.raises(ValueError, match="token ids must be in"):
        trainer.evaluate([99] * 10)


def test_trainer_validates_inputs() -> None:
    model = _model(_tiny())
    short_cfg = TrainConfig(steps=1, seq_len=4, warmup_steps=0)
    with pytest.raises(TypeError, match="TransformerArchitecture"):
        TransformerTrainer(object(), [1, 2, 3])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must not be empty"):
        TransformerTrainer(model, [], short_cfg)
    with pytest.raises(ValueError, match="token ids must be in"):
        TransformerTrainer(model, [0, 1, 32], short_cfg)
    with pytest.raises(ValueError, match="at least seq_len"):
        TransformerTrainer(model, [1, 2, 3], TrainConfig(
            steps=1, seq_len=8, warmup_steps=0))
    with pytest.raises(ValueError, match="exceeds model max_seq_len"):
        TransformerTrainer(model, _tokens(100), TrainConfig(
            steps=1, seq_len=20, warmup_steps=0))


def test_gradient_accumulation_and_lr_schedule() -> None:
    model = _model(_tiny(), seed=3)
    config = TrainConfig(
        steps=6, batch_size=2, seq_len=4, lr=1e-3, warmup_steps=2,
        min_lr_ratio=0.1, grad_accum_steps=3, seed=0,
    )
    trainer = TransformerTrainer(model, _tokens(), config)
    assert trainer.lr_for_step(0) == pytest.approx(0.0005)
    assert trainer.lr_for_step(1) == pytest.approx(0.001)
    assert trainer.lr_for_step(2) == pytest.approx(0.001)
    assert trainer.lr_for_step(5) == pytest.approx(0.0001)
    result = trainer.fit()
    assert result.tokens_seen == 6 * 2 * 4 * 3
    assert result.history[0]["tokens"] == 2 * 4 * 3
    assert result.history[0]["lr"] == pytest.approx(0.0005)
    assert result.history[-1]["lr"] == pytest.approx(0.0001)
    assert all(math.isfinite(item["loss"]) for item in result.history)


def test_moe_training_includes_aux_loss_and_gradients() -> None:
    config = _tiny(num_experts=3, top_k_experts=2, shared_experts=1, moe_ffn_dim=8)
    model = _model(config, seed=4)
    result = train_transformer(
        model, _tokens(), TrainConfig(steps=2, batch_size=2, seq_len=4, warmup_steps=0))
    assert all(item["aux_loss"] > 0.0 for item in result.history)
    for item in result.history:
        assert item["loss"] == pytest.approx(item["lm_loss"] + item["aux_loss"])
    missing = [
        name for name, param in model.named_parameters()
        if param.requires_grad and (param.grad is None or not torch.isfinite(param.grad).all())
    ]
    assert missing == []


def test_save_load_training_state_resumes_exactly(tmp_path: Path) -> None:
    config = _tiny()
    tokens = _tokens(80)
    train_cfg = TrainConfig(steps=4, batch_size=2, seq_len=8, warmup_steps=1, seed=5)
    trainer = TransformerTrainer(_model(config, seed=5), tokens, train_cfg)
    trainer.train_step()
    trainer.train_step()
    state_path = save_training_state(trainer, tmp_path / "state.pt")
    assert state_path.is_file()

    resumed = load_training_state(state_path, tokens)
    assert resumed.step == 2
    assert resumed.tokens_seen == trainer.tokens_seen
    assert len(resumed.history) == 2
    result_resumed = resumed.fit()

    direct = TransformerTrainer(_model(config, seed=5), tokens, train_cfg)
    result_direct = direct.fit()
    assert result_resumed.steps == result_direct.steps == 4
    for left, right in zip(result_resumed.history, result_direct.history, strict=True):
        assert left["loss"] == pytest.approx(right["loss"], abs=1e-6)
    for (name, left), (_, right) in zip(
        resumed.model.named_parameters(), direct.model.named_parameters(), strict=True
    ):
        assert torch.allclose(left, right, atol=1e-6), name


def test_fit_eval_and_periodic_checkpoint(tmp_path: Path) -> None:
    model = _model(_tiny(), seed=6)
    tokens = _tokens(64)
    eval_tokens = _tokens(48)
    trainer = TransformerTrainer(
        model, tokens,
        TrainConfig(steps=4, batch_size=2, seq_len=4, warmup_steps=0, seed=0),
        eval_token_ids=eval_tokens,
    )
    ckpt = tmp_path / "train_state.pt"
    result = trainer.fit(eval_every=2, checkpoint_path=ckpt, checkpoint_every=2)
    assert ckpt.is_file()
    assert result.eval is not None
    assert result.eval["step"] == 4.0
    assert math.isfinite(result.eval["loss"])
    assert [item["step"] for item in result.eval_history] == [2.0, 4.0]
    restored = load_training_state(ckpt, tokens)
    assert restored.step == 4
    assert len(restored.history) == 4

    trainer2 = TransformerTrainer(
        model, tokens, TrainConfig(steps=1, seq_len=4, warmup_steps=0))
    with pytest.raises(ValueError, match="checkpoint_path"):
        trainer2.fit(checkpoint_every=1)
    with pytest.raises(ValueError, match="eval_every"):
        trainer2.fit(eval_every=-1)
    with pytest.raises(ValueError, match="checkpoint_every"):
        trainer2.fit(checkpoint_every=-1)


def test_load_training_state_honest_errors(tmp_path: Path) -> None:
    tokens = _tokens()
    with pytest.raises(FileNotFoundError):
        load_training_state(tmp_path / "missing.pt", tokens)
    with pytest.raises(TypeError, match="TransformerTrainer"):
        save_training_state(object(), tmp_path / "state.pt")  # type: ignore[arg-type]

    wrong = tmp_path / "wrong.pt"
    torch.save({"format": "other"}, wrong)
    with pytest.raises(ValueError, match="not a saleha-transformer-train-state-v1"):
        load_training_state(wrong, tokens)

    valid = Trainer_fixture(tokens)
    good_path = save_training_state(valid, tmp_path / "good.pt")
    payload = torch.load(good_path, map_location="cpu", weights_only=True)
    good_cases = [
        ({**payload, "model_config": {**payload["model_config"], "mystery": 1}}, "unknown fields"),
        ({**payload, "train_config": {**payload["train_config"], "mystery": 1}}, "unknown fields"),
        ({**payload, "step": -1}, "invalid step"),
        ({**payload, "tokens_seen": -1}, "invalid tokens_seen"),
        ({**payload, "history": "nope"}, "invalid history"),
        ({**payload, "model_state": "nope"}, "no model_state"),
        ({**payload, "optimizer_state": "nope"}, "no optimizer_state"),
        ({**payload, "torch_rng_state": "bad"}, "torch_rng_state"),
        ({**payload, "batch_generator_state": "bad"}, "batch_generator_state"),
        ({k: v for k, v in payload.items() if k != "model_state"}, "no model_state"),
        ({k: v for k, v in payload.items() if k != "train_config"}, "no train_config"),
    ]
    for index, (mutated, match) in enumerate(good_cases):
        path = tmp_path / f"good_bad_{index}.pt"
        torch.save(mutated, path)
        with pytest.raises(ValueError, match=match):
            load_training_state(path, tokens)


def Trainer_fixture(tokens: List[int]) -> TransformerTrainer:
    model = _model(_tiny(), seed=7)
    return TransformerTrainer(
        model, tokens, TrainConfig(steps=1, seq_len=4, warmup_steps=0))


def test_load_training_state_rejects_shape_mismatch(tmp_path: Path) -> None:
    tokens = _tokens()
    trainer = Trainer_fixture(tokens)
    path = save_training_state(trainer, tmp_path / "state.pt")
    other_tokens = [1, 2, 3, 4, 5, 6, 7, 8]
    restored = load_training_state(path, other_tokens)
    assert restored.model.config.vocab_size == 32
    with pytest.raises(ValueError, match="token ids must be in"):
        load_training_state(path, [999] * 10)
