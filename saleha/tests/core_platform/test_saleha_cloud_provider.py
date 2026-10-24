"""SalehaCloudProvider: honest errors, key handling, routing, and stream routing."""

from __future__ import annotations

import os
import unittest
from typing import Any, Dict, List
from unittest.mock import patch

import requests

from saleha.core.platform.model_provider import (
    FallbackChainProvider,
    OllamaProvider,
    ProviderResponse,
    SalehaCloudProvider,
    cloud_provider_for,
)

_ENV = {
    "SALEHA_LOCAL_ONLY": "",
    "SALEHA_CLOUD_URL": "https://cloud.example",
    "SALEHA_API_KEY": "sk-saleha-test",
    "SALEHA_CLOUD_MODEL": "",
}


def _env(**overrides: str) -> Dict[str, str]:
    env = dict(_ENV)
    env.update(overrides)
    return env


class _Resp:
    def __init__(self, status: int, data: Any = None, text: str = "") -> None:
        self.status_code = status
        self._data = data
        self.text = text

    def json(self) -> Any:
        if self._data is None:
            raise ValueError("no JSON body")
        return self._data


class SalehaCloudProviderTests(unittest.TestCase):
    def test_success_parses_content_model_tokens_and_cost(self) -> None:
        seen: List[Any] = []

        def post(url: str, **kwargs: Any) -> _Resp:
            seen.append((url, kwargs))
            return _Resp(200, {"content": "4", "model_used": "saleha:4b",
                               "tokens_used": 7, "cost_usd": 0.001})

        provider = SalehaCloudProvider()
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post", post):
            res = provider.generate("saleha-cloud:saleha:4b", "2+2?")
        self.assertTrue(res.success, res.error_message)
        self.assertEqual(res.content, "4")
        self.assertEqual(res.model_used, "saleha:4b")
        self.assertEqual(res.tokens_used, 7)
        self.assertEqual(res.cost_usd, 0.001)
        url, kwargs = seen[0]
        self.assertEqual(url, "https://cloud.example/v1/generate")
        self.assertEqual(kwargs["json"]["model"], "saleha:4b")
        self.assertEqual(kwargs["json"]["prompt"], "2+2?")
        self.assertNotIn("sk-saleha-test", url)
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sk-saleha-test")

    def test_bare_prefix_uses_env_model_then_server_default(self) -> None:
        bodies: List[Dict[str, Any]] = []

        def post(url: str, **kwargs: Any) -> _Resp:
            bodies.append(kwargs["json"])
            return _Resp(200, {"content": "ok"})

        provider = SalehaCloudProvider()
        with patch.dict(os.environ, _env(SALEHA_CLOUD_MODEL="saleha:4b")), \
                patch("saleha.core.platform.model_provider.requests.post", post):
            provider.generate("saleha-cloud", "hi")
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post", post):
            provider.generate("saleha-cloud", "hi")
        self.assertEqual(bodies[0]["model"], "saleha:4b")
        self.assertEqual(bodies[1]["model"], "")

    def test_cloud_model_strips_the_prefix_only(self) -> None:
        self.assertEqual(SalehaCloudProvider.cloud_model("saleha-cloud:saleha:4b"), "saleha:4b")
        self.assertEqual(SalehaCloudProvider.cloud_model("saleha-cloud"), "")
        self.assertEqual(SalehaCloudProvider.cloud_model("qwen3.5:4b"), "qwen3.5:4b")

    def test_missing_env_names_the_variables(self) -> None:
        with patch.dict(os.environ, _env(SALEHA_CLOUD_URL="", SALEHA_API_KEY="")):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("SALEHA_CLOUD_URL", res.error_message)
        self.assertIn("SALEHA_API_KEY", res.error_message)
        with patch.dict(os.environ, _env(SALEHA_API_KEY="")):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("SALEHA_API_KEY", res.error_message)
        self.assertNotIn("SALEHA_CLOUD_URL", res.error_message)

    def test_local_only_refuses_before_any_request(self) -> None:
        with patch.dict(os.environ, _env(SALEHA_LOCAL_ONLY="1")), \
                patch("saleha.core.platform.model_provider.requests.post") as post:
            res = SalehaCloudProvider().generate("saleha-cloud:saleha:4b", "secret")
        self.assertFalse(res.success)
        self.assertIn("SALEHA_LOCAL_ONLY", res.error_message)
        post.assert_not_called()

    def test_rejected_key_is_reported_as_rejected(self) -> None:
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post",
                      lambda url, **kw: _Resp(401, {"error": "invalid key"})):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("rejected the key", res.error_message)
        self.assertIn("401", res.error_message)

    def test_payment_required_is_its_own_message(self) -> None:
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post",
                      lambda url, **kw: _Resp(402, {"error": "quota exhausted"})):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("payment required", res.error_message)

    def test_404_names_the_endpoint_not_a_model_failure(self) -> None:
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post",
                      lambda url, **kw: _Resp(404, text="no such route")):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("/v1/generate", res.error_message)
        self.assertIn("deployed there", res.error_message)

    def test_non_json_and_missing_content_are_failures(self) -> None:
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post",
                      lambda url, **kw: _Resp(200, None, text="<html>maintenance</html>")):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("non-JSON", res.error_message)
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post",
                      lambda url, **kw: _Resp(200, {"answer": "4"})):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("no 'content'", res.error_message)
        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post",
                      lambda url, **kw: _Resp(200, {"content": "   "})):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("empty content", res.error_message)

    def test_transport_error_is_honest(self) -> None:
        def post(url: str, **kwargs: Any) -> _Resp:
            raise requests.ConnectionError("refused")

        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post", post):
            res = SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertFalse(res.success)
        self.assertIn("ConnectionError", res.error_message)

    def test_availability_and_reason(self) -> None:
        provider = SalehaCloudProvider(base_url="https://cloud.example", api_key="k")
        with patch.dict(os.environ, _env(SALEHA_LOCAL_ONLY="")):
            self.assertTrue(provider.is_available())
        with patch.dict(os.environ, _env(SALEHA_LOCAL_ONLY="1")):
            self.assertFalse(provider.is_available())
            self.assertIn("SALEHA_LOCAL_ONLY", provider.unavailable_reason())
        empty = SalehaCloudProvider(base_url="", api_key="")
        self.assertFalse(empty.is_available())
        self.assertIn("SALEHA_CLOUD_URL", empty.unavailable_reason())

    def test_options_are_forwarded(self) -> None:
        bodies: List[Dict[str, Any]] = []

        def post(url: str, **kwargs: Any) -> _Resp:
            bodies.append(kwargs["json"])
            return _Resp(200, {"content": "ok"})

        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post", post):
            SalehaCloudProvider().generate("saleha-cloud", "hi", options={"temperature": 0.1})
        self.assertEqual(bodies[0]["options"], {"temperature": 0.1})

    def test_disable_reasoning_sends_think_false(self) -> None:
        """A thinking qwen3.5:4b answers nothing inside the budget, so the
        cloud body must carry the same top-level think:false as Ollama."""
        bodies: List[Dict[str, Any]] = []

        def post(url: str, **kwargs: Any) -> _Resp:
            bodies.append(kwargs["json"])
            return _Resp(200, {"content": "ok"})

        with patch.dict(os.environ, _env()), \
                patch("saleha.core.platform.model_provider.requests.post", post):
            SalehaCloudProvider().generate("saleha-cloud", "hi", disable_reasoning=True)
            SalehaCloudProvider().generate("saleha-cloud", "hi")
        self.assertIs(bodies[0]["think"], False)
        self.assertNotIn("think", bodies[1])


class SalehaCloudRoutingTests(unittest.TestCase):
    def test_prefix_reaches_the_provider_and_skips_the_local_chain(self) -> None:
        self.assertIsInstance(cloud_provider_for("saleha-cloud"), SalehaCloudProvider)
        self.assertIsInstance(cloud_provider_for("saleha-cloud:saleha:4b"), SalehaCloudProvider)
        self.assertIsNone(cloud_provider_for("saleha-cloudy"))  # not a prefix match
        self.assertIsNone(cloud_provider_for("qwen3.5:4b"))
        chain = FallbackChainProvider(providers=[OllamaProvider()])
        answer = ProviderResponse(True, "ok", provider_name="saleha_cloud")
        with patch.object(SalehaCloudProvider, "generate", return_value=answer) as cloud, \
                patch.object(OllamaProvider, "generate") as local:
            res = chain.generate("saleha-cloud:saleha:4b", "hi")
        self.assertEqual(res.provider_name, "saleha_cloud")
        cloud.assert_called_once()
        local.assert_not_called()

    def test_stream_generate_routes_cloud_names_too(self) -> None:
        """The stream path used to drop cloud names into Ollama's not-found."""
        chain = FallbackChainProvider(providers=[OllamaProvider()])
        answer = ProviderResponse(True, "ok", provider_name="saleha_cloud")
        chunks: List[str] = []
        with patch.object(SalehaCloudProvider, "stream_generate",
                          return_value=answer) as cloud, \
                patch.object(OllamaProvider, "stream_generate") as local:
            res = chain.stream_generate("saleha-cloud:saleha:4b", "hi", chunks.append)
        self.assertEqual(res.provider_name, "saleha_cloud")
        cloud.assert_called_once()
        local.assert_not_called()


if __name__ == "__main__":
    unittest.main()
