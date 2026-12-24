"""Tests for the local transformer model-provider adapter and routing."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pytest

pytest.importorskip("torch")

import torch  # noqa: E402

from saleha.core.platform.model_provider import (  # noqa: E402
    FallbackChainProvider,
    ModelProvider,
    ProviderResponse,
    local_transformer_provider_for,
)
from saleha.core.training.transformer_arch import (  # noqa: E402
    build_model,
    save_checkpoint,
)
from saleha.core.training.transformer_provider import (  # noqa: E402
    LocalTransformerProvider,
    default_tokenizer_path,
    parse_local_model_name,
)
from saleha.core.training.transformer_spec import TransformerArchConfig  # noqa: E402
from saleha.core.training.transformer_tokenizer import train_bpe  # noqa: E402
from saleha.core.training.transformer_trainer import (  # noqa: E402
    TrainConfig,
    train_transformer,
)


@pytest.fixture(autouse=True)
def _clean_local_model_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SALEHA_NANO_CHECKPOINT", raising=False)
    monkeypatch.delenv("SALEHA_NANO_TOKENIZER", raising=False)


def _save_bundle(
    directory: Path,
    *,
    vocab_size: int = 300,
    max_seq_len: int = 32,
    train_steps: int = 0,
) -> tuple[Path, Path, Any, Any]:
    alphabet = "abcdefghijklmnopqrstuvwxyz ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,:;-_()\\n"
    text = "".join(alphabet[(i * 17 + 5) % len(alphabet)] for i in range(600))
    tok = train_bpe(text, vocab_size)
    config = TransformerArchConfig(
        vocab_size=vocab_size,
        d_model=16,
        n_layers=1,
        n_heads=4,
        n_kv_heads=2,
        ffn_dim=32,
        max_seq_len=max_seq_len,
        dropout=0.0,
    )
    torch.manual_seed(0)
    model = build_model(config)
    if train_steps > 0:
        train_transformer(
            model,
            tok.encode(text, add_eos=True),
            TrainConfig(steps=train_steps, batch_size=2, seq_len=4, warmup_steps=0, seed=0),
        )
    model.eval()
    checkpoint = save_checkpoint(model, directory / "model.pt")
    tokenizer_path = tok.save(directory / "model.tokenizer.json")
    return checkpoint, tokenizer_path, model, tok


def _expected_greedy(model: Any, tok: Any, prompt: str, max_new_tokens: int) -> str:
    prompt_ids = tok.encode(prompt, add_eos=False)
    input_ids = torch.tensor([prompt_ids], dtype=torch.long)
    with torch.no_grad():
        generated = model.generate(input_ids, max_new_tokens=max_new_tokens, temperature=0.0)
    new_ids: List[int] = [int(t) for t in generated[0, len(prompt_ids):].tolist()]
    if tok.eos_id is not None and tok.eos_id in new_ids:
        new_ids = new_ids[: new_ids.index(tok.eos_id)]
    return tok.decode(new_ids)


def test_local_provider_matches_direct_model_generation(tmp_path: Path) -> None:
    checkpoint, _tokenizer, model, tok = _save_bundle(tmp_path, train_steps=1)
    provider = LocalTransformerProvider()
    model_name = f"saleha-nano:{checkpoint}"
    result = provider.generate(
        model_name, "hello saleha",
        options={"max_new_tokens": 4, "temperature": 0.0},
    )
    assert result.success is True, result.error_message
    assert result.provider_name == "local_transformer"
    assert result.model_used == model_name
    assert result.content == _expected_greedy(model, tok, "hello saleha", 4)
    assert result.tokens_used >= len(tok.encode("hello saleha")) + 1
    repeat = provider.generate(
        model_name, "hello saleha",
        options={"max_new_tokens": 4, "temperature": 0.0},
    )
    assert repeat.content == result.content


def test_local_provider_sampling_seed_is_deterministic(tmp_path: Path) -> None:
    checkpoint, _tokenizer, _model, _tok = _save_bundle(tmp_path)
    provider = LocalTransformerProvider()
    model_name = f"saleha-nano:{checkpoint}"
    opts: Dict[str, Any] = {"max_new_tokens": 6, "temperature": 1.0, "top_p": 0.9, "seed": 11}
    first = provider.generate(model_name, "saleha", options=opts)
    second = provider.generate(model_name, "saleha", options=opts)
    assert first.success and second.success
    assert first.content == second.content


def test_local_provider_missing_checkpoint_is_honest(tmp_path: Path) -> None:
    provider = LocalTransformerProvider()
    missing = tmp_path / "missing.pt"
    result = provider.generate(f"saleha-nano:{missing}", "hello")
    assert result.success is False
    assert result.content == ""
    assert "checkpoint not found" in result.error_message
    assert result.model_used == f"saleha-nano:{missing}"


def test_local_provider_tokenizer_errors_and_override(tmp_path: Path) -> None:
    checkpoint, tokenizer_path, _model, _tok = _save_bundle(tmp_path)
    provider = LocalTransformerProvider()
    model_name = f"saleha-nano:{checkpoint}"

    tokenizer_path.unlink()
    missing = provider.generate(model_name, "hello", options={"max_new_tokens": 2})
    assert missing.success is False
    assert "tokenizer not found" in missing.error_message

    wrong_vocab = train_bpe("saleha " * 40, 340)
    wrong_path = wrong_vocab.save(tmp_path / "wrong.json")
    mismatch = provider.generate(
        model_name, "hello",
        options={"max_new_tokens": 2, "tokenizer": str(wrong_path)},
    )
    assert mismatch.success is False
    assert "does not match" in mismatch.error_message

    good_path = _save_bundle(tmp_path / "custom", vocab_size=300)[1]
    override = provider.generate(
        model_name, "hello",
        options={"max_new_tokens": 2, "tokenizer": str(good_path)},
    )
    assert override.success is True, override.error_message


def test_local_provider_validates_prompt_and_limits(tmp_path: Path) -> None:
    checkpoint, _tokenizer, _model, _tok = _save_bundle(tmp_path, max_seq_len=16)
    provider = LocalTransformerProvider()
    model_name = f"saleha-nano:{checkpoint}"
    empty = provider.generate(model_name, "")
    assert empty.success is False and "prompt is empty" in empty.error_message
    negative = provider.generate(model_name, "hello", options={"max_new_tokens": -1})
    assert negative.success is False and "max_new_tokens" in negative.error_message
    too_big = provider.generate(model_name, "hello", options={"max_new_tokens": 16})
    assert too_big.success is False and "max_seq_len" in too_big.error_message
    long_prompt = "saleha " * 20
    trimmed = provider.generate(
        model_name, long_prompt, options={"max_new_tokens": 3, "temperature": 0.0})
    assert trimmed.success is True, trimmed.error_message
    assert trimmed.tokens_used <= 16
    zero = provider.generate(model_name, "hello", options={"max_new_tokens": 0})
    assert zero.success is True
    assert zero.content == ""


def test_local_provider_rejects_foreign_model_name(tmp_path: Path) -> None:
    provider = LocalTransformerProvider()
    result = provider.generate("qwen3.5:4b", "hello")
    assert result.success is False
    assert "not a saleha-nano model" in result.error_message
    assert parse_local_model_name("saleha-nano") == ""
    assert parse_local_model_name("saleha-nano:C:\\models\\m.pt") == "C:\\models\\m.pt"
    assert parse_local_model_name("saleha-nanox") is None
    assert parse_local_model_name("saleha-cloud") is None
    assert parse_local_model_name("qwen") is None


def test_local_provider_default_paths_and_availability(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkpoint, tokenizer_path, _model, _tok = _save_bundle(tmp_path)
    provider = LocalTransformerProvider()
    monkeypatch.setenv("SALEHA_NANO_CHECKPOINT", str(tmp_path / "does-not-exist.pt"))
    monkeypatch.delenv("SALEHA_NANO_TOKENIZER", raising=False)
    assert provider.is_available() is False
    assert str(tmp_path / "does-not-exist.pt") in provider.unavailable_reason()

    monkeypatch.setenv("SALEHA_NANO_CHECKPOINT", str(checkpoint))
    assert provider.is_available() is True
    result = provider.generate(
        "saleha-nano", "saleha local", options={"max_new_tokens": 2, "temperature": 0.0})
    assert result.success is True, result.error_message
    assert result.model_used == "saleha-nano"
    assert default_tokenizer_path(checkpoint) == tokenizer_path


def test_fallback_chain_routes_saleha_nano_without_ollama(tmp_path: Path) -> None:
    checkpoint, _tokenizer, _model, _tok = _save_bundle(tmp_path)
    assert isinstance(local_transformer_provider_for("saleha-nano"), LocalTransformerProvider)
    assert local_transformer_provider_for("saleha-nanox") is None
    assert local_transformer_provider_for("ollama-model") is None

    class BoomProvider(ModelProvider):
        provider_name = "boom"

        def __init__(self) -> None:
            self.called = False

        def generate(self, model: str, prompt: str, options: Any = None,
                     response_format: Any = None, disable_reasoning: bool = False) -> ProviderResponse:
            self.called = True
            return ProviderResponse(True, "ollama should not run", provider_name="boom")

        def is_available(self) -> bool:
            return True

    boom = BoomProvider()
    chain = FallbackChainProvider(providers=[boom])
    model_name = f"saleha-nano:{checkpoint}"
    result = chain.generate(
        model=model_name, prompt="hello saleha",
        options={"max_new_tokens": 3, "temperature": 0.0},
    )
    assert result.success is True, result.error_message
    assert result.provider_name == "local_transformer"
    assert boom.called is False

    chunks: List[str] = []
    streamed = chain.stream_generate(
        model=model_name, prompt="hello saleha", callback=chunks.append,
        options={"max_new_tokens": 3, "temperature": 0.0},
    )
    assert streamed.success is True, streamed.error_message
    assert "".join(chunks) == streamed.content
    assert boom.called is False
