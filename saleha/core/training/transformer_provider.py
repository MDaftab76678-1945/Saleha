"""Model provider adapter for checkpoints trained with Saleha's transformer stack.

Reachable through the explicit model prefix ``saleha-nano``:

- ``saleha-nano:<path-to-checkpoint>`` loads that checkpoint plus the sibling
  ``<stem>.tokenizer.json`` (override with ``options["tokenizer"]`` or env
  ``SALEHA_NANO_TOKENIZER``);
- bare ``saleha-nano`` uses ``SALEHA_NANO_CHECKPOINT`` or
  ``~/.saleha/models/default.pt``.

Generation is deterministic when ``temperature <= 0`` (the default) and uses
the real KV-cached decoder from ``transformer_arch``. Missing/corrupt
checkpoints return an honest failed ProviderResponse, never a fake answer.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from saleha.core.platform.model_provider import ModelProvider, ProviderResponse
from saleha.core.platform.path_utils import get_saleha_home

LOCAL_TRANSFORMER_PREFIX = "saleha-nano"
DEFAULT_CHECKPOINT_ENV = "SALEHA_NANO_CHECKPOINT"
DEFAULT_TOKENIZER_ENV = "SALEHA_NANO_TOKENIZER"
_CACHE_LIMIT = 4
_MODEL_CACHE: Dict[Tuple[str, int, str, int], Tuple[Any, Any]] = {}


def parse_local_model_name(model: str) -> Optional[str]:
    """Return the checkpoint spec after the prefix, or None if not ours."""
    name = (model or "").strip()
    if name == LOCAL_TRANSFORMER_PREFIX:
        return ""
    prefix = f"{LOCAL_TRANSFORMER_PREFIX}:"
    if name.startswith(prefix):
        return name[len(prefix):].strip()
    return None


def default_checkpoint_path() -> Path:
    env = os.environ.get(DEFAULT_CHECKPOINT_ENV, "").strip()
    if env:
        return Path(env).expanduser()
    return get_saleha_home() / "models" / "default.pt"


def default_tokenizer_path(checkpoint: Path) -> Path:
    env = os.environ.get(DEFAULT_TOKENIZER_ENV, "").strip()
    if env:
        return Path(env).expanduser()
    if checkpoint.suffix:
        return checkpoint.with_suffix(".tokenizer.json")
    return Path(str(checkpoint) + ".tokenizer.json")


def _resolve_checkpoint(spec: str) -> Path:
    if spec:
        return Path(spec).expanduser()
    return default_checkpoint_path()


def _load_model_and_tokenizer(checkpoint: Path, tokenizer_path: Path) -> Tuple[Any, Any]:
    from saleha.core.training.transformer_arch import load_checkpoint
    from saleha.core.training.transformer_tokenizer import BPETokenizer

    if not checkpoint.is_file():
        raise FileNotFoundError(f"checkpoint not found: {checkpoint}")
    if not tokenizer_path.is_file():
        raise FileNotFoundError(f"tokenizer not found: {tokenizer_path}")
    key = (
        str(checkpoint.resolve()),
        int(checkpoint.stat().st_mtime_ns),
        str(tokenizer_path.resolve()),
        int(tokenizer_path.stat().st_mtime_ns),
    )
    cached = _MODEL_CACHE.get(key)
    if cached is not None:
        return cached
    model, config = load_checkpoint(checkpoint)
    tokenizer = BPETokenizer.load(tokenizer_path)
    if tokenizer.vocab_size != config.vocab_size:
        raise ValueError(
            f"tokenizer vocab_size {tokenizer.vocab_size} does not match "
            f"checkpoint vocab_size {config.vocab_size}"
        )
    if len(_MODEL_CACHE) >= _CACHE_LIMIT:
        _MODEL_CACHE.clear()
    _MODEL_CACHE[key] = (model, tokenizer)
    return model, tokenizer


class LocalTransformerProvider(ModelProvider):
    """In-process inference for `saleha-nano[:checkpoint]` models."""

    provider_name = "local_transformer"

    def generate(
        self,
        model: str,
        prompt: str,
        options: Optional[dict] = None,
        response_format: Optional[dict] = None,
        disable_reasoning: bool = False,
    ) -> ProviderResponse:
        del response_format, disable_reasoning
        started = time.perf_counter()
        spec = parse_local_model_name(model)
        if spec is None:
            return ProviderResponse(
                False, "",
                f"model '{model}' is not a {LOCAL_TRANSFORMER_PREFIX} model",
                response_time=time.perf_counter() - started,
                provider_name=self.provider_name,
                model_used=model,
            )
        opts: Dict[str, Any] = dict(options or {})
        try:
            import torch

            checkpoint = _resolve_checkpoint(spec)
            tokenizer_override = str(opts.get("tokenizer", "") or "").strip()
            tokenizer_path = (
                Path(tokenizer_override).expanduser()
                if tokenizer_override
                else default_tokenizer_path(checkpoint)
            )
            net, tokenizer = _load_model_and_tokenizer(checkpoint, tokenizer_path)
            if not prompt:
                raise ValueError("prompt is empty")
            prompt_ids = tokenizer.encode(prompt, add_eos=False)
            if not prompt_ids:
                raise ValueError("prompt produced no tokens")
            raw_max_new = opts.get("max_new_tokens", opts.get("num_predict", 32))
            if isinstance(raw_max_new, bool):
                raise ValueError("max_new_tokens must be an integer")
            max_new = int(raw_max_new)
            if max_new < 0:
                raise ValueError("max_new_tokens must be >= 0")
            temperature = float(opts.get("temperature", 0.0))
            top_k = int(opts.get("top_k", 0))
            top_p = float(opts.get("top_p", 0.0))
            max_len = net.config.max_seq_len
            if max_new >= max_len:
                raise ValueError(
                    f"max_new_tokens {max_new} leaves no room for the prompt "
                    f"within max_seq_len {max_len}"
                )
            if len(prompt_ids) + max_new > max_len:
                prompt_ids = prompt_ids[-(max_len - max_new):]
            if not prompt_ids:
                raise ValueError("prompt produced no usable tokens after truncation")
            generator = None
            if "seed" in opts and opts["seed"] is not None:
                generator = torch.Generator().manual_seed(int(opts["seed"]))
            input_ids = torch.tensor([prompt_ids], dtype=torch.long)
            with torch.no_grad():
                generated = net.generate(
                    input_ids,
                    max_new_tokens=max_new,
                    temperature=temperature,
                    top_k=top_k,
                    top_p=top_p,
                    generator=generator,
                )
            new_ids = [int(tok) for tok in generated[0, len(prompt_ids):].tolist()]
            if tokenizer.eos_id is not None and tokenizer.eos_id in new_ids:
                new_ids = new_ids[: new_ids.index(tokenizer.eos_id)]
            content = tokenizer.decode(new_ids)
            elapsed = time.perf_counter() - started
            return ProviderResponse(
                True,
                content,
                response_time=elapsed,
                tokens_used=len(prompt_ids) + len(new_ids),
                provider_name=self.provider_name,
                model_used=model,
            )
        except (OSError, ValueError, TypeError, RuntimeError, ImportError) as exc:
            return ProviderResponse(
                False, "",
                f"local transformer error: {exc}",
                response_time=time.perf_counter() - started,
                provider_name=self.provider_name,
                model_used=model,
            )

    def is_available(self) -> bool:
        try:
            import torch  # noqa: F401
        except ImportError:
            return False
        return default_checkpoint_path().is_file()

    def unavailable_reason(self) -> str:
        try:
            import torch  # noqa: F401
        except ImportError:
            return "PyTorch is not installed (install the training extra)"
        return (
            f"no default local transformer checkpoint at {default_checkpoint_path()}; "
            f"use model name {LOCAL_TRANSFORMER_PREFIX}:<checkpoint>"
        )
