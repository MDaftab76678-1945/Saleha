"""Proof for PLAN.md P2: marketplace billing hookup with Saleha Cloud server.

Contract:
- A key bought/issued through the marketplace runs a model on the server (/v1/generate).
- An invalid or over-budget key is refused with the specific reason (401/402).
- Key revocation immediately refuses subsequent requests (401).
- Usage is queryable from the server ledger.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

import saleha.server.cloud_api as cloud_api


def test_marketplace_issued_key_runs_on_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Simulate key issued by marketplace after payment
    status, issued = cloud_api.handle_key_issue(
        authorization="",
        body=json.dumps({"label": "purchase:pur_market_998", "calls_per_day": 100}),
        home=tmp_path,
    )
    assert status == 200
    token = issued["key"]
    assert token.startswith("sk-saleha-")

    # 2. Stub the backend Ollama generation
    def fake_generate(
        model: str, prompt: str, options: Optional[Dict[str, Any]],
        think: Optional[bool] = None
    ) -> Dict[str, Any]:
        return {"ok": True, "content": "Model response", "tokens": 12, "model_used": model}

    monkeypatch.setattr(cloud_api, "_ollama_generate", fake_generate)

    # 3. Call /v1/generate with the issued key
    auth_header = f"Bearer {token}"
    gen_status, gen_payload = cloud_api.handle_generate(
        auth_header,
        json.dumps({"model": "qwen3.5:4b", "prompt": "build me an app"}),
        home=tmp_path,
    )

    assert gen_status == 200
    assert gen_payload["content"] == "Model response"
    assert gen_payload["tokens_used"] == 12
    assert gen_payload["cost_usd"] == 0.0

    # 4. Usage is recorded and queryable
    digest = cloud_api.hashlib.sha256(token.encode("utf-8")).hexdigest()
    usage = cloud_api.usage_today(home=tmp_path, digest=digest)
    assert usage["calls"] == 1
    assert usage["tokens"] == 12


def test_marketplace_key_quota_enforcement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    status, issued = cloud_api.handle_key_issue(
        authorization="",
        body=json.dumps({"label": "purchase:pur_capped", "calls_per_day": 1}),
        home=tmp_path,
    )
    assert status == 200
    token = issued["key"]

    def fake_generate(
        model: str, prompt: str, options: Optional[Dict[str, Any]],
        think: Optional[bool] = None
    ) -> Dict[str, Any]:
        return {"ok": True, "content": "OK", "tokens": 5, "model_used": model}

    monkeypatch.setattr(cloud_api, "_ollama_generate", fake_generate)
    auth = f"Bearer {token}"
    body = json.dumps({"model": "qwen3.5:4b", "prompt": "hi"})

    # First call succeeds
    s1, _ = cloud_api.handle_generate(auth, body, home=tmp_path)
    assert s1 == 200

    # Second call is refused with 402 quota exhausted
    s2, p2 = cloud_api.handle_generate(auth, body, home=tmp_path)
    assert s2 == 402
    assert "daily call quota exhausted" in p2["error"]


def test_marketplace_key_revocation_refusal(tmp_path: Path) -> None:
    status, issued = cloud_api.handle_key_issue(
        authorization="",
        body=json.dumps({"label": "purchase:pur_to_revoke"}),
        home=tmp_path,
    )
    assert status == 200
    token = issued["key"]
    prefix = issued["hash_prefix"]

    # Revoke key
    revoked = cloud_api.revoke_key(prefix, home=tmp_path)
    assert revoked is True

    # Call with revoked key is refused with 401
    gen_status, gen_payload = cloud_api.handle_generate(
        f"Bearer {token}",
        json.dumps({"model": "qwen3.5:4b", "prompt": "hi"}),
        home=tmp_path,
    )
    assert gen_status == 401
    assert "key revoked" in gen_payload["error"]


def test_invalid_key_refusal(tmp_path: Path) -> None:
    gen_status, gen_payload = cloud_api.handle_generate(
        "Bearer sk-saleha-fake-nonexistent-key",
        json.dumps({"model": "qwen3.5:4b", "prompt": "hi"}),
        home=tmp_path,
    )
    assert gen_status == 401
    assert "unknown key" in gen_payload["error"]


def test_handle_key_issue_admin_auth_and_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SALEHA_CLOUD_ADMIN_KEY", "super-secret-admin")

    # Bad admin key
    s, p = cloud_api.handle_key_issue(
        authorization="Bearer wrong-key",
        body=json.dumps({"label": "test"}),
        home=tmp_path,
    )
    assert s == 401
    assert "unauthorized" in p["error"]

    # Correct admin key but bad json
    s, p = cloud_api.handle_key_issue(
        authorization="Bearer super-secret-admin",
        body="not json",
        home=tmp_path,
    )
    assert s == 400

    # Missing label
    s, p = cloud_api.handle_key_issue(
        authorization="Bearer super-secret-admin",
        body=json.dumps({"label": "   "}),
        home=tmp_path,
    )
    assert s == 400
    assert "missing 'label'" in p["error"]

    # Success with admin key
    s, p = cloud_api.handle_key_issue(
        authorization="Bearer super-secret-admin",
        body=json.dumps({"label": "order:123", "calls_per_day": 50, "tokens_per_day": 10000}),
        home=tmp_path,
    )
    assert s == 200
    assert p["label"] == "order:123"
    assert p["calls_per_day"] == 50
    assert p["tokens_per_day"] == 10000
