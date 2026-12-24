"""Ground-truth tests verifying Saleha works without Ollama."""

from __future__ import annotations

import importlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, List

import pytest

from saleha.core.loop.minimal_coding_loop import MinimalCodingLoop
from saleha.core.platform import runtime_bootstrap as rb

_model_provider_mod = importlib.import_module("saleha.core.platform.model_provider")
FallbackChainProvider = _model_provider_mod.FallbackChainProvider


class _FakeLocalOpenAIServer:
    """Real loopback HTTP server implementing /v1/models and /v1/chat/completions."""

    def __init__(self, replies: List[str], model_id: str = "local-coder-test") -> None:
        self.replies = list(replies)
        self.model_id = model_id
        self.requests: List[dict[str, Any]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                if self.path.endswith("/models"):
                    body = json.dumps({"data": [{"id": outer.model_id}]}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", errors="replace")
                outer.requests.append(json.loads(raw))
                reply = outer.replies.pop(0) if outer.replies else '```tool_call\n{"tool": "finish", "args": {"summary": "done"}}\n```'
                body = json.dumps({
                    "choices": [{"message": {"content": reply}}],
                    "usage": {"total_tokens": 10},
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}/v1"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> "_FakeLocalOpenAIServer":
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.server.shutdown()
        self.server.server_close()


def test_discover_local_openai_servers_finds_live_only(monkeypatch: pytest.MonkeyPatch) -> None:
    with _FakeLocalOpenAIServer([]) as srv:
        monkeypatch.setenv("SALEHA_LLAMACPP_URL", srv.base_url)
        monkeypatch.setenv("SALEHA_VLLM_URL", "http://127.0.0.1:1/v1")
        monkeypatch.setenv("SALEHA_LMSTUDIO_URL", "http://127.0.0.1:2/v1")

        found = rb.discover_local_openai_servers(timeout=0.5)
        assert len(found) == 1
        assert found[0].name == "llama_cpp"
        assert found[0].models == ("local-coder-test",)


def test_minimal_coding_loop_works_without_ollama_via_local_openai(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("http_proxy", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    (tmp_path / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a - b\n", encoding="utf-8"
    )
    (tmp_path / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    verify_cmd = f"{Path(sys.executable).as_posix()} -m pytest test_calc.py -q"

    replies = [
        '```tool_call\n{"tool": "read_file", "args": {"path": "calc.py"}}\n```',
        '```tool_call\n{"tool": "patch_file", "args": {"path": "calc.py", "search": "return a - b", "replace": "return a + b"}}\n```',
        '```tool_call\n{"tool": "finish", "args": {"summary": "fixed without ollama"}}\n```',
    ]

    with _FakeLocalOpenAIServer(replies, model_id="gguf-coder") as srv:
        monkeypatch.setenv("SALEHA_OLLAMA_URL", "http://127.0.0.1:1")
        monkeypatch.setenv("SALEHA_LOCAL_ONLY", "1")
        monkeypatch.setenv("SALEHA_LLAMACPP_URL", srv.base_url)
        monkeypatch.setenv("SALEHA_VLLM_URL", "http://127.0.0.1:1/v1")
        monkeypatch.setenv("SALEHA_LMSTUDIO_URL", "http://127.0.0.1:2/v1")

        provider = rb.build_resilient_provider(auto_start_ollama=False)
        adapter = rb.ProviderLoopAdapter(provider, model="gguf-coder")
        loop = MinimalCodingLoop(adapter, tmp_path, verify_command=verify_cmd, max_steps=6)
        res = loop.run("Fix add() in calc.py")

        assert res.verified is True
        assert res.verify_exit_code == 0
        assert "return a + b" in (tmp_path / "calc.py").read_text(encoding="utf-8")
        assert len(srv.requests) == 3


def test_fallback_chain_uses_local_openai_when_ollama_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("http_proxy", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    with _FakeLocalOpenAIServer(["ok-from-llamacpp"], model_id="qwen-gguf") as srv:
        monkeypatch.setenv("SALEHA_OLLAMA_URL", "http://127.0.0.1:1")
        monkeypatch.setenv("SALEHA_LOCAL_ONLY", "1")
        monkeypatch.setenv("SALEHA_LLAMACPP_URL", srv.base_url)
        monkeypatch.setenv("SALEHA_VLLM_URL", "http://127.0.0.1:1/v1")
        monkeypatch.setenv("SALEHA_LMSTUDIO_URL", "http://127.0.0.1:2/v1")

        chain = FallbackChainProvider()
        res = chain.generate("qwen2.5-coder:3b", "say ok")

        assert res.success is True
        assert res.content == "ok-from-llamacpp"
        assert res.provider_name == "llama_cpp"
        assert res.model_used == "qwen-gguf"


def test_ensure_ollama_running_reports_honest_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SALEHA_OLLAMA_URL", "http://127.0.0.1:1")
    ok, reason = rb.ensure_ollama_running(auto_start=False)
    assert ok is False
    assert "auto_start disabled" in reason

    monkeypatch.setenv("SALEHA_NO_AUTOSTART_OLLAMA", "1")
    ok2, reason2 = rb.ensure_ollama_running(auto_start=True)
    assert ok2 is False
    assert "SALEHA_NO_AUTOSTART_OLLAMA=1" in reason2
