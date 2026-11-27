"""Tests for PLAN.md P1 Cloud Cost/Latency Pre-Call Confirmation Gate."""

from __future__ import annotations

import os
from unittest.mock import patch

from saleha.core.platform.model_provider import (
    CloudCallEstimate,
    FallbackChainProvider,
    OllamaProvider,
    ProviderResponse,
    SalehaCloudProvider,
    estimate_cloud_call,
)


def test_estimate_cloud_call_computes_positive_cost_and_latency() -> None:
    est = estimate_cloud_call("claude-code:sonnet", "Fix failing tests " * 40)
    assert isinstance(est, CloudCallEstimate)
    assert est.provider == "claude-code"
    assert est.estimated_prompt_tokens >= 100
    assert est.estimated_cost_usd > 0.0
    assert est.estimated_latency_s > 0.0


def test_cloud_confirmation_gate_refuses_before_network_when_declined() -> None:
    seen: list[CloudCallEstimate] = []

    def decline(est: CloudCallEstimate) -> bool:
        seen.append(est)
        return False

    chain = FallbackChainProvider(providers=[OllamaProvider()], confirm_cloud_fn=decline)
    with patch.dict(os.environ, {"SALEHA_CLOUD_CONFIRMED": ""}), \
            patch.object(SalehaCloudProvider, "generate") as mock_cloud:
        res = chain.generate("saleha-cloud:saleha:4b", "Build API")

    assert res.success is False
    assert "cloud call refused before dispatch" in res.error_message
    assert len(seen) == 1
    mock_cloud.assert_not_called()


def test_cloud_confirmation_gate_allows_when_confirmed_or_env_set() -> None:
    chain_ok = FallbackChainProvider(
        providers=[OllamaProvider()],
        confirm_cloud_fn=lambda _est: True,
    )
    ok_resp = ProviderResponse(True, "done", provider_name="saleha_cloud")
    with patch.dict(os.environ, {"SALEHA_CLOUD_CONFIRMED": ""}), \
            patch.object(SalehaCloudProvider, "generate", return_value=ok_resp) as mock_cloud:
        res = chain_ok.generate("saleha-cloud:saleha:4b", "Build API")
    assert res.success is True
    mock_cloud.assert_called_once()

    # Streaming path enforces identical gate when declined.
    chain_no = FallbackChainProvider(
        providers=[OllamaProvider()],
        confirm_cloud_fn=lambda _est: False,
    )
    with patch.dict(os.environ, {"SALEHA_CLOUD_CONFIRMED": ""}), \
            patch.object(SalehaCloudProvider, "stream_generate") as mock_stream:
        sres = chain_no.stream_generate("saleha-cloud:saleha:4b", "Build API", lambda _t: None)
    assert sres.success is False
    assert "refused before dispatch" in sres.error_message
    mock_stream.assert_not_called()
