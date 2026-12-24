"""
Saleha Core: Model Provider Abstraction (v4.0 - Universal Multi-Provider Engine)

Provides pluggable model provider backends:
1. OllamaProvider: Localhost Ollama inference ($0 local privacy).
2. OpenAICompatibleProvider: Universal API for Groq, DeepSeek, OpenRouter, OpenAI, vLLM, LM Studio.
3. ClaudeCodeProvider: Claude through the local Claude Code CLI (`claude -p`),
   using the user's own subscription login -- no API key. Selected by model
   names starting with "claude-code" (e.g. "claude-code:sonnet").
   GeminiProvider: Google Gemini API with a GEMINI_API_KEY (free AI Studio
   key). Selected by model names starting with "gemini" (e.g. "gemini",
   "gemini:gemini-3.8-flash", "gemini-3.1-pro-preview").
   SalehaCloudProvider: Saleha's own subscription endpoint (PLAN.md P1).
   Bearer-key HTTP against SALEHA_CLOUD_URL; selected by model names
   "saleha-cloud" / "saleha-cloud:<model>". Never in the silent fallback
   list -- only an explicit model name reaches it.
4. FallbackChainProvider: Tries primary local provider, then gracefully falls back to cloud API or heuristic safe generator.
5. MockProvider: Deterministic zero-latency provider for unit and integration testing.

Cloud is never used for a run with SALEHA_LOCAL_ONLY=1: the provider refuses
and says so rather than falling back silently.
"""

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import requests

from saleha.core.platform.circuit_breaker import (
    Admission,
    CircuitBreaker,
    CircuitState,
    Health,
    classify_status,
    parse_retry_after,
    shared_breaker,
)
from saleha.core.platform.ollama_endpoint import (
    loopback_proxies as _loopback_proxies,
)
from saleha.core.platform.ollama_endpoint import ollama_base_url
from saleha.core.platform.path_utils import get_saleha_home


@dataclass
class ProviderResponse:
    success: bool
    content: str
    error_message: str = ""
    response_time: float = 0.0
    tokens_used: int = 0
    provider_name: str = "ollama"
    # The model that really answered (a fallback chain reports the cloud
    # model here instead of the local name the caller asked for).
    model_used: str = ""
    # List-price cost the backend reported for this call (0.0 when unknown or
    # free). For Claude Code on a subscription this is notional, not billed.
    cost_usd: float = 0.0
    # The HTTP status and the server's Retry-After, when the backend returned
    # one. The free-tier router needs these to know *why* a call failed: a 429
    # means "try another model", a 400 means "this request is wrong".
    status_code: Optional[int] = None
    retry_after: Optional[float] = None
    # Native function/tool calls returned by OpenAI-compatible endpoints, in
    # the normalized shape from saleha.core.loop.native_tools. Empty when
    # the provider replies with plain text.
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)


class ModelProvider(ABC):
    """Base interface for all LLM inference providers."""

    provider_name: str = "generic"

    @abstractmethod
    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        """
        `response_format` is an optional JSON schema for providers that
        support constrained decoding (Ollama's `format`). Providers without
        it may ignore the argument; callers must not assume it took effect.

        `disable_reasoning` asks a reasoning-capable provider to skip its
        chain-of-thought entirely. Providers with no such concept (or no
        way to disable it) may ignore this argument.
        """
        raise NotImplementedError

    @abstractmethod
    def is_available(self) -> bool:
        raise NotImplementedError

    def unavailable_reason(self) -> str:
        """Why is_available() said no, for the caller's error message."""
        return "not available"

    def stream_generate(self, model: str, prompt: str, callback: Callable[[str], None],
                         options: Optional[dict] = None,
                         on_thinking: Optional[Callable[[str], None]] = None) -> "ProviderResponse":
        """Streams tokens to `callback` as they arrive, returning the final response.

        Base implementation for providers without real streaming support: calls
        `generate()` once, then hands the whole result to `callback` as a single
        chunk. This is honest degraded behavior (one big "chunk" instead of many
        small ones), not a fabricated stream -- a subclass that talks to a
        streaming-capable backend should override this with a real one.
        """
        res = self.generate(model=model, prompt=prompt, options=options)
        if res.success and res.content:
            callback(res.content)
        return res


DEFAULT_GENERATE_TIMEOUT = int(os.environ.get("SALEHA_MODEL_TIMEOUT", "300"))

# Models that emit a chain of thought before their answer. Ollama bills that
# reasoning against the same `num_predict` budget as the answer and returns it
# in a separate `thinking` field, so a budget sized for a direct-answering
# model can be spent entirely on thinking, leaving `response` empty with
# done_reason='length'.
#
# Measured on this box, prompt "Reply with only the number 2." at
# num_predict=32 -- the budget `action_menu.py` uses for a single-integer
# choice:
#
#     qwen2.5-coder:3b -> done='stop',   answer='2'
#     qwen3.5:4b       -> done='length', answer='' , 107 chars of thinking
#
# The same model answers correctly at 2048 (done='stop', 1299 chars), so this
# is a budget problem, not a capability limit.
_REASONING_MODEL_MARKERS = ("qwen3", "deepseek-r1", "-r1:", "reasoning", "qwq")

# Headroom for the thinking block, applied before the caller's budget is used
# as the answer allowance.
_REASONING_THINKING_HEADROOM = 1024


def is_reasoning_model(model: str) -> bool:
    """True when `model` emits a chain of thought that consumes num_predict.

    Matches on the name because Ollama's /api/tags exposes no capability flag
    for this -- the only alternative is a probe generation per model.
    """
    name = (model or "").lower()
    return any(marker in name for marker in _REASONING_MODEL_MARKERS)


def budget_for_model(model: str, requested: int) -> int:
    """Grow a direct-answer budget so a reasoning model can still answer.

    A caller asking for 32 tokens wants a 32-token *answer*; on a reasoning
    model it must also pay for the thinking block first. Non-reasoning models
    are returned unchanged, so no existing measurement shifts.
    """
    if not is_reasoning_model(model):
        return requested
    return max(requested + _REASONING_THINKING_HEADROOM, 2048)


def _health_of(exc: Exception) -> Health:
    """What a failed Ollama call says about the server (see circuit_breaker.Health)."""
    if isinstance(exc, requests.exceptions.HTTPError):
        status = getattr(exc.response, "status_code", None)
        return classify_status(status)[0] if isinstance(status, int) else Health.UNHEALTHY
    if isinstance(exc, (ValueError, OSError)):  # a malformed body, or the transport
        return Health.UNHEALTHY
    return Health.UNKNOWN


def _safe_on_thinking(on_thinking: Optional[Callable[[str], None]], think: str) -> None:
    """Hand a thinking chunk to a display hook; a broken hook never stops generation."""
    if on_thinking is None:
        return
    with contextlib.suppress(Exception):
        on_thinking(think)


class OllamaProvider(ModelProvider):
    """
    Local Ollama server ($0 local inference).

    Calls go through the process-wide circuit breaker, keyed by base URL:
    after SALEHA_BREAKER_FAILURES consecutive failures (refused, timed out,
    5xx) the provider answers "not called" at once for
    SALEHA_BREAKER_OPEN_SECONDS, then lets one call through to test the
    server. A 4xx or an empty answer proves the server is up and does not
    count against it.
    """

    provider_name = "ollama"

    def __init__(self, base_url: Optional[str] = None,
                 timeout: int = DEFAULT_GENERATE_TIMEOUT,
                 breaker: Optional[CircuitBreaker] = None):
        # SALEHA_OLLAMA_URL / OLLAMA_HOST, normalised. The hard-coded
        # `localhost` default ignored both, and a refused connection through
        # `localhost` costs ~4 s here against ~2 s for 127.0.0.1 (both
        # addresses are tried).
        self.base_url = (base_url or ollama_base_url()).rstrip("/")
        self.generate_url = f"{self.base_url}/api/generate"
        self.tags_url = f"{self.base_url}/api/tags"
        self.timeout = timeout
        self.breaker = breaker or shared_breaker()

    def _not_called(self, admission: Admission) -> ProviderResponse:
        wait = f"; next try in {admission.retry_after:.0f}s" if admission.retry_after else ""
        return ProviderResponse(False, "", f"Ollama at {self.base_url} not called: {admission.reason}{wait}",
                                provider_name="ollama")

    def unavailable_reason(self) -> str:
        snap = self.breaker.snapshot(self.base_url)
        if snap.state is not CircuitState.CLOSED:
            return f"circuit {snap.state.value} after {snap.failures} failure(s): {snap.last_error}"
        return f"no answer from {self.tags_url}"

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        """
        `response_format` is Ollama's structured-output JSON schema. When
        given, the server constrains decoding so the reply *must* match the
        schema -- the model cannot emit malformed output at all. Used by the
        action-menu loop to force a single integer choice, which removes the
        parse-failure class of errors entirely rather than recovering from it.

        `disable_reasoning=True` sends Ollama's top-level `think: false`,
        which turns off a reasoning model's <think> block entirely rather
        than budgeting around it. Measured on this box (qwen3:8b, the same
        planted `requests` bug from pass 85-86): with reasoning left on, a
        571-char prompt took 140.4s for the correct patch; with
        `think: false`, the same prompt took 9.0s for the same correct
        patch, done_reason='stop' instead of racing a token budget. Callers
        that want a structured action (a tool_call, not an explanation)
        should pass this -- `_REASONING_THINKING_HEADROOM` below is a
        budget guess for callers that still want the reasoning; this is
        an actual measured fix for callers that do not.
        """
        # Caller options are MERGED over the defaults, never substituted for
        # them. `options or {...}` meant any caller passing a partial dict
        # silently dropped every default -- and `BaseAgent.think()` passes
        # exactly `{"temperature": t}` whenever a profile sets one, so
        # `num_predict` disappeared and Ollama's small default applied.
        # Measured: qwen3:8b then spent its whole budget inside its <think>
        # block and returned HTTP 200 with an empty body
        # (done_reason='length'), which cost three control runs to diagnose.
        # A required option must not be droppable by a caller that only meant
        # to set the temperature.
        merged_options = {
            "temperature": 0.2,
            "num_predict": 2048,
            "repeat_penalty": 1.15,
            "top_p": 0.9,
        }
        if options:
            merged_options.update(options)
        if disable_reasoning:
            # Turning thinking off outright beats budgeting around it: no
            # token competition, no risk of an empty done_reason='length'
            # reply, and the caller's own num_predict is left alone.
            payload: dict = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "think": False,
                "options": merged_options,
            }
        else:
            # A reasoning model spends this budget on its thinking block
            # before it writes any answer, so a budget sized for a direct
            # answer yields an empty response. Grown here rather than at
            # each of the ~17 call sites, which cannot know which model
            # they will be routed to.
            merged_options["num_predict"] = budget_for_model(
                model, merged_options["num_predict"])
            payload = {
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": merged_options,
            }
        if response_format:
            payload["format"] = response_format

        # Some community-published models ship a Modelfile carrying option
        # values this Ollama build rejects outright -- observed with
        # wcamaralopes/bonsai-27b, whose `repeat_last_n: -1` makes every
        # request fail with HTTP 400 ("Value must be between 0 and
        # 2147483647, but got -1") before the model ever runs. Sending a
        # valid explicit value overrides the bad default, so a model that
        # works is not written off as broken.
        opts = payload.get("options")
        if isinstance(opts, dict) and opts.get("repeat_last_n", 0) < 0:
            opts["repeat_last_n"] = 64

        admission = self.breaker.admit(self.base_url)
        if not admission.allowed:
            return self._not_called(admission)
        health, detail = Health.UNKNOWN, "call did not finish"
        start_time = time.time()
        try:
            response = requests.post(
                self.generate_url,
                json=payload,
                timeout=self.timeout,
                proxies=_loopback_proxies(self.generate_url),
            )
            response.raise_for_status()
            result = response.json()
            health, detail = Health.HEALTHY, ""
            content = result.get("response", "").strip()
            if not content:
                # HTTP 200 with an empty `response` was reported as
                # success=True with no content, so every caller treated "the
                # model said nothing" as a completed generation. Measured
                # against a real repo run: the agent loop logged three
                # `(empty reply)` turns and burned its parse-retry budget,
                # unable to tell an empty generation from a provider failure.
                # An answer that is not there is not a success.
                return ProviderResponse(
                    success=False,
                    content="",
                    error_message=(
                        f"Ollama returned HTTP 200 with an empty response "
                        f"(model={model}, prompt {len(prompt)} chars, "
                        f"done_reason={result.get('done_reason', 'unknown')!r}). "
                        f"The request succeeded but the model generated "
                        f"nothing."
                    ),
                    response_time=time.time() - start_time,
                    tokens_used=int(result.get("eval_count", 0) or 0),
                    provider_name="ollama",
                )
            return ProviderResponse(
                success=True,
                content=content,
                response_time=time.time() - start_time,
                tokens_used=int(result.get("eval_count", 0) or 0),
                provider_name="ollama",
            )
        except requests.exceptions.Timeout:
            # Distinguished from a connection failure: the server answered the
            # TCP connect and then took too long. Reporting this as "not
            # running" sent callers to restart a server that was working --
            # a 3b model generating from a long prompt simply needs longer.
            error_msg = (
                f"Ollama did not respond within {self.timeout}s "
                f"(model={model}, prompt {len(prompt)} chars). "
                f"Raise SALEHA_MODEL_TIMEOUT if the model needs longer."
            )
            health, detail = Health.UNHEALTHY, f"no answer within {self.timeout}s"
            return ProviderResponse(
                success=False,
                content="",
                error_message=error_msg,
                response_time=time.time() - start_time,
                provider_name="ollama",
            )
        except requests.exceptions.ConnectionError:
            health, detail = Health.UNHEALTHY, f"not reachable at {self.base_url}"
            return ProviderResponse(
                success=False,
                content="",
                error_message=f"Ollama server not reachable at {self.base_url}",
                response_time=time.time() - start_time,
                provider_name="ollama",
            )
        except Exception as e:
            health, detail = _health_of(e), str(e)[:200]
            return ProviderResponse(
                success=False,
                content="",
                error_message=str(e),
                response_time=time.time() - start_time,
                provider_name="ollama",
            )
        finally:
            self.breaker.record(self.base_url, admission, health, detail)

    def is_available(self) -> bool:
        """
        A real GET /api/tags, skipped while the circuit is open. A reachable
        server says nothing about whether generation works (tags answer
        while a generation hangs), so a success only hands back a probe
        slot for generate() to use; a failure counts against the server.
        """
        admission = self.breaker.admit(self.base_url)
        if not admission.allowed:
            return False
        health, detail = Health.UNKNOWN, ""
        try:
            resp = requests.get(
                self.tags_url,
                timeout=1.5,
                proxies=_loopback_proxies(self.tags_url),
            )
            if resp.status_code != 200:
                health, detail = Health.UNHEALTHY, f"GET /api/tags returned HTTP {resp.status_code}"
            return resp.status_code == 200
        except Exception as exc:
            health, detail = Health.UNHEALTHY, f"GET /api/tags failed: {type(exc).__name__}"
            return False
        finally:
            self.breaker.record(self.base_url, admission, health, detail)

    def stream_generate(self, model: str, prompt: str, callback: Callable[[str], None],
                         options: Optional[dict] = None,
                         on_thinking: Optional[Callable[[str], None]] = None) -> ProviderResponse:
        """Real token-by-token streaming via Ollama's `stream: true` NDJSON response.

        Each line of the response body is one JSON object with a `response`
        chunk; `done: true` marks the final line, which also carries
        `eval_count`. `callback` is invoked once per chunk as it arrives --
        this is a genuine incremental stream, not `generate()` results replayed
        as one chunk. Reasoning models also send `thinking` chunks; those go
        to `on_thinking` (when given) instead of the answer stream.
        """
        # Merged, not substituted -- `options or {...}` dropped every default
        # for any caller passing a partial dict. That exact bug was fixed in
        # generate() (pass 53) and left standing here.
        merged_options = {
            "temperature": 0.2,
            "num_predict": 2048,
            "repeat_penalty": 1.15,
            "top_p": 0.9,
        }
        if options:
            merged_options.update(options)
        merged_options["num_predict"] = budget_for_model(
            model, merged_options["num_predict"])
        if merged_options.get("repeat_last_n", 0) < 0:
            merged_options["repeat_last_n"] = 64
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            # Thinking models (qwen3, deepseek-r1) reason at length by
            # default: minutes of thinking tokens before any answer. Only
            # Thinking mode opts in; everything else answers directly.
            "think": bool((options or {}).get("think", False)),
            "options": merged_options,
        }

        admission = self.breaker.admit(self.base_url)
        if not admission.allowed:
            return self._not_called(admission)
        health, detail = Health.UNKNOWN, "call did not finish"
        start_time = time.time()
        accumulated = []
        tokens_used = 0
        try:
            with requests.post(
                self.generate_url,
                json=payload,
                timeout=self.timeout,
                stream=True,
                proxies=_loopback_proxies(self.generate_url),
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    chunk = json.loads(line)
                    think = chunk.get("thinking", "")
                    if think and on_thinking is not None:
                        _safe_on_thinking(on_thinking, think)
                    piece = chunk.get("response", "")
                    if piece:
                        accumulated.append(piece)
                        callback(piece)
                    if chunk.get("done"):
                        tokens_used = int(chunk.get("eval_count", 0) or 0)
            health, detail = Health.HEALTHY, ""
            return ProviderResponse(
                success=True,
                content="".join(accumulated),
                response_time=time.time() - start_time,
                tokens_used=tokens_used,
                provider_name="ollama",
            )
        except requests.exceptions.Timeout:
            error_msg = (
                f"Ollama did not respond within {self.timeout}s "
                f"(model={model}, prompt {len(prompt)} chars) while streaming."
            )
            health, detail = Health.UNHEALTHY, f"no answer within {self.timeout}s while streaming"
            return ProviderResponse(success=False, content="".join(accumulated),
                                     error_message=error_msg,
                                     response_time=time.time() - start_time,
                                     provider_name="ollama")
        except requests.exceptions.ConnectionError:
            health, detail = Health.UNHEALTHY, f"not reachable at {self.base_url}"
            return ProviderResponse(success=False, content="".join(accumulated),
                                     error_message=f"Ollama server not reachable at {self.base_url}",
                                     response_time=time.time() - start_time,
                                     provider_name="ollama")
        except Exception as e:
            health, detail = _health_of(e), str(e)[:200]
            return ProviderResponse(success=False, content="".join(accumulated),
                                     error_message=str(e),
                                     response_time=time.time() - start_time,
                                     provider_name="ollama")
        finally:
            self.breaker.record(self.base_url, admission, health, detail)


class OpenAICompatibleProvider(ModelProvider):
    """Universal OpenAI-compatible API for Groq, DeepSeek, OpenRouter, OpenAI, vLLM, LM Studio."""

    def __init__(
        self,
        base_url: str = "https://api.openai.com/v1",
        api_key: Optional[str] = None,
        provider_name: str = "openai_compatible",
        timeout: int = DEFAULT_GENERATE_TIMEOUT,
        api_key_env: str = "",
        default_model: str = "",
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or ""
        self.default_model = default_model or "gpt-4o-mini"
        # Keys saved in Settings after start-up must still work: the key is
        # re-read from this variable on every call, never frozen at build.
        self.api_key_env = api_key_env
        self.provider_name = provider_name
        self.timeout = timeout

    def _live_key(self) -> str:
        if self.api_key:
            return self.api_key
        if self.api_key_env:
            return os.environ.get(self.api_key_env, "")
        return (os.environ.get("OPENAI_API_KEY") or os.environ.get("GROQ_API_KEY")
                or os.environ.get("DEEPSEEK_API_KEY") or "")

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        # No known OpenAI-compatible endpoint exposes a "disable
        # chain-of-thought" switch through this API shape, so the flag is
        # accepted for interface parity and otherwise has no effect here.
        if local_only() and not self._is_local():
            # This provider sits in the default fallback chain: without this
            # check a failed local call fell through to api.openai.com
            # whenever OPENAI_API_KEY/GROQ_API_KEY was set.
            return ProviderResponse(False, "", "cloud disabled: SALEHA_LOCAL_ONLY=1",
                                    provider_name=self.provider_name)
        live_key = self._live_key()
        if not live_key and not self._is_local():
            return ProviderResponse(
                success=False,
                content="",
                error_message="API key missing for OpenAI-compatible provider",
                provider_name=self.provider_name,
            )

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {live_key}",
        }

        payload = {
            "model": model or "gpt-4o-mini",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": (options or {}).get("temperature", 0.2),
        }
        tools = (options or {}).get("tools")
        if tools:
            payload["tools"] = tools
            if (options or {}).get("tool_choice"):
                payload["tool_choice"] = options["tool_choice"]

        start_time = time.time()
        try:
            url = f"{self.base_url}/chat/completions"
            resp = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
                proxies=_loopback_proxies(url),
            )
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices", [])
            message = choices[0].get("message", {}) if choices else {}
            content = (message.get("content") or "").strip() if isinstance(message, dict) else ""
            from saleha.core.loop.native_tools import normalize_openai_tool_calls
            tool_calls = normalize_openai_tool_calls(message)
            tokens = data.get("usage", {}).get("total_tokens", 0)
            return ProviderResponse(
                success=True,
                content=content,
                response_time=time.time() - start_time,
                tokens_used=tokens,
                provider_name=self.provider_name,
                tool_calls=tool_calls,
            )
        except requests.HTTPError as exc:
            # Keep the status and Retry-After: the free-tier router switches
            # model on 429/402 and only cools the endpoint it actually saw fail.
            response = getattr(exc, "response", None)
            status = getattr(response, "status_code", None)
            headers_in = getattr(response, "headers", None) or {}
            return ProviderResponse(
                success=False,
                content="",
                error_message=str(exc),
                response_time=time.time() - start_time,
                provider_name=self.provider_name,
                status_code=status if isinstance(status, int) else None,
                retry_after=parse_retry_after(headers_in.get("Retry-After")),
            )
        except Exception as e:
            return ProviderResponse(
                success=False,
                content="",
                error_message=str(e),
                response_time=time.time() - start_time,
                provider_name=self.provider_name,
            )

    def _is_local(self) -> bool:
        """True for an endpoint on this machine (LM Studio, vLLM, llama.cpp server)."""
        from urllib.parse import urlparse
        host = (urlparse(self.base_url).hostname or "").lower()
        return host in ("localhost", "127.0.0.1", "::1")

    def is_available(self) -> bool:
        if self._is_local():
            import urllib.error
            import urllib.request

            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                req = urllib.request.Request(f"{self.base_url}/models", method="GET")
                with opener.open(req, timeout=0.3) as resp:
                    return resp.status == 200
            except (urllib.error.URLError, OSError, ValueError):
                return False
        return bool(self._live_key()) and not local_only()


CLAUDE_CODE_PREFIX = "claude-code"


def local_only() -> bool:
    """True when this run must not send anything to a cloud model."""
    return os.environ.get("SALEHA_LOCAL_ONLY") == "1"


class ClaudeCodeProvider(ModelProvider):
    """Claude via the Claude Code CLI in print mode, on the user's own login.

    Runs `claude -p --output-format json --tools ""` with the prompt on stdin
    (Windows command lines cap at ~32K chars), in an empty temp directory so
    no project CLAUDE.md is pulled into the call, and with every tool
    disabled: this is text generation only, never a second agent acting on
    the machine.

    Model names: "claude-code" (the CLI's default) or "claude-code:<model>",
    e.g. "claude-code:sonnet", "claude-code:opus", "claude-code:haiku".
    """

    provider_name = "claude_code"

    def __init__(self, timeout: int = DEFAULT_GENERATE_TIMEOUT, executable: Optional[str] = None):
        self.timeout = timeout
        # None means "find it"; "" means "treat as not installed" (tests).
        self.executable = shutil.which("claude") if executable is None else executable

    @staticmethod
    def cli_model(model: str) -> str:
        """"claude-code:sonnet" -> "sonnet"; "claude-code" -> "" (CLI default)."""
        rest = (model or "")[len(CLAUDE_CODE_PREFIX):]
        return rest[1:] if rest.startswith((":", "/")) else ""

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        if local_only():
            return ProviderResponse(False, "", "cloud disabled: SALEHA_LOCAL_ONLY=1",
                                    provider_name=self.provider_name)
        if not self.executable:
            return ProviderResponse(False, "", "Claude Code CLI (`claude`) not found on PATH",
                                    provider_name=self.provider_name)
        argv = [self.executable, "-p", "--output-format", "json", "--tools", "",
                "--no-session-persistence", "--strict-mcp-config"]
        name = self.cli_model(model)
        if name:
            argv += ["--model", name]
        start = time.time()
        try:
            with tempfile.TemporaryDirectory(prefix="saleha-claude-") as empty:
                proc = subprocess.run(argv, input=prompt, cwd=empty, capture_output=True,
                                      text=True, encoding="utf-8", errors="replace",
                                      timeout=self.timeout)
        except subprocess.TimeoutExpired:
            return ProviderResponse(False, "", f"claude -p timed out after {self.timeout}s",
                                    response_time=time.time() - start,
                                    provider_name=self.provider_name)
        except OSError as exc:
            return ProviderResponse(False, "", f"could not run claude: {exc}",
                                    provider_name=self.provider_name)
        elapsed = time.time() - start
        try:
            data = json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            detail = (proc.stderr or proc.stdout).strip()[-300:]
            return ProviderResponse(False, "", f"claude -p gave no JSON (exit {proc.returncode}): {detail}",
                                    response_time=elapsed, provider_name=self.provider_name)
        text = str(data.get("result") or "")
        if data.get("is_error") or proc.returncode != 0 or not text.strip():
            return ProviderResponse(False, "", f"claude -p error: {text[:300] or data.get('subtype', 'no result')}",
                                    response_time=elapsed, provider_name=self.provider_name)
        usage = data.get("usage") or {}
        tokens = int(usage.get("input_tokens", 0) or 0) + int(usage.get("output_tokens", 0) or 0)
        return ProviderResponse(True, text.strip(), response_time=elapsed, tokens_used=tokens,
                                provider_name=self.provider_name,
                                cost_usd=float(data.get("total_cost_usd", 0.0) or 0.0))

    def is_available(self) -> bool:
        return bool(self.executable) and not local_only()


GEMINI_PREFIX = "gemini"
# Measured 2026-10-01 on a small fix prompt: gemini-3.8-flash 3.6 s, gemini-3.5-flash 9.7 s.
GEMINI_DEFAULT_MODEL = os.environ.get("SALEHA_GEMINI_MODEL", "gemini-3.8-flash")
_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def user_env(name: str) -> str:
    """An environment variable, falling back to the Windows user environment.

    A key saved in the user's Windows settings is invisible to processes
    that were already running when it was saved (the IDE, and everything it
    starts) until they restart. Reading the HKCU "Environment" registry key
    directly means the
    user does not have to restart anything.
    """
    value = os.environ.get(name, "")
    if value or os.name != "nt":
        return value
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return str(winreg.QueryValueEx(k, name)[0])
    except OSError:
        return ""


def _gemini_retry_delay(resp: Any) -> Optional[float]:
    """Seconds a Gemini 429 asks the caller to wait (RetryInfo.retryDelay), if it says.

    A per-day quota returns infinity: measured, the free tier allows 20
    requests a day per model and still says "retryDelay: 7s", so waiting
    7 s and asking again only burns time until the day ends.
    """
    try:
        details = (resp.json().get("error") or {}).get("details") or []
    except (ValueError, AttributeError):
        return None
    for d in details:
        if (isinstance(d, dict) and str(d.get("@type", "")).endswith("QuotaFailure")
                and any("PerDay" in str(v.get("quotaId", "")) for v in d.get("violations") or []
                        if isinstance(v, dict))):
            return float("inf")
    for d in details:
        if isinstance(d, dict) and str(d.get("@type", "")).endswith("RetryInfo"):
            m = re.match(r"\s*([\d.]+)s\s*$", str(d.get("retryDelay", "")))
            if m:
                return float(m.group(1))
    return None


class GeminiProvider(ModelProvider):
    """Google Gemini through its REST API, with the user's GEMINI_API_KEY.

    The key travels only in the x-goog-api-key header -- never in the URL,
    so it cannot leak into an error message that echoes the request URL.
    """

    provider_name = "gemini"

    def __init__(self, api_key: Optional[str] = None, timeout: int = DEFAULT_GENERATE_TIMEOUT,
                 default_model: str = ""):
        self.api_key = user_env("GEMINI_API_KEY") if api_key is None else api_key
        self.timeout = timeout
        self.default_model = default_model or GEMINI_DEFAULT_MODEL

    @staticmethod
    def api_model(model: str) -> str:
        """"gemini" -> default; "gemini:x" -> "x"; "gemini-2.5-pro" -> itself."""
        name = (model or "").strip()
        if name in (GEMINI_PREFIX, f"{GEMINI_PREFIX}:"):
            return GEMINI_DEFAULT_MODEL
        if name.startswith(f"{GEMINI_PREFIX}:"):
            return name.split(":", 1)[1]
        return name

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        if local_only():
            return ProviderResponse(False, "", "cloud disabled: SALEHA_LOCAL_ONLY=1",
                                    provider_name=self.provider_name)
        if not self.api_key:
            return ProviderResponse(False, "", "GEMINI_API_KEY is not set",
                                    provider_name=self.provider_name)
        body: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if options and "temperature" in options:
            body["generationConfig"] = {"temperature": options["temperature"]}
        start = time.time()
        # 429 / 500 / 503 are usually momentary ("high demand" was measured
        # mid-benchmark). A per-minute quota tells how long to wait
        # (RetryInfo.retryDelay); waiting 2-6 s against a 30 s window only
        # spent the retries. A wait over a minute is a daily quota: give up.
        resp = None
        backoff = (2.0, 6.0, 20.0)
        for attempt in range(len(backoff) + 1):
            try:
                resp = requests.post(_GEMINI_URL.format(model=self.api_model(model)), json=body,
                                     headers={"x-goog-api-key": self.api_key}, timeout=self.timeout)
            except requests.RequestException as exc:
                return ProviderResponse(False, "", f"Gemini request failed: {type(exc).__name__}",
                                        response_time=time.time() - start,
                                        provider_name=self.provider_name)
            if resp.status_code not in (429, 500, 503) or attempt == len(backoff):
                break
            wait = _gemini_retry_delay(resp)
            if wait is not None and wait > 60:
                break
            time.sleep(wait if wait is not None else backoff[attempt])
        assert resp is not None  # the loop always makes at least one request
        elapsed = time.time() - start
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.status_code != 200:
            msg = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
            return ProviderResponse(False, "", f"Gemini HTTP {resp.status_code}: {msg[:300]}",
                                    response_time=elapsed, provider_name=self.provider_name,
                                    status_code=resp.status_code,
                                    retry_after=_gemini_retry_delay(resp))
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        text = "".join(str(part.get("text", "")) for part in parts if not part.get("thought"))
        if not text.strip():
            why = ((data.get("promptFeedback") or {}).get("blockReason")
                   or (candidates[0].get("finishReason") if candidates else "no candidates"))
            return ProviderResponse(False, "", f"Gemini returned no text ({why})",
                                    response_time=elapsed, provider_name=self.provider_name)
        tokens = int((data.get("usageMetadata") or {}).get("totalTokenCount", 0) or 0)
        return ProviderResponse(True, text.strip(), response_time=elapsed, tokens_used=tokens,
                                provider_name=self.provider_name)

    def is_available(self) -> bool:
        return bool(self.api_key) and not local_only()


SALEHA_CLOUD_PREFIX = "saleha-cloud"
SALEHA_CLOUD_URL_ENV = "SALEHA_CLOUD_URL"
SALEHA_CLOUD_KEY_ENV = "SALEHA_API_KEY"
SALEHA_CLOUD_MODEL_ENV = "SALEHA_CLOUD_MODEL"


class SalehaCloudProvider(ModelProvider):
    """Saleha's own cloud: the subscription endpoint (PLAN.md P1, server in P2).

    Auth is a Bearer key (`SALEHA_API_KEY`) against the base URL
    (`SALEHA_CLOUD_URL`). Model names: "saleha-cloud:<model>" (e.g.
    "saleha-cloud:saleha:4b") or bare "saleha-cloud", which resolves to
    `SALEHA_CLOUD_MODEL` or "" (the server's default).

    Wire contract with the P2 server, kept deliberately small:
    POST {base}/v1/generate with {"model", "prompt", "options"} expects
    JSON {"content", "model_used"?, "tokens_used"?, "cost_usd"?}. Every
    deviation -- wrong status, non-JSON body, missing content -- is a
    failure carrying the real reason, never a fabricated answer.

    Reachable only by an explicit "saleha-cloud" model name. It is not
    part of the local-failure fallback list: a run that never asked for
    the cloud never gets it.
    """

    provider_name = "saleha_cloud"

    def __init__(self, timeout: int = DEFAULT_GENERATE_TIMEOUT,
                 base_url: Optional[str] = None, api_key: Optional[str] = None,
                 default_model: str = ""):
        self.timeout = timeout
        # None means "read the environment"; a string (possibly empty) is
        # taken as given, so tests can pin both without touching env.
        self._base_url = base_url
        self._api_key = api_key
        self.default_model = default_model

    def base_url(self) -> str:
        raw = (self._base_url if self._base_url is not None
               else os.environ.get(SALEHA_CLOUD_URL_ENV, ""))
        return (raw or "").strip().rstrip("/")

    def api_key(self) -> str:
        raw = (self._api_key if self._api_key is not None
               else os.environ.get(SALEHA_CLOUD_KEY_ENV, ""))
        return (raw or "").strip()

    @staticmethod
    def cloud_model(model: str) -> str:
        """"saleha-cloud" -> ""; "saleha-cloud:x" -> "x"; "x" -> "x"."""
        name = (model or "").strip()
        if name == SALEHA_CLOUD_PREFIX:
            return ""
        if name.startswith(f"{SALEHA_CLOUD_PREFIX}:"):
            return name[len(SALEHA_CLOUD_PREFIX) + 1:]
        return name

    def _missing_env(self) -> List[str]:
        return [env for env, present in (
            (SALEHA_CLOUD_URL_ENV, bool(self.base_url())),
            (SALEHA_CLOUD_KEY_ENV, bool(self.api_key())),
        ) if not present]

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        if local_only():
            return ProviderResponse(False, "", "cloud disabled: SALEHA_LOCAL_ONLY=1",
                                    provider_name=self.provider_name)
        missing = self._missing_env()
        if missing:
            return ProviderResponse(
                False, "", f"Saleha Cloud is not configured: set {', '.join(missing)}",
                provider_name=self.provider_name)
        base = self.base_url()
        resolved = (self.cloud_model(model) or self.default_model
                    or os.environ.get(SALEHA_CLOUD_MODEL_ENV, "").strip())
        body: Dict[str, Any] = {"model": resolved, "prompt": prompt, "stream": False}
        if options:
            body["options"] = options
        if disable_reasoning:
            # Same top-level think:false OllamaProvider sends; the server
            # forwards it. A thinking qwen3.5:4b answers nothing in budget.
            body["think"] = False
        start = time.time()
        try:
            resp = requests.post(f"{base}/v1/generate", json=body,
                                 headers={"Authorization": f"Bearer {self.api_key()}"},
                                 timeout=self.timeout)
        except requests.RequestException as exc:
            return ProviderResponse(False, "", f"Saleha Cloud request failed: {type(exc).__name__}",
                                    response_time=time.time() - start,
                                    provider_name=self.provider_name)
        elapsed = time.time() - start
        if resp.status_code != 200:
            detail = ""
            try:
                payload = resp.json()
                if isinstance(payload, dict):
                    detail = str(payload.get("error") or payload.get("message") or "")[:300]
            except ValueError:
                detail = (resp.text or "")[:300]
            if resp.status_code in (401, 403):
                msg = f"Saleha Cloud rejected the key (HTTP {resp.status_code})"
            elif resp.status_code == 402:
                msg = "Saleha Cloud: payment required / quota exhausted (HTTP 402)"
            elif resp.status_code == 404:
                msg = (f"Saleha Cloud: no /v1/generate at {base} (HTTP 404) -- "
                       "is the Saleha Cloud server deployed there?")
            else:
                msg = f"Saleha Cloud HTTP {resp.status_code}"
            if detail:
                msg = f"{msg}: {detail}"
            return ProviderResponse(False, "", msg, response_time=elapsed,
                                    provider_name=self.provider_name,
                                    status_code=resp.status_code,
                                    retry_after=parse_retry_after(
                                        (getattr(resp, "headers", None) or {}).get("Retry-After")))
        try:
            data = resp.json()
        except ValueError:
            return ProviderResponse(False, "", "Saleha Cloud returned a non-JSON body",
                                    response_time=elapsed, provider_name=self.provider_name)
        if not isinstance(data, dict) or "content" not in data:
            return ProviderResponse(False, "",
                                    "Saleha Cloud response JSON has no 'content' field",
                                    response_time=elapsed, provider_name=self.provider_name)
        text = str(data.get("content") or "")
        if not text.strip():
            return ProviderResponse(False, "", "Saleha Cloud returned empty content",
                                    response_time=elapsed, provider_name=self.provider_name)
        try:
            tokens = int(data.get("tokens_used") or 0)
        except (TypeError, ValueError):
            tokens = 0
        try:
            cost = float(data.get("cost_usd") or 0.0)
        except (TypeError, ValueError):
            cost = 0.0
        return ProviderResponse(
            True, text.strip(), response_time=elapsed, tokens_used=tokens,
            provider_name=self.provider_name,
            model_used=str(data.get("model_used") or resolved or model),
            cost_usd=cost)

    def is_available(self) -> bool:
        return not self._missing_env() and not local_only()

    def unavailable_reason(self) -> str:
        if local_only():
            return "cloud disabled: SALEHA_LOCAL_ONLY=1"
        missing = self._missing_env()
        if missing:
            return f"set {', '.join(missing)} to use Saleha Cloud"
        return super().unavailable_reason()


LOCAL_TRANSFORMER_PREFIX = "saleha-nano"


def local_transformer_provider_for(model: str) -> Optional[ModelProvider]:
    """Provider for explicit ``saleha-nano[:checkpoint]`` local models."""
    name = (model or "").strip()
    if name == LOCAL_TRANSFORMER_PREFIX or name.startswith(f"{LOCAL_TRANSFORMER_PREFIX}:"):
        from saleha.core.training.transformer_provider import LocalTransformerProvider

        return LocalTransformerProvider()
    return None


def cloud_provider_for(model: str) -> Optional[ModelProvider]:
    """The provider a cloud model name belongs to, or None for local models."""
    name = model or ""
    if name.startswith(CLAUDE_CODE_PREFIX):
        return ClaudeCodeProvider()
    if name.startswith(GEMINI_PREFIX):
        return GeminiProvider()
    if name == SALEHA_CLOUD_PREFIX or name.startswith(f"{SALEHA_CLOUD_PREFIX}:"):
        return SalehaCloudProvider()
    return None


@dataclass(frozen=True)
class CloudCallEstimate:
    """Pre-call estimated token spend, USD cost, and latency for explicit confirmation."""

    model: str
    provider: str
    estimated_prompt_tokens: int
    estimated_completion_tokens: int
    estimated_cost_usd: float
    estimated_latency_s: float


def estimate_cloud_call(
    model: str,
    prompt: str,
    max_completion_tokens: int = 1024,
) -> CloudCallEstimate:
    """Estimate USD cost and latency before issuing any cloud request (PLAN.md P1)."""
    from saleha.core.skills.cost_governor import price_tokens

    clean_model = (model or "").strip()
    if ":" in clean_model and clean_model.startswith(("saleha-cloud:", "claude-code:", "gemini:")):
        provider_tag, raw_model = clean_model.split(":", 1)
    else:
        provider_tag, raw_model = "cloud", clean_model
    est_prompt_toks = max(1, (len(prompt or "") + 3) // 4)
    est_comp_toks = max(1, int(max_completion_tokens))
    # Map saleha-cloud / claude-code aliases cleanly to known rate prefixes.
    pricing_key = raw_model or clean_model
    if provider_tag == "claude-code" and not pricing_key.lower().startswith("claude"):
        pricing_key = f"claude-{pricing_key}"
    elif provider_tag == "gemini" and not pricing_key.lower().startswith("gemini"):
        pricing_key = f"gemini-{pricing_key}"
    priced = price_tokens(pricing_key, est_prompt_toks, est_comp_toks)
    latency_s = 1.8 if "flash" in pricing_key.lower() or "haiku" in pricing_key.lower() else 4.5
    return CloudCallEstimate(
        model=clean_model,
        provider=provider_tag,
        estimated_prompt_tokens=est_prompt_toks,
        estimated_completion_tokens=est_comp_toks,
        estimated_cost_usd=float(priced["cost_usd"]),
        estimated_latency_s=latency_s,
    )


def confirm_cloud_call(
    estimate: CloudCallEstimate,
    *,
    confirm_fn: Optional[Callable[[CloudCallEstimate], bool]] = None,
    require_confirm: Optional[bool] = None,
) -> tuple[bool, str]:
    """Require explicit consent before paid cloud calls when configured or interactive."""
    if os.environ.get("SALEHA_CLOUD_CONFIRMED") == "1":
        return True, "pre-confirmed via SALEHA_CLOUD_CONFIRMED=1"
    if confirm_fn is not None:
        ok = bool(confirm_fn(estimate))
        return ok, "approved by confirm_fn" if ok else "declined by user confirmation callback"

    forced = require_confirm if require_confirm is not None else (
        os.environ.get("SALEHA_REQUIRE_CLOUD_CONFIRM") == "1"
        or (sys.stdin is not None and sys.stdout is not None and sys.stdin.isatty() and sys.stdout.isatty())
    )
    if not forced:
        return True, "non-interactive test/batch mode without forced confirmation"

    try:
        answer = input(
            f"[Saleha Cloud Gate] Model={estimate.model} ({estimate.provider}) | "
            f"~{estimate.estimated_prompt_tokens}+{estimate.estimated_completion_tokens} tok | "
            f"Est. cost=${estimate.estimated_cost_usd:.5f}, latency~{estimate.estimated_latency_s:.1f}s. "
            "Proceed? [y/N]: "
        ).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False, "cloud confirmation aborted"
    approved = answer in ("y", "yes")
    return approved, "approved by interactive prompt" if approved else "declined at interactive prompt"


def _unavailable(provider: object) -> str:
    """A skipped provider still shows up in the chain's error: an empty list read as 'no reason'."""
    reason = provider.unavailable_reason() if isinstance(provider, ModelProvider) else "not available"
    return f"{getattr(provider, 'provider_name', 'unknown')}: skipped, {reason}"


# -- cloud fallback: the user's own keys -------------------------------------
# Anyone can add a key in Settings; when the local model fails, the chain
# tries these cloud providers in order. Each entry: id, key variable, endpoint,
# default model, and the variable overriding that model.

CLOUD_PROVIDERS: List[Dict[str, str]] = [
    {"id": "groq", "env": "GROQ_API_KEY", "base_url": "https://api.groq.com/openai/v1",
     "model": "llama-3.3-70b-versatile", "model_env": "GROQ_MODEL"},
    {"id": "openai", "env": "OPENAI_API_KEY", "base_url": "https://api.openai.com/v1",
     "model": "gpt-4o-mini", "model_env": "OPENAI_MODEL"},
    {"id": "openrouter", "env": "OPENROUTER_API_KEY", "base_url": "https://openrouter.ai/api/v1",
     "model": "qwen/qwen3.8-27b:free", "model_env": "OPENROUTER_MODEL"},
    {"id": "deepseek", "env": "DEEPSEEK_API_KEY", "base_url": "https://api.deepseek.com/v1",
     "model": "deepseek-chat", "model_env": "DEEPSEEK_MODEL"},
    {"id": "gemini", "env": "GEMINI_API_KEY", "kind": "gemini",
     "model": "gemini-3.8-flash", "model_env": "SALEHA_GEMINI_MODEL"},
]

CLOUD_SETTINGS_PATH = str(get_saleha_home() / "cloud.json")


def get_cloud_settings(path: Optional[str] = None) -> Dict[str, Any]:
    """{enabled, models: {provider_id: model}}. Missing file means on with defaults."""
    import json as _json

    try:
        with open(path or CLOUD_SETTINGS_PATH, "r", encoding="utf-8") as fh:
            raw = _json.load(fh)
    except (OSError, ValueError):
        return {"enabled": True, "models": {}}
    if not isinstance(raw, dict):
        return {"enabled": True, "models": {}}
    models = raw.get("models") if isinstance(raw.get("models"), dict) else {}
    return {"enabled": raw.get("enabled", True) is not False,
            "models": {str(k): str(v) for k, v in models.items() if v}}


def save_cloud_settings(enabled: bool = True, models: Optional[Dict[str, str]] = None,
                        path: Optional[str] = None) -> Dict[str, Any]:
    """Store the fallback switch and per-provider models. Unknown ids are refused."""
    import json as _json

    known = {c["id"] for c in CLOUD_PROVIDERS}
    clean = {k: v.strip() for k, v in (models or {}).items() if k in known and v.strip()}
    data = {"enabled": enabled, "models": clean}
    target = path or CLOUD_SETTINGS_PATH
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        _json.dump(data, fh, indent=2)
    os.replace(tmp, target)
    return data


def cloud_fallback_providers() -> List[ModelProvider]:
    """Fresh cloud providers from today's keys and settings (never frozen)."""
    settings = get_cloud_settings()
    if not settings["enabled"] or local_only():
        return []
    out: List[ModelProvider] = []
    for spec in CLOUD_PROVIDERS:
        if not os.environ.get(spec["env"], "").strip():
            continue
        model = (settings["models"].get(spec["id"])
                 or os.environ.get(spec["model_env"], "").strip()
                 or spec["model"])
        if spec.get("kind") == "gemini":
            out.append(GeminiProvider(default_model=model))
            out[-1].provider_name = "cloud_gemini"
            continue
        base = spec["base_url"]
        if spec["id"] == "openai":
            base = os.environ.get("OPENAI_BASE_URL", base).strip() or base
        out.append(OpenAICompatibleProvider(base_url=base, provider_name=f"cloud_{spec['id']}",
                                                  api_key_env=spec["env"], default_model=model))
    return out


class FallbackChainProvider(ModelProvider):
    """
    Intelligent cascade provider:
    Tries providers in sequence (e.g. Local Ollama -> Groq/DeepSeek -> Cloud API).
    Ensures zero interruption for developers.
    """

    def __init__(
        self,
        providers: Optional[List[ModelProvider]] = None,
        *,
        confirm_cloud_fn: Optional[Callable[[CloudCallEstimate], bool]] = None,
        require_cloud_confirm: Optional[bool] = None,
    ):
        # Local providers only; cloud ones are built fresh on every call from
        # today's keys and settings, so a key saved in Settings works at once
        # without restarting the engine.
        self.providers = providers if providers is not None else [OllamaProvider()]
        self._auto_local_fallback = providers is None
        self.confirm_cloud_fn = confirm_cloud_fn
        self.require_cloud_confirm = require_cloud_confirm

    def _gate_cloud_call(
        self,
        cloud: ModelProvider,
        model: str,
        prompt: str,
    ) -> Optional[ProviderResponse]:
        est = estimate_cloud_call(model, prompt)
        allowed, gate_reason = confirm_cloud_call(
            est,
            confirm_fn=self.confirm_cloud_fn,
            require_confirm=self.require_cloud_confirm,
        )
        if not allowed:
            return ProviderResponse(
                False,
                "",
                (
                    f"cloud call refused before dispatch ({gate_reason}; "
                    f"est=${est.estimated_cost_usd:.5f}, ~{est.estimated_latency_s:.1f}s)"
                ),
                provider_name=getattr(cloud, "provider_name", "cloud"),
                model_used=model,
            )
        return None

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        """
        `response_format` (a JSON schema) is forwarded to providers that
        support constrained decoding and silently ignored by those that do
        not, so a caller relying on it degrades rather than breaking. It was
        previously dropped here, which meant the action-menu loop's
        constrained decoding never actually took effect. `disable_reasoning`
        is forwarded the same way.

        A cloud model name ("claude-code:...", "gemini...") goes straight to its provider:
        sending it down the local chain would only produce Ollama "model not
        found" errors before reaching it. If that named provider answers that
        its own quota is gone (429/402/401), the free-tier router takes over on
        the same call instead of returning the error -- a manual model choice
        must not become a dead end for the rest of the day.
        """
        local = local_transformer_provider_for(model)
        if local is not None:
            res = local.generate(model=model, prompt=prompt, options=options,
                                 response_format=response_format,
                                 disable_reasoning=disable_reasoning)
            if not res.model_used:
                res.model_used = model
            return res
        cloud = cloud_provider_for(model)
        if cloud is not None:
            gated = self._gate_cloud_call(cloud, model, prompt)
            if gated is not None:
                return gated
            res = cloud.generate(model=model, prompt=prompt, options=options,
                                 response_format=response_format,
                                 disable_reasoning=disable_reasoning)
            if not res.model_used:
                res.model_used = model
            if not res.success:
                return self._switch_after_named_quota(cloud, model, res, prompt, options,
                                                      response_format, disable_reasoning)
            return res
        errors = []
        for p in self.providers:
            if p.is_available():
                try:
                    res = p.generate(model=model, prompt=prompt, options=options,
                                     response_format=response_format,
                                     disable_reasoning=disable_reasoning)
                except TypeError:
                    # Provider predates one of these keyword arguments -- still usable.
                    res = p.generate(model=model, prompt=prompt, options=options)
                if res.success:
                    if not res.model_used:
                        res.model_used = model
                    return res
                errors.append(f"{getattr(p, 'provider_name', 'unknown')}: {res.error_message}")
            else:
                errors.append(_unavailable(p))
        # Ollama failed or is down: probe live local OpenAI-compatible servers
        # (llama.cpp / vLLM / LM Studio) before falling through to cloud.
        if self._auto_local_fallback:
            from saleha.core.platform.runtime_bootstrap import discover_local_openai_servers

            for srv in discover_local_openai_servers(timeout=0.3):
                local_p = OpenAICompatibleProvider(
                    base_url=srv.base_url,
                    api_key="local",
                    provider_name=srv.name,
                    default_model=srv.models[0],
                )
                local_res = local_p.generate(
                    model=srv.models[0],
                    prompt=prompt,
                    options=options,
                    response_format=response_format,
                    disable_reasoning=disable_reasoning,
                )
                if local_res.success:
                    if not local_res.model_used:
                        local_res.model_used = srv.models[0]
                    return local_res
                errors.append(f"{srv.name}: {local_res.error_message}")
        # Local models failed: try the free tiers of the user's own keys, in
        # priority order. The router remembers which endpoint+model returned
        # 429/402 and for how long, so the next call skips that quota instead
        # of retrying a limit that has already run out.
        from saleha.core.platform.free_tier import free_router

        router = free_router()
        if router.has_providers():
            routed = router.generate(model=model, prompt=prompt, options=options,
                                     response_format=response_format,
                                     disable_reasoning=disable_reasoning)
            if routed.success:
                return routed
            errors.append(routed.error_message)

        # If all providers unavailable or failed, return composite error
        return ProviderResponse(
            success=False,
            content="",
            error_message="All providers in fallback chain failed: " + " | ".join(errors),
            provider_name="fallback_chain",
        )

    def is_available(self) -> bool:
        return any(p.is_available() for p in self.providers)

    def stream_generate(self, model: str, prompt: str, callback: Callable[[str], None],
                         options: Optional[dict] = None,
                         on_thinking: Optional[Callable[[str], None]] = None) -> ProviderResponse:
        """Streams from the first available provider; falls through on failure.

        Same cascade behavior as generate(): each provider is tried in order,
        cloud keys included, and a provider without real streaming still
        degrades honestly (one chunk) via the base class rather than breaking
        the caller. Thinking chunks go to `on_thinking` where supported.
        """
        # A cloud model name skips the local chain here exactly as it does
        # in generate() -- previously it fell into Ollama "model not found"
        # and only ever reached the user's own key clouds.
        local = local_transformer_provider_for(model)
        if local is not None:
            res = self._stream_one(local, model, prompt, callback, options, on_thinking)
            if not res.model_used:
                res.model_used = model
            return res
        cloud = cloud_provider_for(model)
        if cloud is not None:
            gated = self._gate_cloud_call(cloud, model, prompt)
            if gated is not None:
                return gated
            res = self._stream_one(cloud, model, prompt, callback, options, on_thinking)
            if not res.model_used:
                res.model_used = model
            if not res.success:
                from saleha.core.platform.free_tier import classify_failure, free_router

                seconds, reason = classify_failure(res)
                router = free_router() if seconds > 0 else None
                if (router is not None and router.has_providers()
                        and self._is_free_family(getattr(cloud, "provider_name", ""), router)):
                    routed = router.stream_generate(model=model, prompt=prompt,
                                                    callback=callback, options=options,
                                                    on_thinking=on_thinking)
                    if routed.success:
                        return routed
                    res.error_message = (
                        f"{res.error_message} [{reason}; free-tier switch failed] | "
                        f"{routed.error_message}"
                    )
            return res
        errors = []
        for p in self.providers:
            if p.is_available():
                res = self._stream_one(p, model, prompt, callback, options, on_thinking)
                if res.success:
                    if not res.model_used:
                        res.model_used = model
                    return res
                errors.append(f"{getattr(p, 'provider_name', 'unknown')}: {res.error_message}")
            else:
                errors.append(_unavailable(p))
        from saleha.core.platform.free_tier import free_router

        router = free_router()
        if router.has_providers():
            routed = router.stream_generate(model=model, prompt=prompt, callback=callback,
                                            options=options, on_thinking=on_thinking)
            if routed.success:
                return routed
            errors.append(routed.error_message)

        return ProviderResponse(
            success=False,
            content="",
            error_message="All providers in fallback chain failed: " + " | ".join(errors),
            provider_name="fallback_chain",
        )

    def _switch_after_named_quota(self, cloud: ModelProvider, model: str,
                                  failure: ProviderResponse, prompt: str,
                                  options: Optional[dict],
                                  response_format: Optional[dict],
                                  disable_reasoning: bool) -> ProviderResponse:
        """A named cloud model burned its quota: answer from the next free one.

        Only a quota-class failure switches. A 400/parse error is the request's
        fault and switching would just repeat it, so it is returned unchanged.
        """
        from saleha.core.platform.free_tier import classify_failure, free_router

        seconds, reason = classify_failure(failure)
        if seconds <= 0:
            return failure
        router = free_router()
        if not router.has_providers():
            return failure
        named = getattr(cloud, "provider_name", "")
        if not self._is_free_family(named, router):
            return failure
        routed = router.generate(model=model, prompt=prompt, options=options,
                                 response_format=response_format,
                                 disable_reasoning=disable_reasoning)
        if routed.success:
            return routed
        failure.error_message = (
            f"{failure.error_message} [{reason}; free-tier switch failed] | "
            f"{routed.error_message}"
        )
        return failure

    @staticmethod
    def _is_free_family(provider_name: str, router: Any) -> bool:
        """True when this named provider also appears in the free-tier chain."""
        names = set(router.provider_names())
        return provider_name in names or f"cloud_{provider_name}" in names

    @staticmethod
    def _stream_one(p: ModelProvider, model: str, prompt: str, callback: Callable[[str], None],
                     options: Optional[dict], on_thinking: Optional[Callable[[str], None]]) -> ProviderResponse:
        try:
            import inspect as _inspect
            if on_thinking is not None and "on_thinking" in _inspect.signature(p.stream_generate).parameters:
                return p.stream_generate(model=model, prompt=prompt, callback=callback,
                                         options=options, on_thinking=on_thinking)
        except (TypeError, ValueError):
            pass
        return p.stream_generate(model=model, prompt=prompt, callback=callback, options=options)


class MockProvider(ModelProvider):
    """Deterministic zero-latency mock provider for tests."""

    def __init__(self, default_response: str = "def solve():\n    return 42"):
        self.default_response = default_response

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        return ProviderResponse(
            success=True,
            content=self.default_response,
            response_time=0.001,
            tokens_used=12,
            provider_name="mock",
        )

    def is_available(self) -> bool:
        return True


# Default active provider singleton
default_provider: ModelProvider = FallbackChainProvider()
model_provider = default_provider
