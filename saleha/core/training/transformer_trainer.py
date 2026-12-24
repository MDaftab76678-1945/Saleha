"""CPU-friendly PyTorch training loop for Saleha transformer architectures.

Trains a ``TransformerArchitecture`` on next-token prediction with AdamW,
warmup + cosine learning-rate decay, gradient accumulation/clipping, MoE
load-balancing auxiliary loss, deterministic batch sampling, perplexity
evaluation and atomic checkpoint/resume of model + optimizer + RNG state.
"""

from __future__ import annotations

import contextlib
import math
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import torch
import torch.nn.functional as F

from saleha.core.training.transformer_arch import (
    TransformerArchitecture,
    build_model,
)
from saleha.core.training.transformer_spec import TransformerArchConfig

TRAIN_STATE_FORMAT = "saleha-transformer-train-state-v1"


@dataclass(frozen=True)
class TrainConfig:
    """Hyperparameters for one supervised next-token training run."""

    steps: int = 50
    batch_size: int = 4
    seq_len: int = 32
    lr: float = 1e-3
    weight_decay: float = 0.01
    grad_clip: float = 1.0
    warmup_steps: int = 5
    min_lr_ratio: float = 0.1
    grad_accum_steps: int = 1
    seed: int = 0
    device: str = "cpu"

    def __post_init__(self) -> None:
        if not isinstance(self.steps, int) or isinstance(self.steps, bool) or self.steps < 1:
            raise ValueError("steps must be a positive integer")
        if not isinstance(self.batch_size, int) or self.batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        if not isinstance(self.seq_len, int) or self.seq_len < 2:
            raise ValueError("seq_len must be >= 2")
        if not math.isfinite(self.lr) or self.lr <= 0.0:
            raise ValueError("lr must be positive and finite")
        if self.weight_decay < 0.0:
            raise ValueError("weight_decay must be >= 0")
        if self.grad_clip < 0.0:
            raise ValueError("grad_clip must be >= 0 (0 disables clipping)")
        if not isinstance(self.warmup_steps, int) or self.warmup_steps < 0:
            raise ValueError("warmup_steps must be >= 0")
        if not self.warmup_steps <= self.steps:
            raise ValueError("warmup_steps must not exceed steps")
        if not 0.0 <= self.min_lr_ratio <= 1.0:
            raise ValueError("min_lr_ratio must be in [0, 1]")
        if not isinstance(self.grad_accum_steps, int) or self.grad_accum_steps < 1:
            raise ValueError("grad_accum_steps must be >= 1")
        if not isinstance(self.seed, int) or isinstance(self.seed, bool):
            raise ValueError("seed must be an integer")


@dataclass
class TrainResult:
    """Summary of a training run; history holds one dict per optimizer step."""

    steps: int
    history: List[Dict[str, float]]
    final_loss: Optional[float]
    eval: Optional[Dict[str, float]]
    tokens_seen: int
    elapsed_s: float
    eval_history: List[Dict[str, float]] = field(default_factory=list)


def _as_token_tensor(token_ids: Sequence[int] | torch.Tensor, vocab_size: int) -> torch.Tensor:
    if isinstance(token_ids, torch.Tensor):
        tids = token_ids.detach().to(device="cpu", dtype=torch.long).reshape(-1)
    else:
        tids = torch.tensor([int(tok) for tok in token_ids], dtype=torch.long)
    if tids.numel() == 0:
        raise ValueError("token_ids must not be empty")
    if bool((tids < 0).any()) or bool((tids >= vocab_size).any()):
        raise ValueError(f"token ids must be in [0, {vocab_size})")
    return tids


class _NextTokenBatcher:
    """Random next-token windows sampled with a dedicated CPU generator."""

    def __init__(
        self,
        tokens: torch.Tensor,
        batch_size: int,
        seq_len: int,
        generator: torch.Generator,
    ) -> None:
        if tokens.numel() < seq_len + 1:
            raise ValueError(
                f"need at least seq_len + 1 = {seq_len + 1} tokens, got {tokens.numel()}"
            )
        self.tokens = tokens
        self.batch_size = batch_size
        self.seq_len = seq_len
        self.generator = generator
        self.high = tokens.numel() - seq_len

    def next_batch(self) -> tuple[torch.Tensor, torch.Tensor]:
        starts = torch.randint(0, self.high, (self.batch_size,), generator=self.generator)
        offsets = starts.unsqueeze(1) + torch.arange(self.seq_len + 1).unsqueeze(0)
        windows = self.tokens[offsets]
        return windows[:, :-1], windows[:, 1:]


class TransformerTrainer:
    """Stateful trainer with deterministic sampling and resumable state."""

    def __init__(
        self,
        model: TransformerArchitecture,
        token_ids: Sequence[int] | torch.Tensor,
        config: Optional[TrainConfig] = None,
        eval_token_ids: Optional[Sequence[int] | torch.Tensor] = None,
    ) -> None:
        if not isinstance(model, TransformerArchitecture):
            raise TypeError("model must be a TransformerArchitecture")
        self.config = config or TrainConfig()
        if self.config.seq_len > model.config.max_seq_len:
            raise ValueError(
                f"seq_len {self.config.seq_len} exceeds model max_seq_len "
                f"{model.config.max_seq_len}"
            )
        self.device = torch.device(self.config.device)
        self.model = model.to(self.device)
        self.tokens = _as_token_tensor(token_ids, model.config.vocab_size).to(self.device)
        self.eval_tokens: Optional[torch.Tensor] = (
            _as_token_tensor(eval_token_ids, model.config.vocab_size).to(self.device)
            if eval_token_ids is not None
            else None
        )
        self.optimizer = torch.optim.AdamW(
            self.model.parameters(),
            lr=self.config.lr,
            weight_decay=self.config.weight_decay,
        )
        self.batch_generator = torch.Generator(device="cpu").manual_seed(self.config.seed)
        self.batcher = _NextTokenBatcher(
            self.tokens.cpu(), self.config.batch_size, self.config.seq_len,
            self.batch_generator,
        )
        self.step = 0
        self.tokens_seen = 0
        self.history: List[Dict[str, float]] = []
        self.eval_history: List[Dict[str, float]] = []

    def lr_for_step(self, step_index: int) -> float:
        cfg = self.config
        if cfg.warmup_steps > 0 and step_index < cfg.warmup_steps:
            return cfg.lr * float(step_index + 1) / float(cfg.warmup_steps)
        decay_steps = max(1, cfg.steps - cfg.warmup_steps - 1)
        progress = min(1.0, max(0.0, float(step_index - cfg.warmup_steps) / decay_steps))
        cosine = 0.5 * (1.0 + math.cos(math.pi * progress))
        ratio = cfg.min_lr_ratio + (1.0 - cfg.min_lr_ratio) * cosine
        return cfg.lr * ratio

    def train_step(self) -> Dict[str, float]:
        self.model.train()
        self.optimizer.zero_grad(set_to_none=True)
        lr = self.lr_for_step(self.step)
        for group in self.optimizer.param_groups:
            group["lr"] = lr
        accum = self.config.grad_accum_steps
        lm_total = 0.0
        aux_total = 0.0
        aux_steps = 0
        for _ in range(accum):
            inputs, targets = self.batcher.next_batch()
            if self.device.type != "cpu":
                inputs = inputs.to(self.device)
                targets = targets.to(self.device)
            out = self.model(inputs)
            lm_loss = F.cross_entropy(
                out.logits.reshape(-1, self.model.config.vocab_size),
                targets.reshape(-1),
            )
            loss = lm_loss
            if out.aux_loss is not None:
                loss = loss + out.aux_loss
                aux_total += float(out.aux_loss.detach().item()) / accum
                aux_steps += 1
            (loss / accum).backward()
            lm_total += float(lm_loss.detach().item()) / accum
        if self.config.grad_clip > 0.0:
            torch.nn.utils.clip_grad_norm_(self.model.parameters(), self.config.grad_clip)
        self.optimizer.step()
        self.step += 1
        step_tokens = self.config.batch_size * self.config.seq_len * accum
        self.tokens_seen += step_tokens
        metrics: Dict[str, float] = {
            "step": float(self.step),
            "loss": lm_total + aux_total,
            "lm_loss": lm_total,
            "aux_loss": aux_total / aux_steps if aux_steps else 0.0,
            "lr": lr,
            "tokens": float(step_tokens),
        }
        self.history.append(metrics)
        return metrics

    @torch.no_grad()
    def evaluate(self, token_ids: Optional[Sequence[int] | torch.Tensor] = None) -> Dict[str, float]:
        source = token_ids if token_ids is not None else self.eval_tokens
        if source is None:
            raise ValueError("evaluate requires token ids")
        tokens = _as_token_tensor(source, self.model.config.vocab_size).to(self.device)
        seq_len = self.config.seq_len
        if tokens.numel() < seq_len + 1:
            raise ValueError(
                f"evaluation needs at least seq_len + 1 = {seq_len + 1} tokens"
            )
        windows = tokens.cpu().unfold(0, seq_len + 1, seq_len)
        was_training = self.model.training
        self.model.eval()
        total_loss = 0.0
        total_tokens = 0
        try:
            for window in windows:
                batch = window.to(self.device)
                inputs = batch[:-1].unsqueeze(0)
                targets = batch[1:].unsqueeze(0)
                out = self.model(inputs)
                loss_sum = F.cross_entropy(
                    out.logits.reshape(-1, self.model.config.vocab_size),
                    targets.reshape(-1),
                    reduction="sum",
                )
                total_loss += float(loss_sum.item())
                total_tokens += int(targets.numel())
        finally:
            self.model.train(was_training)
        if total_tokens == 0:
            raise ValueError("no evaluation tokens")
        avg_loss = total_loss / float(total_tokens)
        perplexity = math.exp(avg_loss) if avg_loss < 50.0 else float("inf")
        return {
            "loss": avg_loss,
            "perplexity": perplexity,
            "tokens": float(total_tokens),
            "windows": float(windows.shape[0]),
        }

    def fit(
        self,
        *,
        eval_every: int = 0,
        checkpoint_path: Optional[str | Path] = None,
        checkpoint_every: int = 0,
    ) -> TrainResult:
        if eval_every < 0:
            raise ValueError("eval_every must be >= 0")
        if checkpoint_every < 0:
            raise ValueError("checkpoint_every must be >= 0")
        if checkpoint_every > 0 and checkpoint_path is None:
            raise ValueError("checkpoint_every requires checkpoint_path")
        started = time.perf_counter()
        while self.step < self.config.steps:
            self.train_step()
            if eval_every > 0 and self.eval_tokens is not None and self.step % eval_every == 0:
                metrics = self.evaluate()
                metrics["step"] = float(self.step)
                self.eval_history.append(metrics)
            if (
                checkpoint_path is not None
                and checkpoint_every > 0
                and self.step % checkpoint_every == 0
            ):
                save_training_state(self, checkpoint_path)
        elapsed = time.perf_counter() - started
        final_eval = self.evaluate() if self.eval_tokens is not None else None
        if final_eval is not None:
            final_eval["step"] = float(self.step)
        return TrainResult(
            steps=self.step,
            history=list(self.history),
            final_loss=self.history[-1]["loss"] if self.history else None,
            eval=final_eval,
            tokens_seen=self.tokens_seen,
            elapsed_s=elapsed,
            eval_history=list(self.eval_history),
        )


def train_transformer(
    model: TransformerArchitecture,
    token_ids: Sequence[int] | torch.Tensor,
    config: Optional[TrainConfig] = None,
    eval_token_ids: Optional[Sequence[int] | torch.Tensor] = None,
) -> TrainResult:
    """Train ``model`` in place on next-token prediction and return metrics."""
    trainer = TransformerTrainer(model, token_ids, config, eval_token_ids)
    return trainer.fit()


def save_training_state(
    trainer: TransformerTrainer,
    path: str | Path,
) -> Path:
    """Atomically save model weights, optimizer, step counter and RNG states."""
    if not isinstance(trainer, TransformerTrainer):
        raise TypeError("trainer must be a TransformerTrainer")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": TRAIN_STATE_FORMAT,
        "step": trainer.step,
        "tokens_seen": trainer.tokens_seen,
        "history": list(trainer.history),
        "model_config": asdict(trainer.model.config),
        "train_config": asdict(trainer.config),
        "model_state": {
            key: value.detach().cpu() for key, value in trainer.model.state_dict().items()
        },
        "optimizer_state": trainer.optimizer.state_dict(),
        "torch_rng_state": torch.get_rng_state(),
        "batch_generator_state": trainer.batch_generator.get_state(),
    }
    tmp = target.with_name(f".{target.name}.tmp")
    try:
        torch.save(payload, tmp)
        os.replace(tmp, target)
    except OSError:
        with contextlib.suppress(OSError):
            if tmp.exists():
                tmp.unlink()
        raise
    return target


def load_training_state(
    path: str | Path,
    token_ids: Sequence[int] | torch.Tensor,
    config: Optional[TrainConfig] = None,
    eval_token_ids: Optional[Sequence[int] | torch.Tensor] = None,
    device: str = "cpu",
) -> TransformerTrainer:
    """Restore a trainer saved by ``save_training_state``.

    ``config`` may override the saved schedule (for example to extend
    ``steps``); when omitted the saved TrainConfig is reused.
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"training state not found: {source}")
    payload = torch.load(source, map_location="cpu", weights_only=True)
    if not isinstance(payload, dict) or payload.get("format") != TRAIN_STATE_FORMAT:
        raise ValueError(f"not a {TRAIN_STATE_FORMAT} checkpoint: {source}")
    model_cfg_data = payload.get("model_config")
    if not isinstance(model_cfg_data, dict):
        raise ValueError("training state has no model_config mapping")
    unknown_model = sorted(set(model_cfg_data) - set(TransformerArchConfig.__dataclass_fields__))
    if unknown_model:
        raise ValueError(
            f"training state model_config has unknown fields: {', '.join(unknown_model)}"
        )
    model_config = TransformerArchConfig(**model_cfg_data)
    model = build_model(model_config)

    train_cfg_data = payload.get("train_config")
    if config is None:
        if not isinstance(train_cfg_data, dict):
            raise ValueError("training state has no train_config mapping")
        unknown_train = sorted(set(train_cfg_data) - set(TrainConfig.__dataclass_fields__))
        if unknown_train:
            raise ValueError(
                f"training state train_config has unknown fields: {', '.join(unknown_train)}"
            )
        resolved_config = dict(train_cfg_data)
        resolved_config["device"] = device
        config = TrainConfig(**resolved_config)
    trainer = TransformerTrainer(model, token_ids, config, eval_token_ids)
    state = payload.get("model_state")
    if not isinstance(state, dict):
        raise ValueError("training state has no model_state mapping")
    trainer.model.load_state_dict(state, strict=True)
    optimizer_state = payload.get("optimizer_state")
    if not isinstance(optimizer_state, dict):
        raise ValueError("training state has no optimizer_state mapping")
    trainer.optimizer.load_state_dict(optimizer_state)
    step = payload.get("step")
    tokens_seen = payload.get("tokens_seen")
    history = payload.get("history")
    if not isinstance(step, int) or step < 0:
        raise ValueError("training state has invalid step")
    if not isinstance(tokens_seen, int) or tokens_seen < 0:
        raise ValueError("training state has invalid tokens_seen")
    if not isinstance(history, list):
        raise ValueError("training state has invalid history")
    trainer.step = step
    trainer.tokens_seen = tokens_seen
    trainer.history = list(history)
    torch_rng = payload.get("torch_rng_state")
    if torch_rng is not None:
        if not isinstance(torch_rng, torch.Tensor):
            raise ValueError("training state has invalid torch_rng_state")
        torch.set_rng_state(torch_rng)
    batch_state = payload.get("batch_generator_state")
    if batch_state is not None:
        if not isinstance(batch_state, torch.Tensor):
            raise ValueError("training state has invalid batch_generator_state")
        trainer.batch_generator.set_state(batch_state)
    return trainer
