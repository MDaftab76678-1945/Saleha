"""Resilient runtime bootstrap so Saleha works with or without Ollama.

Order of local/cloud backends (never fabricates availability or answers):
1. Ollama server (optionally auto-started via ``ollama serve`` if installed).
2. Any live local OpenAI-compatible server: llama.cpp (``:8080/v1``),
   vLLM (``:8000/v1``), or LM Studio (``:1234/v1``) -- probed via ``/models``.
3. ``FallbackChainProvider``'s existing ``free_router()`` fallback (e.g.
   ``GEMINI_API_KEY`` / ``GROQ_API_KEY`` / ``OPENROUTER_API_KEY``) when
   ``SALEHA_LOCAL_ONLY`` is not ``1``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from saleha.agents.base_agent import AgentResponse
from saleha.core.platform.ollama_endpoint import ollama_base_url


@dataclass(frozen=True)
class LocalOpenAIServer:
    """One physically probed local OpenAI-compatible server."""

    name: str
    base_url: str
    models: Tuple[str, ...]


from urllib.parse import urlparse

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_get_json(url: str, timeout: float = 0.5) -> Optional[Dict[str, Any]]:
    try:
        req = urllib.request.Request(url, method="GET")
        host = (urlparse(url).hostname or "").lower()
        opener = _NO_PROXY_OPENER if host in _LOOPBACK_HOSTS else None
        resp_ctx = opener.open(req, timeout=timeout) if opener else urllib.request.urlopen(req, timeout=timeout)
        with resp_ctx as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return data if isinstance(data, dict) else None
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
        return None


def is_ollama_live(base_url: Optional[str] = None, timeout: float = 1.0) -> bool:
    """True only when Ollama answers HTTP 200 on ``/api/tags``."""
    target = (base_url or ollama_base_url()).rstrip("/")
    return _http_get_json(f"{target}/api/tags", timeout=timeout) is not None


def ensure_ollama_running(
    *,
    base_url: Optional[str] = None,
    timeout_sec: float = 12.0,
    auto_start: bool = True,
) -> Tuple[bool, str]:
    """Ensure local Ollama server is reachable; optionally launch ``ollama serve``.

    Never starts a process when ``SALEHA_NO_AUTOSTART_OLLAMA=1`` or
    ``auto_start=False``. Returns an honest ``(ok, reason)`` tuple.
    """
    target = (base_url or ollama_base_url()).rstrip("/")
    if is_ollama_live(target, timeout=1.0):
        return True, "already_running"

    if not auto_start:
        return False, f"ollama not running at {target} (auto_start disabled)"
    if os.environ.get("SALEHA_NO_AUTOSTART_OLLAMA", "").strip() == "1":
        return False, f"ollama not running at {target} (SALEHA_NO_AUTOSTART_OLLAMA=1)"

    ollama_bin = shutil.which("ollama")
    if not ollama_bin:
        return False, "ollama executable not found on PATH"

    popen_kwargs: Dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
    }
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "DETACHED_PROCESS", 0
        )
        popen_kwargs["creationflags"] = flags
    else:
        popen_kwargs["start_new_session"] = True

    try:
        subprocess.Popen([ollama_bin, "serve"], **popen_kwargs)
    except OSError as exc:
        return False, f"failed to launch ollama serve: {exc}"

    deadline = time.monotonic() + max(0.5, float(timeout_sec))
    while time.monotonic() < deadline:
        if is_ollama_live(target, timeout=0.6):
            return True, "started"
        time.sleep(0.3)
    return False, f"ollama serve launched but did not respond at {target} within {timeout_sec:.1f}s"


def _candidate_local_endpoints() -> List[Tuple[str, str]]:
    return [
        ("llama_cpp", os.environ.get("SALEHA_LLAMACPP_URL", "http://127.0.0.1:8080/v1").rstrip("/")),
        ("vllm", os.environ.get("SALEHA_VLLM_URL", "http://127.0.0.1:8000/v1").rstrip("/")),
        ("lm_studio", os.environ.get("SALEHA_LMSTUDIO_URL", "http://127.0.0.1:1234/v1").rstrip("/")),
    ]


def discover_local_openai_servers(timeout: float = 0.4) -> List[LocalOpenAIServer]:
    """Return only live local OpenAI-compatible servers that report at least one model."""
    found: List[LocalOpenAIServer] = []
    for name, base_url in _candidate_local_endpoints():
        payload = _http_get_json(f"{base_url}/models", timeout=timeout)
        if not payload:
            continue
        raw_models = payload.get("data")
        models: List[str] = []
        if isinstance(raw_models, list):
            for entry in raw_models:
                if isinstance(entry, dict) and isinstance(entry.get("id"), str) and entry["id"].strip():
                    models.append(entry["id"].strip())
        if models:
            found.append(LocalOpenAIServer(name=name, base_url=base_url, models=tuple(models)))
    return found


def build_resilient_provider(*, auto_start_ollama: bool = False) -> Any:
    """Build a FallbackChainProvider that works with Ollama, llama.cpp/vLLM/LM Studio, or cloud."""
    from saleha.core.platform.model_provider import (
        FallbackChainProvider,
        OllamaProvider,
        OpenAICompatibleProvider,
    )

    if auto_start_ollama:
        ensure_ollama_running(auto_start=True)

    providers: List[Any] = []
    if is_ollama_live(timeout=0.6):
        providers.append(OllamaProvider())

    for srv in discover_local_openai_servers(timeout=0.4):
        providers.append(
            OpenAICompatibleProvider(
                base_url=srv.base_url,
                api_key="local",
                provider_name=srv.name,
                default_model=srv.models[0],
            )
        )

    if not providers:
        # Keep OllamaProvider as primary slot so FallbackChainProvider can
        # still report honest diagnostics before falling through to free_router.
        providers.append(OllamaProvider())

    return FallbackChainProvider(providers=providers)


class ProviderLoopAdapter:
    """Adapts any ModelProvider to the LoopModel protocol for MinimalCodingLoop."""

    def __init__(self, provider: Any, model: str = "qwen2.5-coder:3b") -> None:
        self.provider = provider
        self.model = model

    def think(
        self,
        prompt: str,
        previous_error_reflexion: Optional[str] = None,
        complexity_score: float = 0.0,
        disable_reasoning: bool = False,
        **kwargs: Any,
    ) -> AgentResponse:
        options: Dict[str, Any] = {}
        if "temperature" in kwargs and kwargs["temperature"] is not None:
            options["temperature"] = float(kwargs["temperature"])
        response_format = kwargs.get("response_format")
        res = self.provider.generate(
            model=self.model,
            prompt=prompt,
            options=options or None,
            response_format=response_format,
            disable_reasoning=disable_reasoning,
        )
        return AgentResponse(
            content=res.content or "",
            success=bool(res.success),
            error_message=res.error_message or "",
            tool_calls=list(getattr(res, "tool_calls", None) or []),
        )
