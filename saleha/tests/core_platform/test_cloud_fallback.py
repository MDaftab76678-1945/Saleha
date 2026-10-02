"""Cloud fallback: a key saved while running works at once, local failures fall over."""

from __future__ import annotations

import os
import unittest
from typing import Any, Callable, Dict, List, Optional
from unittest import mock

from saleha.agents.base_agent import BaseAgent
from saleha.core.platform.model_provider import (
    FallbackChainProvider,
    ModelProvider,
    ProviderResponse,
    cloud_fallback_providers,
    get_cloud_settings,
    save_cloud_settings,
)

# NOTE: never `import saleha.core.platform.model_provider as m` here: the
# package attribute `model_provider` is the default-provider *instance* and
# shadows the submodule on attribute access. `from ... import <name>` works.


class _FailLocal(ModelProvider):
    provider_name = "fail_local"

    def generate(self, model: str, prompt: str, options: Optional[dict] = None, **_: Any) -> ProviderResponse:
        return ProviderResponse(False, "", "local is down", provider_name=self.provider_name)

    def stream_generate(self, model: str, prompt: str, callback: Callable[[str], None],
                        options: Optional[dict] = None) -> ProviderResponse:
        return ProviderResponse(False, "", "local is down", provider_name=self.provider_name)

    def is_available(self) -> bool:
        return True


class _ThinkCloud(ModelProvider):
    """A cloud-style provider that supports thinking chunks."""

    provider_name = "think_cloud"
    seen: List[Dict[str, Any]]

    def __init__(self) -> None:
        self.seen = []

    def generate(self, model: str, prompt: str, options: Optional[dict] = None, **_: Any) -> ProviderResponse:
        return ProviderResponse(True, "cloud answer", provider_name=self.provider_name, model_used=model)

    def stream_generate(self, model: str, prompt: str, callback: Callable[[str], None],
                        options: Optional[dict] = None,
                        on_thinking: Optional[Callable[[str], None]] = None) -> ProviderResponse:
        self.seen.append({"model": model, "thinking": on_thinking is not None})
        if on_thinking is not None:
            on_thinking("hmm")
        callback("cloud answer")
        return ProviderResponse(True, "cloud answer", provider_name=self.provider_name, model_used=model)

    def is_available(self) -> bool:
        return True


def _cloud_ok(model: str, prompt: str, **_: Any) -> ProviderResponse:
    return ProviderResponse(True, f"cloud says hi ({model})", provider_name="cloud_groq", model_used=model)


class CloudFallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for var in ("GROQ_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY",
                    "GEMINI_API_KEY", "SALEHA_LOCAL_ONLY", "GROQ_MODEL", "SALEHA_GEMINI_MODEL"):
            os.environ.pop(var, None)

    def tearDown(self) -> None:
        self.env.stop()

    def test_no_keys_no_cloud(self) -> None:
        chain = FallbackChainProvider(providers=[_FailLocal()])
        res = chain.generate(model="m", prompt="p")
        self.assertFalse(res.success)
        self.assertIn("fail_local", res.error_message)
        self.assertNotIn("cloud_", res.error_message)

    def test_key_saved_after_build_still_falls_back(self) -> None:
        # The stale-key regression: the chain is built BEFORE the key exists.
        chain = FallbackChainProvider(providers=[_FailLocal()])
        os.environ["GROQ_API_KEY"] = "gsk-test"
        with mock.patch("saleha.core.platform.model_provider.OpenAICompatibleProvider.generate",
                         side_effect=_cloud_ok) as gen:
            res = chain.generate(model="qwen2.5-coder:3b", prompt="hi")
        self.assertTrue(res.success)
        self.assertEqual(res.model_used, "cloud_groq/llama-3.3-70b-versatile")
        # The cloud got its own model, never the local name.
        self.assertEqual(gen.call_args[1]["model"], "llama-3.3-70b-versatile")

    def test_stream_falls_back_and_forwards_thinking(self) -> None:
        chain = FallbackChainProvider(providers=[_FailLocal()])
        think_cloud = _ThinkCloud()
        tokens: List[str] = []
        thinking: List[str] = []
        with mock.patch("saleha.core.platform.model_provider.cloud_fallback_providers",
                         return_value=[think_cloud]):
            res = chain.stream_generate(model="m", prompt="p", callback=tokens.append,
                                        on_thinking=thinking.append)
        self.assertTrue(res.success)
        self.assertEqual(("".join(tokens), thinking), ("cloud answer", ["hmm"]))
        self.assertEqual(think_cloud.seen, [{"model": "m", "thinking": True}])

    def test_local_only_never_touches_cloud(self) -> None:
        os.environ.update({"SALEHA_LOCAL_ONLY": "1", "GROQ_API_KEY": "gsk-test"})
        chain = FallbackChainProvider(providers=[_FailLocal()])
        with mock.patch("saleha.core.platform.model_provider.OpenAICompatibleProvider.generate") as gen:
            res = chain.generate(model="m", prompt="p")
        self.assertFalse(res.success)
        gen.assert_not_called()

    def test_agent_reports_the_cloud_model(self) -> None:
        os.environ["GROQ_API_KEY"] = "gsk-test"
        agent = BaseAgent(role="t", model="qwen2.5-coder:3b",
                          provider=FallbackChainProvider(providers=[_FailLocal()]))
        with mock.patch("saleha.core.platform.model_provider.OpenAICompatibleProvider.generate",
                         side_effect=_cloud_ok):
            resp = agent.think("hi")
        self.assertTrue(resp.success)
        self.assertEqual(resp.model_used, "cloud_groq/llama-3.3-70b-versatile")

    def test_settings_roundtrip_and_validation(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = os.path.join(tmp, "cloud.json")
            self.assertEqual(get_cloud_settings(path), {"enabled": True, "models": {}})
            saved = save_cloud_settings(False, {"groq": "llama-x", "nope": "y"}, path)
            self.assertEqual(saved, {"enabled": False, "models": {"groq": "llama-x"}})
            self.assertEqual(get_cloud_settings(path), saved)

    def test_gemini_fallback_uses_free_flash(self) -> None:
        os.environ["GEMINI_API_KEY"] = "g-test"
        chain = FallbackChainProvider(providers=[_FailLocal()])
        body = {"candidates": [{"content": {"parts": [{"text": "gemini hi"}]}}],
                "usageMetadata": {"totalTokenCount": 7}}
        resp = mock.Mock(status_code=200)
        resp.json.return_value = body
        with mock.patch("requests.post", return_value=resp) as post:
            res = chain.generate(model="qwen2.5-coder:3b", prompt="hi")
        self.assertTrue(res.success)
        self.assertEqual((res.content, res.model_used), ("gemini hi", "cloud_gemini/gemini-3.8-flash"))
        self.assertIn("gemini-3.8-flash", post.call_args[0][0])
        # A key saved later still works: the provider reads it on every call.
        self.assertEqual([p.provider_name for p in cloud_fallback_providers()], ["cloud_gemini"])

    def test_gemini_model_override_from_settings(self) -> None:
        import tempfile
        os.environ["GEMINI_API_KEY"] = "g-test"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = os.path.join(tmp, "cloud.json")
            save_cloud_settings(True, {"gemini": "gemini-2.5-pro"}, path)
            with mock.patch("saleha.core.platform.model_provider.CLOUD_SETTINGS_PATH", path):
                names = [(p.provider_name, getattr(p, "default_model", ""))
                         for p in cloud_fallback_providers()]
        self.assertEqual(names, [("cloud_gemini", "gemini-2.5-pro")])

    def test_cloud_list_follows_keys_and_switch(self) -> None:
        os.environ["GROQ_API_KEY"] = "gsk-test"
        self.assertEqual([p.provider_name for p in cloud_fallback_providers()], ["cloud_groq"])
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = os.path.join(tmp, "cloud.json")
            save_cloud_settings(False, {}, path)
            with mock.patch("saleha.core.platform.model_provider.CLOUD_SETTINGS_PATH", path):
                self.assertEqual(cloud_fallback_providers(), [])


if __name__ == "__main__":
    unittest.main()
