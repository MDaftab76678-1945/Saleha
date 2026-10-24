"""Saleha Cloud server: subscription keys, per-key quotas, POST /v1/generate.

Client contract (fixed by SalehaCloudProvider in
saleha/core/platform/model_provider.py):

    POST /v1/generate
    Authorization: Bearer <key>
    {"model": "...", "prompt": "...", "options": {...}}
    -> 200 {"content", "model_used", "tokens_used", "cost_usd"}
    -> 400 bad body, or a model outside the server's allowlist
    -> 401 unknown or revoked key
    -> 402 call or token quota exhausted for the current UTC day
    -> 502 the local model backend failed (real reason included)

Keys live in ``~/.saleha/cloud_keys.json`` as sha256 hashes; the
plaintext key is shown once at issue time and never stored. Usage is
appended to ``~/.saleha/cloud_usage.jsonl`` and the daily quotas
(calls/day, tokens/day) are counted from that ledger. ``cost_usd`` is
0.0 by design: Saleha Cloud bills a subscription, and inventing a
per-token dollar price would be a fabricated number.

The allowed model pool is ``SALEHA_CLOUD_MODELS`` (comma-separated,
default ``qwen3.5:4b,qwen2.5-coder:3b``) -- whatever this machine
actually serves through Ollama.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from saleha.core.platform.ollama_endpoint import ollama_base_url
from saleha.core.platform.path_utils import get_saleha_home

KEY_PREFIX = "sk-saleha-"
DEFAULT_CALLS_PER_DAY = 500
DEFAULT_TOKENS_PER_DAY = 2_000_000
DEFAULT_BACKEND_TIMEOUT = int(os.environ.get("SALEHA_CLOUD_BACKEND_TIMEOUT", "600"))

_STORE_LOCK = threading.Lock()


def _paths(home: Optional[Path] = None) -> Tuple[Path, Path]:
    base = Path(home) if home is not None else get_saleha_home()
    return base / "cloud_keys.json", base / "cloud_usage.jsonl"


def _load_keys(path: Path) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {"keys": {}}
    if not isinstance(data, dict) or not isinstance(data.get("keys"), dict):
        return {"keys": {}}
    return data


def _save_keys(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


def issue_key(label: str, calls_per_day: Optional[int] = None,
              tokens_per_day: Optional[int] = None,
              home: Optional[Path] = None) -> Dict[str, Any]:
    """Issue a new subscription key. The plaintext is in the result and
    nowhere else -- the store keeps only its sha256."""
    keys_path, _ = _paths(home)
    token = KEY_PREFIX + secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    record: Dict[str, Any] = {
        "label": label.strip() or "unlabeled",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "calls_per_day": int(calls_per_day or DEFAULT_CALLS_PER_DAY),
        "tokens_per_day": int(tokens_per_day or DEFAULT_TOKENS_PER_DAY),
        "revoked": False,
    }
    with _STORE_LOCK:
        data = _load_keys(keys_path)
        data["keys"][digest] = record
        _save_keys(keys_path, data)
    return {"key": token, "hash_prefix": digest[:12], **record}


def list_keys(home: Optional[Path] = None) -> List[Dict[str, Any]]:
    keys_path, _ = _paths(home)
    with _STORE_LOCK:
        data = _load_keys(keys_path)
    return [
        {"hash_prefix": digest[:12], **{k: v for k, v in record.items()}}
        for digest, record in sorted(data["keys"].items(),
                                     key=lambda item: item[1].get("created_at", ""))
        if isinstance(record, dict)
    ]


def revoke_key(prefix: str, home: Optional[Path] = None) -> bool:
    """Revoke by hash prefix (>= 8 chars). True when a live key was found."""
    keys_path, _ = _paths(home)
    if len(prefix) < 8:
        return False
    with _STORE_LOCK:
        data = _load_keys(keys_path)
        hit = None
        for digest, record in data["keys"].items():
            if digest.startswith(prefix) and isinstance(record, dict) and not record.get("revoked"):
                hit = digest
                break
        if hit is None:
            return False
        data["keys"][hit]["revoked"] = True
        data["keys"][hit]["revoked_at"] = datetime.now(timezone.utc).isoformat()
        _save_keys(keys_path, data)
    return True


def find_key(token: str, home: Optional[Path] = None) -> Tuple[Optional[Dict[str, Any]], str]:
    """(record, "ok") for a live key; (None, "unknown"/"revoked") otherwise."""
    keys_path, _ = _paths(home)
    digest = hashlib.sha256((token or "").encode("utf-8")).hexdigest()
    with _STORE_LOCK:
        data = _load_keys(keys_path)
    record = data["keys"].get(digest)
    if not isinstance(record, dict):
        return None, "unknown"
    if record.get("revoked"):
        return None, "revoked"
    return record, "ok"


def _usage_rows(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        pass
    return rows


def usage_today(home: Optional[Path] = None,
                digest: Optional[str] = None) -> Dict[str, int]:
    """Today's (UTC) totals from the ledger, optionally for one key hash."""
    _, usage_path = _paths(home)
    today = datetime.now(timezone.utc).date().isoformat()
    calls = 0
    tokens = 0
    with _STORE_LOCK:
        rows = _usage_rows(usage_path)
    for row in rows:
        if row.get("day") != today:
            continue
        if digest is not None and row.get("key") != digest:
            continue
        calls += int(row.get("calls") or 0)
        tokens += int(row.get("tokens") or 0)
    return {"calls": calls, "tokens": tokens}


def record_usage(digest: str, model: str, tokens: int,
                 home: Optional[Path] = None) -> None:
    _, usage_path = _paths(home)
    row = {"ts": time.time(), "day": datetime.now(timezone.utc).date().isoformat(),
           "key": digest, "model": model, "calls": 1, "tokens": int(tokens)}
    with _STORE_LOCK:
        usage_path.parent.mkdir(parents=True, exist_ok=True)
        with open(usage_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")


def allowed_models() -> List[str]:
    raw = os.environ.get("SALEHA_CLOUD_MODELS", "qwen3.5:4b,qwen2.5-coder:3b")
    return [m.strip() for m in raw.split(",") if m.strip()]


def _ollama_generate(model: str, prompt: str, options: Optional[Dict[str, Any]],
                     think: Optional[bool] = None) -> Dict[str, Any]:
    """One call to this machine's Ollama. Returns ok/content/tokens/error."""
    url = f"{ollama_base_url()}/api/generate"
    body: Dict[str, Any] = {"model": model, "prompt": prompt, "stream": False}
    if options:
        body["options"] = options
    if think is not None:
        # Ollama top-level think flag (qwen3 family); forwarded from the
        # client so a thinking model does not blow the request budget.
        body["think"] = think
    try:
        resp = requests.post(url, json=body, timeout=DEFAULT_BACKEND_TIMEOUT)
    except requests.RequestException as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if resp.status_code != 200:
        detail = (resp.text or "")[:300]
        return {"ok": False, "error": f"Ollama HTTP {resp.status_code}: {detail}"}
    try:
        data = resp.json()
    except ValueError:
        return {"ok": False, "error": "Ollama returned a non-JSON body"}
    content = str(data.get("response") or "")
    if not content.strip():
        return {"ok": False, "error": "Ollama returned empty content"}
    return {"ok": True, "content": content,
            "tokens": int(data.get("eval_count") or 0),
            "model_used": str(data.get("model") or model)}


def handle_generate(authorization: str, body: str,
                    home: Optional[Path] = None) -> Tuple[int, Dict[str, Any]]:
    """The /v1/generate handler as (status, payload) -- no HTTP objects,
    so the logic is testable without a server."""
    token = (authorization or "").strip()
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        return 401, {"error": "missing Bearer key (Authorization: Bearer <saleha key>)"}
    record, reason = find_key(token, home=home)
    if record is None:
        if reason == "revoked":
            return 401, {"error": "key revoked"}
        return 401, {"error": "unknown key"}
    try:
        data = json.loads(body) if body else {}
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return 400, {"error": "request body is not a JSON object"}
    prompt = str(data.get("prompt") or "")
    if not prompt.strip():
        return 400, {"error": "missing 'prompt'"}
    model = str(data.get("model") or "").strip()
    pool = allowed_models()
    if model not in pool:
        return 400, {"error": f"unknown model '{model}' (allowed: {', '.join(pool)})"}
    options = data.get("options") if isinstance(data.get("options"), dict) else None
    think = data.get("think")
    think_flag = think if isinstance(think, bool) else None
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    used = usage_today(home=home, digest=digest)
    if used["calls"] >= int(record.get("calls_per_day") or 0):
        return 402, {"error": (f"daily call quota exhausted "
                               f"({used['calls']}/{record['calls_per_day']} calls today)")}
    if used["tokens"] >= int(record.get("tokens_per_day") or 0):
        return 402, {"error": (f"daily token quota exhausted "
                               f"({used['tokens']}/{record['tokens_per_day']} tokens today)")}
    run = _ollama_generate(model, prompt, options, think=think_flag)
    if not run.get("ok"):
        return 502, {"error": f"model backend failed: {run.get('error', 'unknown error')}"}
    tokens = int(run.get("tokens") or 0)
    record_usage(digest, model, tokens, home=home)
    return 200, {"content": run["content"], "model_used": run.get("model_used") or model,
                 "tokens_used": tokens, "cost_usd": 0.0}


def handle_key_issue(authorization: str, body: str,
                     home: Optional[Path] = None) -> Tuple[int, Dict[str, Any]]:
    """Handler for issuing keys via HTTP: POST /v1/cloud/keys/issue.
    Guarded by SALEHA_CLOUD_ADMIN_KEY if configured in the environment."""
    expected_admin = os.environ.get("SALEHA_CLOUD_ADMIN_KEY", "").strip()
    if expected_admin:
        token = (authorization or "").strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        if token != expected_admin:
            return 401, {"error": "unauthorized: invalid admin key"}
    try:
        data = json.loads(body) if body else {}
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return 400, {"error": "request body is not a JSON object"}
    label = str(data.get("label") or "").strip()
    if not label:
        return 400, {"error": "missing 'label'"}
    calls_per_day = data.get("calls_per_day")
    tokens_per_day = data.get("tokens_per_day")
    calls = int(calls_per_day) if calls_per_day is not None else None
    tokens = int(tokens_per_day) if tokens_per_day is not None else None
    record = issue_key(label=label, calls_per_day=calls,
                       tokens_per_day=tokens, home=home)
    return 200, record
