"""Free-tier routing: an exhausted free model is skipped, not retried.

These tests pin the two behaviours the router exists for:

1. A 429/402 endpoint is skipped on the very next call, so the caller does not
   spend its latency on a quota that has already run out.
2. The next free model -- a different model and, when needed, a different
   company -- answers instead.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, List, Optional
from unittest import mock

import pytest
import requests

from saleha.core.platform.free_tier import (
    QuotaLedger,
    classify_failure,
    endpoint_key,
    free_router,
)
from saleha.core.platform.model_provider import (
    FallbackChainProvider,
    ModelProvider,
    OpenAICompatibleProvider,
    ProviderResponse,
)

GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_ALT = "llama-3.1-8b-instant"
GEMINI_MODEL = "gemini-3.8-flash"


class _Endpoint(ModelProvider):
    """A scripted free endpoint: one response per call, in order."""

    def __init__(self, provider_name: str, model: str,
                 responses: List[ProviderResponse]) -> None:
        self.provider_name = provider_name
        self.default_model = model
        self._responses = list(responses)
        self.calls: List[str] = []

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 **_: Any) -> ProviderResponse:
        self.calls.append(model)
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]

    def is_available(self) -> bool:
        return True


class _LocalDown(ModelProvider):
    provider_name = "fail_local"

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 **_: Any) -> ProviderResponse:
        return ProviderResponse(False, "", "local is down", provider_name=self.provider_name)

    def is_available(self) -> bool:
        return True


def _rate_limited(player: str = "groq") -> ProviderResponse:
    return ProviderResponse(False, "", f"{player}: 429 Too Many Requests",
                            provider_name=player, status_code=429)


def _ok(player: str = "gemini", content: str = "answer") -> ProviderResponse:
    return ProviderResponse(True, content, provider_name=player)


def _ledger(tmp_path: Path, now: Callable[[], float]) -> QuotaLedger:
    return QuotaLedger(tmp_path / "free_quota.json", now=now)


def test_classify_failure_switches_on_quota_and_ignores_a_bad_request() -> None:
    limited = ProviderResponse(False, "", "429 Too Many Requests", status_code=429)
    seconds, reason = classify_failure(limited)
    assert seconds == 60.0
    assert "429" in reason

    with_retry = ProviderResponse(False, "", "429", status_code=429, retry_after=42.0)
    assert classify_failure(with_retry)[0] == 42.0

    daily = ProviderResponse(False, "", "429 daily quota exceeded for this model",
                             status_code=429)
    assert classify_failure(daily)[0] == 6 * 3600.0

    assert classify_failure(ProviderResponse(False, "", "402 payment required",
                                             status_code=402))[0] == 3600.0
    assert classify_failure(ProviderResponse(False, "", "401 unauthorized",
                                             status_code=401))[0] == 3600.0
    assert classify_failure(ProviderResponse(False, "", "503 busy",
                                             status_code=503))[0] == 30.0
    # A malformed request says nothing about quota: switch this call, cool nothing.
    assert classify_failure(ProviderResponse(False, "", "400 bad request",
                                             status_code=400))[0] == 0.0


def test_the_ledger_survives_a_restart_with_the_same_clock(tmp_path: Path) -> None:
    now = [1000.0]
    first = _ledger(tmp_path, lambda: now[0])
    block = first.block("cloud_groq/model-a", 60, "rate limited (429)", status=429)
    assert block.until == 1060.0

    second = _ledger(tmp_path, lambda: now[0])
    assert second.blocked("cloud_groq/model-a") is not None
    now[0] = 1061.0
    assert second.blocked("cloud_groq/model-a") is None


def test_the_router_switches_to_the_next_free_model_immediately(tmp_path: Path) -> None:
    now = [1000.0]
    limited = _Endpoint("cloud_groq", GROQ_MODEL, [_rate_limited()])
    healthy = _Endpoint("cloud_gemini", GEMINI_MODEL, [_ok()])
    router = free_router(_ledger(tmp_path, lambda: now[0]))
    router._provider_source = lambda: [limited, healthy]

    first = router.generate(model="qwen2.5-coder:3b", prompt="hi")
    assert first.success is True
    assert first.model_used == f"cloud_gemini/{GEMINI_MODEL}"
    assert first.content == "answer"
    # Both of Groq's free models were rate limited before the switch.
    assert limited.calls == [GROQ_MODEL, GROQ_ALT]
    assert healthy.calls == [GEMINI_MODEL]

    # Second call: the exhausted endpoint is skipped, not tried again.
    now[0] += 5
    second = router.generate(model="qwen2.5-coder:3b", prompt="hi")
    assert second.success is True
    assert limited.calls == [GROQ_MODEL, GROQ_ALT]
    assert healthy.calls == [GEMINI_MODEL] * 2


def test_the_router_tries_the_providers_other_free_models_first(tmp_path: Path) -> None:
    fixed = 1000.0

    class _MultiModel(ModelProvider):
        provider_name = "cloud_openrouter"
        default_model = "qwen/qwen3.8-27b:free"

        def __init__(self) -> None:
            self.calls: List[str] = []

        def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                     **_: Any) -> ProviderResponse:
            self.calls.append(model)
            if model == "qwen/qwen3.8-27b:free":
                return ProviderResponse(False, "", "429 rate limited",
                                        provider_name=self.provider_name, status_code=429)
            return ProviderResponse(True, "second free model",
                                    provider_name=self.provider_name)

        def is_available(self) -> bool:
            return True

    provider = _MultiModel()
    router = free_router(_ledger(tmp_path, lambda: fixed))
    router._provider_source = lambda: [provider]

    result = router.generate(model="qwen2.5-coder:3b", prompt="hi")

    assert result.success is True
    assert result.content == "second free model"
    assert provider.calls[0] == "qwen/qwen3.8-27b:free"
    assert provider.calls[1] == "deepseek/deepseek-r1:free"
    assert result.model_used == "cloud_openrouter/deepseek/deepseek-r1:free"


def test_every_free_model_cooling_fails_with_the_next_available_time(tmp_path: Path) -> None:
    now = [1000.0]
    limited = _Endpoint("cloud_groq", GROQ_MODEL, [_rate_limited()])
    router = free_router(_ledger(tmp_path, lambda: now[0]))
    router._provider_source = lambda: [limited]

    first = router.generate(model="m", prompt="p")
    assert first.success is False
    assert first.content == ""

    now[0] += 10
    second = router.generate(model="m", prompt="p")

    assert second.success is False
    assert "cooling" in second.error_message
    assert "next free model available at" in second.error_message


def test_status_distinguishes_untried_from_cooling(tmp_path: Path) -> None:
    now = [1000.0]
    limited = _Endpoint("cloud_groq", GROQ_MODEL, [_rate_limited()])
    fresh = _Endpoint("cloud_gemini", GEMINI_MODEL, [_ok()])
    router = free_router(_ledger(tmp_path, lambda: now[0]))
    router._provider_source = lambda: [limited, fresh]

    router.generate(model="m", prompt="p")
    status = router.status("m")

    cooling = [row for row in status["models"] if row["cooling"]]
    untried = [row for row in status["models"] if not row["cooling"]]
    assert [row["endpoint"] for row in cooling] == ["cloud_groq", "cloud_groq"]
    assert all(row["last_status"] == 429 for row in cooling)
    assert all(row["attempts"] == 0 for row in untried)


def test_the_fallback_chain_uses_the_ledger_across_calls(tmp_path: Path) -> None:
    limited = _Endpoint("cloud_groq", GROQ_MODEL, [_rate_limited()])
    healthy = _Endpoint("cloud_gemini", GEMINI_MODEL, [_ok()])
    chain = FallbackChainProvider(providers=[_LocalDown()])

    with mock.patch.dict(os.environ, {"SALEHA_FREE_QUOTA_PATH": str(tmp_path / "q.json")}), \
            mock.patch("saleha.core.platform.model_provider.cloud_fallback_providers",
                       return_value=[limited, healthy]):
        first = chain.generate(model="qwen2.5-coder:3b", prompt="hi")
        second = chain.generate(model="qwen2.5-coder:3b", prompt="hi")

    assert first.success is True and second.success is True
    assert first.model_used == f"cloud_gemini/{GEMINI_MODEL}"
    # Groq is called once per model, then never again while it is cooling.
    assert limited.calls == [GROQ_MODEL, GROQ_ALT]
    assert healthy.calls == [GEMINI_MODEL, GEMINI_MODEL]


def test_openai_compatible_provider_reports_status_and_retry_after() -> None:
    provider = OpenAICompatibleProvider(base_url="https://api.groq.com/openai/v1",
                                        api_key="test-key", provider_name="cloud_groq")
    response = mock.Mock(status_code=429, headers={"Retry-After": "42"})
    error = requests.HTTPError("429 Client Error", response=response)

    with mock.patch("saleha.core.platform.model_provider.requests.post",
                    side_effect=error):
        result = provider.generate(model=GROQ_MODEL, prompt="hi")

    assert result.success is False
    assert result.status_code == 429
    assert result.retry_after == 42.0


def test_unclassified_failure_blocks_nothing(tmp_path: Path) -> None:
    ledger = _ledger(tmp_path, lambda: 1000.0)
    block = ledger.record_failure(
        endpoint_key("cloud_groq", "m"),
        ProviderResponse(False, "", "400 bad request", status_code=400),
    )
    assert block is None
    assert ledger.snapshot() == {}


def test_a_ledger_write_failure_is_not_silent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "missing-dir" / "quota.json"
    blocker = mock.Mock(side_effect=OSError("disk full"))
    with mock.patch("saleha.core.platform.free_tier.os.replace", blocker):
        ledger = QuotaLedger(path, now=lambda: 1000.0)
        ledger.block("cloud_groq/m", 60, "rate limited")

    captured = capsys.readouterr()
    assert "could not write" in captured.err


def test_the_user_priority_puts_a_chosen_company_first() -> None:
    from saleha.core.platform.free_tier import FREE_PRIORITY, priority_order

    assert priority_order() == FREE_PRIORITY

    with mock.patch.dict(os.environ, {"SALEHA_FREE_PRIORITY": "gemini,groq"}):
        order = priority_order()
    assert order[:2] == ("gemini", "groq")
    # A provider left out keeps its place after the chosen ones; none is dropped.
    assert set(order) == set(FREE_PRIORITY)

    with mock.patch.dict(os.environ, {"SALEHA_FREE_PRIORITY": "gemini,mystery"}):
        # An unknown name is ignored, not treated as a provider.
        assert priority_order() == ("gemini", "groq", "openrouter", "openai", "deepseek")


def test_the_router_follows_the_agent_priority_order(tmp_path: Path) -> None:
    now = [1000.0]
    groq = _Endpoint("cloud_groq", GROQ_MODEL, [_ok("groq", "groq answer")])
    gemini = _Endpoint("cloud_gemini", GEMINI_MODEL, [_ok()])
    router = free_router(_ledger(tmp_path, lambda: now[0]))
    router._provider_source = lambda: [groq, gemini]

    with mock.patch.dict(os.environ, {"SALEHA_FREE_PRIORITY": "gemini,groq"}):
        hops, _ = router.plan("m")

    assert [hop.key for hop in hops][0] == f"cloud_gemini/{GEMINI_MODEL}"
    # The rest keep the built-in order behind the chosen ones.
    assert [hop.key for hop in hops][1] == f"cloud_groq/{GROQ_MODEL}"


def test_a_named_free_model_that_burns_its_quota_switches_instead_of_failing(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.delenv("SALEHA_LOCAL_ONLY", raising=False)
    groq = _Endpoint("cloud_groq", GROQ_MODEL, [_ok("groq", "answered by groq")])
    gemini_free = _Endpoint("cloud_gemini", GEMINI_MODEL, [_ok()])
    chain = FallbackChainProvider(providers=[])

    with mock.patch.dict(os.environ, {"SALEHA_FREE_QUOTA_PATH": str(tmp_path / "q.json")}), \
            mock.patch("saleha.core.platform.model_provider.GeminiProvider.generate",
                       return_value=_rate_limited("gemini")), \
            mock.patch("saleha.core.platform.model_provider.cloud_fallback_providers",
                       return_value=[groq, gemini_free]):
        result = chain.generate(model="gemini:gemini-3.8-flash", prompt="hi")

    assert result.success is True
    assert result.content == "answered by groq"
    assert result.model_used == f"cloud_groq/{GROQ_MODEL}"


def test_a_named_free_model_with_a_bad_request_does_not_switch(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.delenv("SALEHA_LOCAL_ONLY", raising=False)
    groq = _Endpoint("cloud_groq", GROQ_MODEL, [_ok("groq", "answered by groq")])
    chain = FallbackChainProvider(providers=[])
    bad_request = ProviderResponse(False, "", "Gemini HTTP 400: bad request",
                                   provider_name="gemini", status_code=400)

    with mock.patch.dict(os.environ, {"SALEHA_FREE_QUOTA_PATH": str(tmp_path / "q.json")}), \
            mock.patch("saleha.core.platform.model_provider.GeminiProvider.generate",
                       return_value=bad_request), \
            mock.patch("saleha.core.platform.model_provider.cloud_fallback_providers",
                       return_value=[groq]):
        result = chain.generate(model="gemini:gemini-3.8-flash", prompt="hi")

    # The model never ran against another provider: the request itself is wrong.
    assert result.success is False
    assert "400" in result.error_message
    assert groq.calls == []


def test_only_a_provider_in_the_free_chain_qualifies_for_the_switch(tmp_path: Path) -> None:
    router = free_router(_ledger(tmp_path, lambda: 1000.0))
    router._provider_source = lambda: [_Endpoint("cloud_groq", GROQ_MODEL, [_ok()])]

    assert FallbackChainProvider._is_free_family("groq", router) is True
    assert FallbackChainProvider._is_free_family("cloud_groq", router) is True
    assert FallbackChainProvider._is_free_family("claude_code", router) is False
