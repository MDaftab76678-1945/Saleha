"""AFT foundation model specification, training objective, and evidence run.

This module resolves GAP-01 of the Master Architecture Register by naming a
concrete trainable foundation model specification for the AFT layer, stating
the training objective contract enforced by the trainer, and running a
deterministic CPU-reference training/evaluation pass whose metrics are
reported verbatim.

Honesty boundary: the default configuration is the ``gqa-tiny`` preset. It is
a CPU-trainable reference scale that validates the specification, objective
and reproducible evidence pipeline; it is not a 4B production model. Larger
presets reuse the same objective contract unchanged.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Dict, List, Optional

from saleha.core.platform.atomic_io import atomic_write_json
from saleha.core.training.transformer_spec import (
    PRESETS,
    TransformerArchConfig,
    config_report,
    preset_config,
)

DEFAULT_SPEC_ID = "saleha-aft-foundation-cpu-v1"
DEFAULT_TRAIN_STEPS = 24
DEFAULT_SEQ_LEN = 16


@dataclass(frozen=True)
class TrainingObjectiveSpec:
    """Declarative training objective contract matching the trainer code."""

    objective_id: str = "aft-causal-lm-v1"
    primary_loss: str = "next-token cross-entropy over shifted labels (causal decoder)"
    auxiliary_loss: str = (
        "top-k MoE load-balancing auxiliary loss added with router_aux_loss_coef "
        "when num_experts > 1"
    )
    optimizer: str = "AdamW with decoupled weight decay"
    lr_schedule: str = (
        "linear warmup over warmup_steps then cosine decay to min_lr_ratio * lr"
    )
    gradient_clip_norm: float = 1.0
    tokenizer: str = (
        "byte-level BPE: ids 0..255 are raw bytes, numbered merges above, "
        "highest id reserved as EOS when vocab_size >= 257"
    )

    def __post_init__(self) -> None:
        for field_name in (
            "objective_id",
            "primary_loss",
            "auxiliary_loss",
            "optimizer",
            "lr_schedule",
            "tokenizer",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if self.gradient_clip_norm < 0.0:
            raise ValueError("gradient_clip_norm must be >= 0 (0 disables clipping)")

    def resolved_terms(self, architecture: TransformerArchConfig) -> List[Dict[str, Any]]:
        """Return the concrete loss terms that apply to an architecture."""
        terms: List[Dict[str, Any]] = [
            {
                "name": "lm_cross_entropy",
                "weight": 1.0,
                "applies": True,
                "source": "TransformerTrainer.train_step next-token cross entropy",
            }
        ]
        terms.append(
            {
                "name": "moe_load_balancing_aux",
                "weight": float(architecture.router_aux_loss_coef),
                "applies": architecture.is_moe,
                "source": "transformer_arch MixtureOfExperts.forward aux_loss",
            }
        )
        return terms


@dataclass(frozen=True)
class AFTFoundationSpec:
    """Concrete trainable foundation model specification for the AFT layer."""

    spec_id: str
    architecture: TransformerArchConfig
    objective: TrainingObjectiveSpec
    context_length: int
    tokenizer_vocab_size: int
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.spec_id.strip():
            raise ValueError("spec_id must be a non-empty string")
        if not isinstance(self.architecture, TransformerArchConfig):
            raise TypeError("architecture must be a TransformerArchConfig")
        if not isinstance(self.objective, TrainingObjectiveSpec):
            raise TypeError("objective must be a TrainingObjectiveSpec")
        if self.context_length != self.architecture.max_seq_len:
            raise ValueError(
                f"context_length {self.context_length} does not match architecture "
                f"max_seq_len {self.architecture.max_seq_len}"
            )
        if self.tokenizer_vocab_size != self.architecture.vocab_size:
            raise ValueError(
                f"tokenizer_vocab_size {self.tokenizer_vocab_size} does not match "
                f"architecture vocab_size {self.architecture.vocab_size}"
            )
        if self.tokenizer_vocab_size < 256:
            raise ValueError("byte-level BPE requires tokenizer_vocab_size >= 256")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "spec_id": self.spec_id,
            "architecture": config_report(self.architecture),
            "objective": asdict(self.objective),
            "resolved_objective_terms": self.objective.resolved_terms(self.architecture),
            "context_length": self.context_length,
            "tokenizer_vocab_size": self.tokenizer_vocab_size,
            "notes": self.notes,
        }


def default_aft_foundation_spec() -> AFTFoundationSpec:
    """Return the CPU-trainable reference specification for the AFT model."""
    architecture = preset_config("gqa-tiny")
    return AFTFoundationSpec(
        spec_id=DEFAULT_SPEC_ID,
        architecture=architecture,
        objective=TrainingObjectiveSpec(),
        context_length=architecture.max_seq_len,
        tokenizer_vocab_size=architecture.vocab_size,
        notes=(
            "CPU-trainable reference scale (gqa-tiny) used to validate the AFT "
            "foundation specification and objective; not the 4B production target. "
            "Larger presets keep the same objective contract."
        ),
    )


def scaled_aft_foundation_spec(
    preset_name: str,
    *,
    spec_id: Optional[str] = None,
) -> AFTFoundationSpec:
    """Build the same objective contract on a named architecture preset."""
    key = (preset_name or "").strip().lower()
    if key not in PRESETS:
        raise ValueError(
            f"unknown transformer preset '{preset_name}'; available: {', '.join(PRESETS)}"
        )
    architecture = preset_config(key)
    return AFTFoundationSpec(
        spec_id=spec_id or f"saleha-aft-foundation-{key}",
        architecture=architecture,
        objective=TrainingObjectiveSpec(),
        context_length=architecture.max_seq_len,
        tokenizer_vocab_size=architecture.vocab_size,
        notes=f"AFT foundation specification bound to the '{key}' architecture preset.",
    )


@dataclass(frozen=True)
class AFTTrainingEvidence:
    """Measured result of one deterministic CPU-reference training pass."""

    spec_id: str
    parameters: int
    tokens_total: int
    train_tokens: int
    eval_tokens: int
    steps: int
    seed: int
    batch_size: int
    seq_len: int
    learning_rate: float
    baseline_eval_loss: float
    baseline_perplexity: float
    final_eval_loss: float
    final_perplexity: float
    train_loss_start: float
    train_loss_end: float
    improved: bool
    elapsed_s: float
    corpus_sha256: str
    report_path: Optional[str] = None
    checkpoint_path: Optional[str] = None
    checkpoint_sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_reproducible_training(
    text: str,
    *,
    spec: Optional[AFTFoundationSpec] = None,
    steps: int = DEFAULT_TRAIN_STEPS,
    seed: int = 0,
    batch_size: int = 4,
    seq_len: int = DEFAULT_SEQ_LEN,
    learning_rate: float = 3e-3,
    output_dir: Optional[Path | str] = None,
) -> AFTTrainingEvidence:
    """Train the AFT reference model on ``text`` and measure eval loss.

    The split is deterministic: the last ``max(seq_len + 1, 20% of tokens)``
    tokens form the held-out evaluation slice and the prefix is training data.
    The same ``seed`` and inputs must yield the same loss numbers.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("training text must be a non-empty string")
    resolved_spec = spec or default_aft_foundation_spec()
    if not isinstance(resolved_spec, AFTFoundationSpec):
        raise TypeError("spec must be an AFTFoundationSpec")
    architecture = resolved_spec.architecture
    if seq_len < 2:
        raise ValueError("seq_len must be >= 2")
    if seq_len > architecture.max_seq_len:
        raise ValueError(
            f"seq_len {seq_len} exceeds architecture max_seq_len "
            f"{architecture.max_seq_len}"
        )

    from saleha.core.training.transformer_arch import build_model, save_checkpoint
    from saleha.core.training.transformer_tokenizer import train_bpe
    from saleha.core.training.transformer_trainer import TrainConfig, TransformerTrainer

    started = time.perf_counter()
    tokenizer = train_bpe(text, architecture.vocab_size)
    tokens = tokenizer.encode(text, add_eos=True)
    if len(tokens) < 2 * (seq_len + 1):
        raise ValueError(
            f"corpus too small: need at least {2 * (seq_len + 1)} tokens, got {len(tokens)}"
        )
    eval_len = max(seq_len + 1, int(len(tokens) * 0.2))
    train_ids = tokens[:-eval_len]
    eval_ids = tokens[-eval_len:]
    if len(train_ids) < seq_len + 1 or len(eval_ids) < seq_len + 1:
        raise ValueError(
            "corpus split left too few tokens for the configured seq_len "
            f"(train={len(train_ids)}, eval={len(eval_ids)}, need >= {seq_len + 1})"
        )

    import torch

    torch.manual_seed(seed)
    model = build_model(architecture)
    parameter_count = sum(int(p.numel()) for p in model.parameters())
    train_config = TrainConfig(
        steps=steps,
        batch_size=batch_size,
        seq_len=seq_len,
        lr=learning_rate,
        warmup_steps=min(5, steps),
        seed=seed,
    )
    trainer = TransformerTrainer(model, train_ids, train_config, eval_ids)
    baseline = trainer.evaluate()
    result = trainer.fit()
    final_eval = result.eval
    if final_eval is None:
        raise RuntimeError("training run produced no evaluation metrics")
    first_loss = result.history[0]["loss"] if result.history else float("nan")
    last_loss = result.history[-1]["loss"] if result.history else float("nan")
    elapsed = time.perf_counter() - started

    evidence = AFTTrainingEvidence(
        spec_id=resolved_spec.spec_id,
        parameters=parameter_count,
        tokens_total=len(tokens),
        train_tokens=len(train_ids),
        eval_tokens=len(eval_ids),
        steps=steps,
        seed=seed,
        batch_size=batch_size,
        seq_len=seq_len,
        learning_rate=learning_rate,
        baseline_eval_loss=float(baseline["loss"]),
        baseline_perplexity=float(baseline["perplexity"]),
        final_eval_loss=float(final_eval["loss"]),
        final_perplexity=float(final_eval["perplexity"]),
        train_loss_start=float(first_loss),
        train_loss_end=float(last_loss),
        improved=bool(float(final_eval["loss"]) < float(baseline["loss"])),
        elapsed_s=elapsed,
        corpus_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )

    if output_dir is not None:
        out = Path(output_dir)
        tokenizer.save(out / "model.tokenizer.json")
        checkpoint_path = save_checkpoint(model, out / "model.pt")
        report_path = out / "aft_foundation_evidence.json"
        evidence = replace(
            evidence,
            report_path=str(report_path),
            checkpoint_path=str(checkpoint_path),
            checkpoint_sha256=_sha256_file(checkpoint_path),
        )
        written = atomic_write_json(report_path, evidence.to_dict())
        if not written:
            raise OSError(f"could not write training evidence report: {report_path}")

    return evidence
