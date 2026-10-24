"""Tests for the Saleha Cloud server API: key store, quotas, /v1/generate.

These pin the client contract in saleha/core/platform/model_provider.py
and the server module saleha/server/cloud_api.py. The upstream Ollama
call is stubbed (patched _ollama_generate or requests.post) so no
network or real model is required.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

import saleha.server.cloud_api as cloud_api


def _issue(tmp_path: Path, label: str = "test-key", **kw: Any) -> Dict[str, Any]:
    return cloud_api.issue_key(label=label, home=tmp_path, **kw)


def test_issue_and_find_key(tmp_path: Path) -> None:
    issued = _issue(tmp_path)
    plaintext = issued["key"]
    assert plaintext.startswith(cloud_api.KEY_PREFIX)

    record, reason = cloud_api.find_key(plaintext, home=tmp_path)
    assert reason == "ok"
    assert record is not None
    assert record["label"] == "test-key"


def test_plaintext_not_stored_on_disk(tmp_path: Path) -> None:
    issued = _issue(tmp_path)
    keys_path, _ = cloud_api._paths(tmp_path)
    assert keys_path.exists()
    raw = keys_path.read_text(encoding="utf-8")
    assert issued["key"] not in raw


def test_unknown_and_revoked_key(tmp_path: Path) -> None:
    assert cloud_api.find_key("sk-saleha-NOPE", home=tmp_path)[1] == "unknown"

    issued = _issue(tmp_path)
    assert cloud_api.revoke_key(issued["hash_prefix"], home=tmp_path) is True
    record, reason = cloud_api.find_key(issued["key"], home=tmp_path)
    assert record is None
    assert reason == "revoked"


def test_list_keys_masks_plaintext(tmp_path: Path) -> None:
    issued = _issue(tmp_path, label="alice@example")
    listed = cloud_api.list_keys(home=tmp_path)
    assert len(listed) == 1
    entry = listed[0]
    assert "key" not in entry
    assert entry["hash_prefix"] == issued["hash_prefix"]
    assert entry["label"] == "alice@example"


def test_handle_generate_missing_or_bad_key(tmp_path: Path) -> None:
    status, payload = cloud_api.handle_generate(
        "", json.dumps({"model": "x", "prompt": "hi"}), home=tmp_path)
    assert status == 401

    status, payload = cloud_api.handle_generate(
        "Bearer sk-saleha-NOPE", json.dumps({"model": "x", "prompt": "hi"}), home=tmp_path)
    assert status == 401
    assert "unknown" in payload["error"]


def test_handle_generate_bad_body_and_model(tmp_path: Path) -> None:
    issued = _issue(tmp_path)
    auth = f"Bearer {issued['key']}"

    status, _ = cloud_api.handle_generate(auth, "not json at all", home=tmp_path)
    assert status == 400

    status, payload = cloud_api.handle_generate(
        auth, json.dumps({"model": "nope", "prompt": "hi"}), home=tmp_path)
    assert status == 400
    assert "unknown model" in payload["error"]


def test_handle_generate_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    issued = _issue(tmp_path)
    auth = f"Bearer {issued['key']}"

    def fake_generate(model: str, prompt: str, options: Optional[Dict[str, Any]],
                      think: Optional[bool] = None) -> Dict[str, Any]:
        return {"ok": True, "content": "OK", "tokens": 7, "model_used": model}

    monkeypatch.setattr(cloud_api, "_ollama_generate", fake_generate)
    status, payload = cloud_api.handle_generate(
        auth, json.dumps({"model": "qwen3.5:4b", "prompt": "hi"}), home=tmp_path)

    assert status == 200
    assert payload["content"] == "OK"
    assert payload["model_used"] == "qwen3.5:4b"
    assert payload["tokens_used"] == 7
    assert payload["cost_usd"] == 0.0

    used = cloud_api.usage_today(home=tmp_path)
    assert used["calls"] == 1
    assert used["tokens"] == 7


def test_handle_generate_502_on_backend_failure(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    issued = _issue(tmp_path)
    auth = f"Bearer {issued['key']}"

    def fake_generate(model: str, prompt: str, options: Optional[Dict[str, Any]],
                      think: Optional[bool] = None) -> Dict[str, Any]:
        return {"ok": False, "error": "Connection refused"}

    monkeypatch.setattr(cloud_api, "_ollama_generate", fake_generate)
    status, payload = cloud_api.handle_generate(
        auth, json.dumps({"model": "qwen3.5:4b", "prompt": "hi"}), home=tmp_path)

    assert status == 502
    assert "Connection refused" in payload["error"]


def test_handle_generate_402_when_call_quota_exhausted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    issued = _issue(tmp_path, calls_per_day=2)
    auth = f"Bearer {issued['key']}"

    def fake_generate(model: str, prompt: str, options: Optional[Dict[str, Any]],
                      think: Optional[bool] = None) -> Dict[str, Any]:
        return {"ok": True, "content": "OK", "tokens": 1, "model_used": model}

    monkeypatch.setattr(cloud_api, "_ollama_generate", fake_generate)
    body = json.dumps({"model": "qwen3.5:4b", "prompt": "hi"})

    assert cloud_api.handle_generate(auth, body, home=tmp_path)[0] == 200
    assert cloud_api.handle_generate(auth, body, home=tmp_path)[0] == 200
    status, payload = cloud_api.handle_generate(auth, body, home=tmp_path)
    assert status == 402
    assert "call quota" in payload["error"]


def test_handle_generate_forwards_think_flag(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Client's think:false (disable_reasoning) must reach Ollama, or a
    thinking qwen3.5:4b blows the request budget."""
    issued = _issue(tmp_path)
    auth = f"Bearer {issued['key']}"
    seen: Dict[str, Any] = {}

    def fake_generate(model: str, prompt: str, options: Optional[Dict[str, Any]],
                      think: Optional[bool] = None) -> Dict[str, Any]:
        seen["think"] = think
        return {"ok": True, "content": "OK", "tokens": 1, "model_used": model}

    monkeypatch.setattr(cloud_api, "_ollama_generate", fake_generate)
    status, _ = cloud_api.handle_generate(
        auth, json.dumps({"model": "qwen3.5:4b", "prompt": "hi", "think": False}),
        home=tmp_path)
    assert status == 200
    assert seen["think"] is False


def test_ollama_generate_transport_error_is_honest(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import requests as _requests

    def _raise(*a: Any, **k: Any) -> None:
        raise _requests.RequestException("refused")

    monkeypatch.setattr(_requests, "post", _raise)
    result = cloud_api._ollama_generate("m", "p", None)
    assert result["ok"] is False
    assert "RequestException" in result["error"]
