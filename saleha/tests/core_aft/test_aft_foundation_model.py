"""Ground-truth tests for the AFT foundation model specification and evidence run."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from click.testing import CliRunner

pytest.importorskip("torch")

from saleha.cli.commands import cli  # noqa: E402
from saleha.core.aft.foundation_model import (  # noqa: E402
    DEFAULT_SPEC_ID,
    AFTFoundationSpec,
    TrainingObjectiveSpec,
    default_aft_foundation_spec,
    run_reproducible_training,
    scaled_aft_foundation_spec,
)
from saleha.core.training.transformer_arch import load_checkpoint  # noqa: E402
from saleha.core.training.transformer_tokenizer import BPETokenizer  # noqa: E402


def _corpus() -> str:
    return "".join(
        f"def task_{i}(x):\n    return (x * {i + 3} + {i % 7}) % 97\n"
        for i in range(40)
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def test_default_spec_and_objective_contract() -> None:
    spec = default_aft_foundation_spec()
    assert spec.spec_id == DEFAULT_SPEC_ID
    assert spec.context_length == spec.architecture.max_seq_len == 64
    assert spec.tokenizer_vocab_size == spec.architecture.vocab_size == 320

    terms = spec.objective.resolved_terms(spec.architecture)
    assert [t["name"] for t in terms] == ["lm_cross_entropy", "moe_load_balancing_aux"]
    assert terms[0]["weight"] == 1.0
    assert terms[1]["applies"] is False

    moe_spec = scaled_aft_foundation_spec("moe-nano")
    moe_terms = moe_spec.objective.resolved_terms(moe_spec.architecture)
    moe_aux = next(t for t in moe_terms if t["name"] == "moe_load_balancing_aux")
    assert moe_aux["applies"] is True
    assert moe_aux["weight"] == pytest.approx(moe_spec.architecture.router_aux_loss_coef)

    report = spec.to_dict()
    assert report["architecture"]["is_moe"] is False
    assert report["objective"]["objective_id"] == spec.objective.objective_id
    assert report["resolved_objective_terms"] == terms


def test_spec_and_objective_validation_rejects_bad_inputs() -> None:
    spec = default_aft_foundation_spec()
    with pytest.raises(ValueError):
        TrainingObjectiveSpec(objective_id="  ")
    with pytest.raises(ValueError):
        TrainingObjectiveSpec(primary_loss="")
    with pytest.raises(ValueError):
        TrainingObjectiveSpec(gradient_clip_norm=-0.1)
    with pytest.raises(ValueError):
        scaled_aft_foundation_spec("does-not-exist")
    with pytest.raises(ValueError):
        AFTFoundationSpec(
            "",
            spec.architecture,
            spec.objective,
            spec.context_length,
            spec.tokenizer_vocab_size,
        )
    with pytest.raises(ValueError):
        AFTFoundationSpec(
            "bad-context",
            spec.architecture,
            spec.objective,
            spec.context_length + 1,
            spec.tokenizer_vocab_size,
        )
    with pytest.raises(ValueError):
        AFTFoundationSpec(
            "bad-tokenizer",
            spec.architecture,
            spec.objective,
            spec.context_length,
            spec.tokenizer_vocab_size - 1,
        )
    with pytest.raises(TypeError):
        AFTFoundationSpec("bad-type", object(), spec.objective, 64, 320)  # type: ignore[arg-type]


def test_reproducible_training_evidence_and_artifacts(tmp_path: Path) -> None:
    corpus = _corpus()
    out_dir = tmp_path / "run1"
    first = run_reproducible_training(
        corpus,
        steps=20,
        seed=7,
        output_dir=out_dir,
    )

    assert first.improved is True
    assert first.final_eval_loss < first.baseline_eval_loss
    assert first.parameters > 0
    assert first.train_tokens + first.eval_tokens == first.tokens_total
    assert first.corpus_sha256 == hashlib.sha256(corpus.encode("utf-8")).hexdigest()
    assert first.report_path == str(out_dir / "aft_foundation_evidence.json")

    report_path = Path(first.report_path)
    checkpoint_path = Path(first.checkpoint_path)
    assert report_path.is_file()
    assert checkpoint_path.is_file()
    assert (out_dir / "model.tokenizer.json").is_file()
    assert first.checkpoint_sha256 == _sha256_file(checkpoint_path)
    assert json.loads(report_path.read_text(encoding="utf-8")) == first.to_dict()

    model, config = load_checkpoint(checkpoint_path)
    assert config == default_aft_foundation_spec().architecture
    assert sum(p.numel() for p in model.parameters()) == first.parameters
    tokenizer = BPETokenizer.load(out_dir / "model.tokenizer.json")
    assert tokenizer.vocab_size == default_aft_foundation_spec().architecture.vocab_size

    second = run_reproducible_training(corpus, steps=20, seed=7)
    assert second.baseline_eval_loss == pytest.approx(first.baseline_eval_loss, abs=1e-9)
    assert second.final_eval_loss == pytest.approx(first.final_eval_loss, abs=1e-9)
    assert second.parameters == first.parameters
    assert second.train_tokens == first.train_tokens
    assert second.eval_tokens == first.eval_tokens
    assert second.improved is True


def test_reproducible_training_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError):
        run_reproducible_training("   ")
    with pytest.raises(ValueError):
        run_reproducible_training("too short")
    with pytest.raises(ValueError):
        run_reproducible_training(_corpus(), seq_len=1)
    with pytest.raises(ValueError):
        run_reproducible_training(_corpus(), seq_len=65)
    with pytest.raises(ValueError):
        run_reproducible_training(_corpus(), steps=0)
    with pytest.raises(TypeError):
        run_reproducible_training(_corpus(), spec="not-a-spec")  # type: ignore[arg-type]


def test_cli_foundation_reports_measured_evidence(tmp_path: Path) -> None:
    out_dir = tmp_path / "cli-run"
    res = CliRunner().invoke(
        cli,
        [
            "rsi",
            "foundation",
            "--json",
            "--steps",
            "20",
            "--seed",
            "3",
            "--output-dir",
            str(out_dir),
        ],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    evidence = payload["evidence"]
    assert Path(payload["corpus"]).name == "AGENTS.md"
    assert evidence["improved"] is True
    assert evidence["steps"] == 20
    assert evidence["seed"] == 3
    assert (out_dir / "aft_foundation_evidence.json").is_file()
    assert (out_dir / "model.pt").is_file()
