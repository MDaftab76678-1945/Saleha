"""A2: Token-level streaming (think_stream) tests."""
import unittest
from typing import Any, Optional, cast
from unittest.mock import patch

from saleha.agents.base_agent import BaseAgent
from saleha.core.platform.model_provider import ModelProvider, ProviderResponse


class _StreamProvider:
    """Records calls; emits tokens via callback like OllamaProvider.stream_generate."""

    def __init__(self, tokens: Any=("hel", "lo ", "world")) -> None:
        self.tokens = tokens
        self.calls = []

    def stream_generate(self, model: Any, prompt: Any, callback: Optional[Any]=None, options: Optional[Any]=None) -> Any:
        self.calls.append(model)
        for t in self.tokens:
            if callback:
                callback(t)
        return ProviderResponse(success=True, content="".join(self.tokens), response_time=0.05)

    def generate(self, model: Any, prompt: Any, options: Optional[Any]=None) -> None:
        raise AssertionError("generate() must NOT be called when streaming is supported")


class _NoStreamProvider:
    def generate(self, model: Any, prompt: Any, options: Optional[Any]=None) -> Any:
        return ProviderResponse(success=True, content="plain", response_time=0.01)


class ThinkStreamTests(unittest.TestCase):
    def test_tokens_fire_and_full_response_returned(self) -> None:
        agent = BaseAgent(role="T", model="fixed-model", provider=cast(ModelProvider, _StreamProvider()))
        seen = []
        resp = agent.think_stream("hi", on_token=seen.append)

        self.assertEqual("".join(seen), "hello world")
        self.assertTrue(resp.success)
        self.assertEqual(resp.content, "hello world")
        self.assertEqual(resp.model_used, "fixed-model")

    def test_fallback_when_provider_has_no_stream(self) -> None:
        agent = BaseAgent(role="T", model="fixed-model", provider=cast(ModelProvider, _NoStreamProvider()))
        seen = []
        resp = agent.think_stream("hi", on_token=seen.append)

        self.assertEqual(seen, [])  # koi token nahi
        self.assertTrue(resp.success)
        self.assertEqual(resp.content, "plain")

    def test_router_stats_recorded_on_stream_path(self) -> None:
        provider = _StreamProvider()
        agent = BaseAgent(role="T", model="auto", provider=cast(ModelProvider, provider))
        with patch.object(agent.router, "select_model", return_value="qwen3:4b") as sel, \
             patch.object(agent.router, "record_result") as rec:
            agent.think_stream("hello task")
        sel.assert_called_once()
        rec.assert_called_once()
        args = rec.call_args[0]
        self.assertEqual(args[2], "qwen3:4b")  # model_used
        self.assertTrue(args[3] >= 0)          # response_time
        self.assertTrue(args[4])               # success

    def test_reflexion_appended_in_stream_prompt(self) -> Any:
        provider = _StreamProvider()
        captured = {}

        def spy_stream(model: Any, prompt: Any, callback: Optional[Any]=None, options: Optional[Any]=None) -> Any:
            captured["prompt"] = prompt
            return ProviderResponse(success=True, content="ok", response_time=0.01)

        provider.stream_generate = spy_stream
        agent = BaseAgent(role="T", model="m", provider=cast(ModelProvider, provider))
        agent.think_stream("fix it", previous_error_reflexion="SELF HEAL HINT")
        self.assertIn("SELF HEAL HINT", captured["prompt"])


if __name__ == "__main__":
    unittest.main()
