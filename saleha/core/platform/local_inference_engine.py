"""LocalInferenceEngine: thin synchronous wrapper over a local Ollama server.

This module does not implement its own inference and does not synthesize text.
Every call goes to ``/api/generate`` on the configured Ollama endpoint
(``SALEHA_OLLAMA_URL`` / ``OLLAMA_HOST``, normalised by
``saleha.core.platform.ollama_endpoint``).

If the server is unreachable, the model is not installed, or the reply is
empty, the call raises ``RuntimeError`` with the server's reason. It never
returns a canned answer or an invented latency/tokens-per-second figure.
Token counts and throughput come from Ollama's own ``eval_count`` and
``eval_duration`` fields; when those are absent the fields stay zero and
``tokens_estimated`` is True.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Generator, List

import requests

from saleha.core.platform.ollama_endpoint import loopback_proxies, ollama_base_url


@dataclass
class LocalInferenceResult:
    """Output from one real local inference call."""

    text: str
    model_name: str
    tokens_generated: int
    duration_ms: float
    tokens_per_sec: float
    is_streaming: bool = False
    is_measured: bool = True
    tokens_estimated: bool = False


class LocalInferenceEngine:
    """Synchronous client for a local Ollama runtime."""

    def __init__(self, default_model: str = "qwen2.5-coder:3b", timeout: int = 120) -> None:
        if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout < 1:
            raise ValueError("timeout must be a positive integer")
        self.active_model = default_model
        self.timeout = timeout
        self.base_url = ollama_base_url()

    @property
    def _generate_url(self) -> str:
        return f"{self.base_url}/api/generate"

    @property
    def _tags_url(self) -> str:
        return f"{self.base_url}/api/tags"

    def list_available_models(self) -> List[str]:
        """Returns the model names the local server actually reports."""
        try:
            response = requests.get(
                self._tags_url,
                timeout=3,
                proxies=loopback_proxies(self._tags_url),
            )
        except requests.RequestException:
            return []
        if response.status_code != 200:
            return []
        try:
            payload = response.json()
        except ValueError:
            return []
        models = payload.get("models", [])
        names: List[str] = []
        for entry in models:
            if isinstance(entry, dict):
                name = entry.get("name") or entry.get("model")
                if isinstance(name, str) and name:
                    names.append(name)
        return names

    def set_active_model(self, model_name: str) -> bool:
        """Sets the active model only if the local server lists it."""
        if not isinstance(model_name, str) or not model_name.strip():
            return False
        if model_name not in self.list_available_models():
            return False
        self.active_model = model_name
        return True

    def _require_model(self) -> None:
        installed = self.list_available_models()
        if not installed:
            raise RuntimeError(
                f"No Ollama models available at {self.base_url}. "
                "Start the local server and pull a model first."
            )
        if self.active_model not in installed:
            raise RuntimeError(
                f"Model '{self.active_model}' is not installed at {self.base_url}. "
                f"Available: {', '.join(installed)}"
            )

    def generate(
        self,
        prompt: str,
        max_tokens: int = 512,
        temperature: float = 0.2,
    ) -> LocalInferenceResult:
        """Executes one real local generation through Ollama."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
            raise ValueError("max_tokens must be a positive integer")
        self._require_model()

        payload = {
            "model": self.active_model,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {
                "temperature": float(temperature),
                "num_predict": max_tokens,
            },
        }
        started = time.perf_counter()
        try:
            response = requests.post(
                self._generate_url,
                json=payload,
                timeout=self.timeout,
                proxies=loopback_proxies(self._generate_url),
            )
        except requests.RequestException as exc:
            raise RuntimeError(
                f"Ollama request to {self._generate_url} failed: {type(exc).__name__}: {exc}"
            ) from exc
        duration_ms = (time.perf_counter() - started) * 1000.0

        if response.status_code != 200:
            raise RuntimeError(
                f"Ollama returned HTTP {response.status_code} for model "
                f"'{self.active_model}': {response.text[:300]}"
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError("Ollama returned a non-JSON response.") from exc

        text = data.get("response", "")
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError(
                f"Ollama returned an empty response for model '{self.active_model}'."
            )

        eval_count = data.get("eval_count")
        eval_duration_ns = data.get("eval_duration")
        if (
            isinstance(eval_count, int)
            and eval_count > 0
            and isinstance(eval_duration_ns, int)
            and eval_duration_ns > 0
        ):
            tokens = eval_count
            tokens_per_sec = eval_count / (eval_duration_ns / 1_000_000_000.0)
            estimated = False
        else:
            tokens = 0
            tokens_per_sec = 0.0
            estimated = True

        return LocalInferenceResult(
            text=text,
            model_name=self.active_model,
            tokens_generated=tokens,
            duration_ms=round(duration_ms, 2),
            tokens_per_sec=round(tokens_per_sec, 1),
            is_measured=True,
            tokens_estimated=estimated,
        )

    def stream_tokens(self, prompt: str) -> Generator[str, None, None]:
        """Streams real token chunks from Ollama's NDJSON stream."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        self._require_model()

        payload = {
            "model": self.active_model,
            "prompt": prompt,
            "stream": True,
            "think": False,
        }
        try:
            with requests.post(
                self._generate_url,
                json=payload,
                timeout=self.timeout,
                stream=True,
                proxies=loopback_proxies(self._generate_url),
            ) as response:
                if response.status_code != 200:
                    raise RuntimeError(
                        f"Ollama returned HTTP {response.status_code} for model "
                        f"'{self.active_model}': {response.text[:300]}"
                    )
                for raw_line in response.iter_lines():
                    if not raw_line:
                        continue
                    try:
                        chunk = json.loads(raw_line)
                    except ValueError:
                        continue
                    piece = chunk.get("response", "")
                    if isinstance(piece, str) and piece:
                        yield piece
                    if chunk.get("done") is True:
                        break
        except requests.RequestException as exc:
            raise RuntimeError(
                f"Ollama stream to {self._generate_url} failed: {type(exc).__name__}: {exc}"
            ) from exc


local_inference_engine = LocalInferenceEngine()
