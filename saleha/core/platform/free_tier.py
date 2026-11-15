"""Free-tier model routing: switch model the moment one free limit runs out.

Every free endpoint has its own limit, and each OpenRouter free model has its
own daily allowance on top of the provider's. Two things used to go wrong:

1. A model that answered 429 was retried on the very next call, burning the
   caller's time on a quota that had already run out.
2. A restart forgot everything, so every process hammered the same dead free
   model again.

This module keeps a small persisted ledger of which endpoint+model returned
429/402/401/404 and until when, so the next call skips it immediately and goes
to the next free model -- across companies (Groq -> OpenRouter free -> Gemini
free -> the user's own keys), not just inside one provider.

Deliberate limits, so nothing here reports more than it knows:

- A cooldown is written only from a real failure response or its HTTP status.
  An unclassified error switches model for this call but blocks nothing.
- A model that was never tried is reported as untried, never as available.
- When every free model is cooling, the router fails with the next time one
  becomes available. It never returns an answer it did not get.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from saleha.core.platform.model_provider import ModelProvider, ProviderResponse
from saleha.core.platform.path_utils import get_saleha_home

QUOTA_PATH_ENV = "SALEHA_FREE_QUOTA_PATH"
DEFAULT_QUOTA_PATH = str(get_saleha_home() / "free_quota.json")

# Free allowances first; a provider whose key bills per token comes after the
# free tiers, so the same key list spends nothing until the free ones are hot.
FREE_PRIORITY: Tuple[str, ...] = ("groq", "openrouter", "gemini", "openai", "deepseek")
PRIORITY_ENV = "SALEHA_FREE_PRIORITY"


def priority_order() -> Tuple[str, ...]:
    """The user's order when they set one, then the built-in order.

    `SALEHA_FREE_PRIORITY=gemini,groq` puts Gemini's free tier first. Unknown
    names are ignored rather than silently disabling a provider.
    """
    raw = os.environ.get(PRIORITY_ENV, "").strip()
    if not raw:
        return FREE_PRIORITY
    chosen = tuple(part.strip() for part in raw.split(",") if part.strip())
    known = tuple(name for name in chosen if name in FREE_PRIORITY)
    return known + tuple(name for name in FREE_PRIORITY if name not in known)


# Extra free models per provider, tried in order after the configured primary.
# These are the free-tier ids the providers publish; an override in
# ~/.saleha/cloud.json still wins for the primary slot.
FREE_MODEL_CANDIDATES: Dict[str, Tuple[str, ...]] = {
    "cloud_groq": ("llama-3.1-8b-instant",),
    "cloud_openrouter": (
        "deepseek/deepseek-r1:free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "mistralai/mistral-7b-instruct:free",
    ),
    "cloud_gemini": (),
    "cloud_openai": (),
    "cloud_deepseek": (),
}

_MIN_COOLDOWN = 5.0
_MAX_COOLDOWN = 6 * 3600.0


@dataclass(frozen=True)
class QuotaBlock:
    key: str
    until: float
    reason: str
    status: Optional[int]

    def remaining(self, now: Optional[float] = None) -> float:
        return max(0.0, self.until - (time.time() if now is None else now))


def quota_path(path: Optional[Path | str] = None) -> Path:
    """Where the ledger lives. The env var exists so tests never touch $HOME."""
    override = os.environ.get(QUOTA_PATH_ENV, "").strip()
    if path is not None:
        return Path(path)
    if override:
        return Path(override)
    return Path(DEFAULT_QUOTA_PATH)


class QuotaLedger:
    """Persisted cooldowns per endpoint+model. Survives a restart on purpose."""

    def __init__(self, path: Optional[Path | str] = None,
                 now: Optional[Callable[[], float]] = None):
        self.path = quota_path(path)
        self._now = now or time.time
        self._last_write_error = ""

    # -- reading ---------------------------------------------------------

    def _load(self) -> Dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return {}
        entries = data.get("blocks") if isinstance(data, dict) else None
        return entries if isinstance(entries, dict) else {}

    def _write(self, blocks: Dict[str, Any]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "blocks": blocks}, fh, indent=2)
            os.replace(tmp, self.path)
        except OSError as exc:
            # Not fatal for the call, but must not be silent: a ledger that
            # cannot be written is a cooldown that will not be remembered.
            message = f"[free-tier] could not write {self.path}: {exc}"
            if message != self._last_write_error:
                print(message, file=sys.stderr)
                self._last_write_error = message

    def blocked(self, key: str) -> Optional[QuotaBlock]:
        entry = self._load().get(key)
        if not isinstance(entry, dict):
            return None
        try:
            until = float(entry.get("until", 0.0))
        except (TypeError, ValueError):
            return None
        if until <= self._now():
            return None
        status = entry.get("status")
        return QuotaBlock(
            key=key,
            until=until,
            reason=str(entry.get("reason", "") or "cooling down"),
            status=status if isinstance(status, int) else None,
        )

    def snapshot(self) -> Dict[str, Dict[str, Any]]:
        """Every recorded entry, expired ones included, with `active` set."""
        now = self._now()
        out: Dict[str, Dict[str, Any]] = {}
        for key, entry in self._load().items():
            if not isinstance(entry, dict):
                continue
            try:
                until = float(entry.get("until", 0.0))
            except (TypeError, ValueError):
                continue
            out[key] = {
                "until": until,
                "remaining_seconds": max(0.0, until - now),
                "active": until > now,
                "reason": str(entry.get("reason", "")),
                "status": entry.get("status"),
                "attempts": int(entry.get("attempts", 0) or 0),
            }
        return out

    def next_available(self) -> Optional[float]:
        """The earliest timestamp at which some blocked key unblocks."""
        active = [item["until"] for item in self.snapshot().values() if item["active"]]
        return min(active) if active else None

    # -- writing ---------------------------------------------------------

    def block(self, key: str, seconds: float, reason: str,
              status: Optional[int] = None) -> QuotaBlock:
        if not key:
            raise ValueError("a quota key is required")
        seconds = min(max(float(seconds), _MIN_COOLDOWN), _MAX_COOLDOWN)
        now = self._now()
        blocks = self._load()
        raw_prev = blocks.get(key)
        previous: Dict[str, Any] = raw_prev if isinstance(raw_prev, dict) else {}
        attempts = int(previous.get("attempts", 0) or 0) + 1
        blocks[key] = {
            "until": now + seconds,
            "blocked_at": now,
            "reason": reason,
            "status": status,
            "attempts": attempts,
        }
        self._write(blocks)
        return QuotaBlock(key=key, until=now + seconds, reason=reason, status=status)

    def clear(self, key: str) -> bool:
        blocks = self._load()
        if key not in blocks:
            return False
        del blocks[key]
        self._write(blocks)
        return True

    def clear_all(self, prefix: str = "") -> int:
        blocks = self._load()
        doomed = [key for key in blocks if key.startswith(prefix)]
        if not doomed:
            return 0
        for key in doomed:
            del blocks[key]
        self._write(blocks)
        return len(doomed)

    def record_failure(self, key: str, response: ProviderResponse) -> Optional[QuotaBlock]:
        """Write a cooldown for a measured failure. None when it is not a quota."""
        seconds, reason = classify_failure(response)
        if seconds <= 0:
            return None
        return self.block(key, seconds, reason, status=getattr(response, "status_code", None))


_HTTP_IN_MESSAGE = re.compile(r"\b(401|402|403|404|408|429|500|502|503|504)\b")
_DAILY_HINTS = ("per day", "daily", "per-day", "today's quota", "exceeded your current quota")


def _status_of(response: ProviderResponse) -> Optional[int]:
    status = getattr(response, "status_code", None)
    if isinstance(status, int):
        return status
    match = _HTTP_IN_MESSAGE.search(getattr(response, "error_message", "") or "")
    return int(match.group(1)) if match else None


def classify_failure(response: ProviderResponse) -> Tuple[float, str]:
    """(cooldown seconds, why). Zero means "switch this call, block nothing".

    A 429 gets the server's Retry-After when it sent one, otherwise a minute;
    a message that says the quota is daily gets hours, because one minute of
    waiting cannot bring a day's allowance back.
    """
    status = _status_of(response)
    message = (getattr(response, "error_message", "") or "").lower()
    retry_after = getattr(response, "retry_after", None)
    if status == 429:
        if isinstance(retry_after, (int, float)) and retry_after > 0:
            return float(retry_after), "rate limited (429, Retry-After)"
        if any(hint in message for hint in _DAILY_HINTS):
            return 6 * 3600.0, "daily free quota exhausted (429)"
        return 60.0, "rate limited (429)"
    if status == 402:
        return 3600.0, "quota/payment required (402)"
    if status in (401, 403):
        return 3600.0, f"key rejected (HTTP {status})"
    if status == 404:
        return 900.0, "model or endpoint not found (404)"
    if status in (408, 500, 502, 503, 504):
        return 30.0, f"provider error (HTTP {status})"
    return 0.0, "unclassified failure (no cooldown written)"


def endpoint_key(provider_name: str, model: str) -> str:
    return f"{provider_name or 'cloud'}/{model or 'default'}"


def models_for(provider: Any, requested_model: str) -> List[str]:
    """The primary model, then that provider's extra free models (no repeats)."""
    primary = (getattr(provider, "default_model", "") or requested_model or "").strip()
    name = getattr(provider, "provider_name", "")
    extra = FREE_MODEL_CANDIDATES.get(name, ())
    ordered = ([primary] if primary else []) + [m for m in extra if m and m != primary]
    return ordered or [requested_model or "default"]


@dataclass(frozen=True)
class RouteHop:
    key: str
    provider: Any
    model: str


def _family(provider_name: str) -> str:
    return provider_name[len("cloud_"):] if provider_name.startswith("cloud_") else provider_name


def _priority(provider_name: str) -> int:
    family = _family(provider_name)
    order = priority_order()
    try:
        return order.index(family)
    except ValueError:
        return len(order)


def _cloud_providers() -> List[Any]:
    # Imported here (not at module load) so today's keys and settings are read
    # on every call, and so a test that patches the function is honoured.
    from saleha.core.platform.model_provider import cloud_fallback_providers

    return list(cloud_fallback_providers())


def _stream_one(p: Any, model: str, prompt: str, callback: Callable[[str], None],
                options: Optional[dict],
                on_thinking: Optional[Callable[[str], None]]) -> ProviderResponse:
    try:
        import inspect

        if on_thinking is not None and "on_thinking" in inspect.signature(p.stream_generate).parameters:
            return p.stream_generate(model=model, prompt=prompt, callback=callback,
                                     options=options, on_thinking=on_thinking)
    except (TypeError, ValueError):
        pass
    return p.stream_generate(model=model, prompt=prompt, callback=callback, options=options)


class FreeTierRouter(ModelProvider):
    """One provider that walks the free models in priority order, skipping hot quotas."""

    provider_name = "free_tier_router"

    def __init__(self, provider_source: Optional[Callable[[], List[Any]]] = None,
                 ledger: Optional[QuotaLedger] = None,
                 now: Optional[Callable[[], float]] = None):
        self._provider_source = provider_source or _cloud_providers
        self.ledger = ledger or QuotaLedger(now=now)
        self._now = now or time.time

    def has_providers(self) -> bool:
        try:
            return bool(self._provider_source())
        except Exception:
            return False

    def provider_names(self) -> List[str]:
        """Configured endpoint names, e.g. ['cloud_groq', 'cloud_gemini']."""
        try:
            return [getattr(p, "provider_name", "cloud") for p in self._provider_source()]
        except Exception:
            return []

    def plan(self, requested_model: str) -> Tuple[List[RouteHop], List[str]]:
        """(hops to try now, human-readable reasons the others were skipped)."""
        hops: List[RouteHop] = []
        skipped: List[str] = []
        now = self._now()
        for provider in self._provider_source():
            name = getattr(provider, "provider_name", "cloud")
            for model in models_for(provider, requested_model):
                key = endpoint_key(name, model)
                block = self.ledger.blocked(key)
                if block is not None:
                    until = time.strftime("%H:%M:%S", time.localtime(block.until))
                    skipped.append(
                        f"{key}: skipped, cooling until {until} ({block.reason})"
                    )
                    continue
                hops.append(RouteHop(key=key, provider=provider, model=model))
        hops.sort(key=lambda hop: _priority(getattr(hop.provider, "provider_name", "")))
        return hops, skipped

    def status(self, requested_model: str = "") -> Dict[str, Any]:
        """What `saleha free status` prints: configured models and their state."""
        hops, skipped = self.plan(requested_model)
        available = [hop.key for hop in hops]
        snapshot = self.ledger.snapshot()
        rows: List[Dict[str, Any]] = []
        for provider in self._provider_source():
            name = getattr(provider, "provider_name", "cloud")
            for model in models_for(provider, requested_model):
                key = endpoint_key(name, model)
                entry = snapshot.get(key) or {}
                rows.append({
                    "endpoint": name,
                    "model": model,
                    "key": key,
                    "cooling": bool(entry.get("active")),
                    "until": entry.get("until"),
                    "reason": entry.get("reason", ""),
                    "last_status": entry.get("status"),
                    "attempts": entry.get("attempts", 0),
                })
        return {
            "available": available,
            "skipped": skipped,
            "models": rows,
            "next_available": self.ledger.next_available(),
            "local_only": os.environ.get("SALEHA_LOCAL_ONLY") == "1",
        }

    def generate(self, model: str, prompt: str, options: Optional[dict] = None,
                 response_format: Optional[dict] = None,
                 disable_reasoning: bool = False) -> ProviderResponse:
        hops, skipped = self.plan(model)
        errors: List[str] = list(skipped)
        if not hops and not skipped:
            return ProviderResponse(
                False, "",
                "no free-tier endpoint is configured (set GROQ_API_KEY, "
                "OPENROUTER_API_KEY or GEMINI_API_KEY, or save a key in Settings)",
                provider_name=self.provider_name,
            )
        for hop in hops:
            if not hop.provider.is_available():
                errors.append(f"{hop.key}: skipped, not available")
                continue
            try:
                res = hop.provider.generate(
                    model=hop.model, prompt=prompt, options=options,
                    response_format=response_format, disable_reasoning=disable_reasoning,
                )
            except TypeError:
                res = hop.provider.generate(model=hop.model, prompt=prompt, options=options)
            if res.success:
                self.ledger.clear(hop.key)
                res.model_used = endpoint_key(
                    getattr(hop.provider, "provider_name", res.provider_name or "cloud"),
                    hop.model,
                )
                return res
            block = self.ledger.record_failure(hop.key, res)
            suffix = ""
            if block is not None:
                suffix = f" [cooling {int(block.remaining(self._now()))}s]"
            errors.append(f"{hop.key}: {res.error_message}{suffix}")
        return ProviderResponse(
            False, "",
            "free-tier router failed: " + " | ".join(errors) + self._next_note(),
            provider_name=self.provider_name,
        )

    def stream_generate(self, model: str, prompt: str, callback: Callable[[str], None],
                        options: Optional[dict] = None,
                        on_thinking: Optional[Callable[[str], None]] = None) -> ProviderResponse:
        hops, skipped = self.plan(model)
        errors: List[str] = list(skipped)
        for hop in hops:
            if not hop.provider.is_available():
                errors.append(f"{hop.key}: skipped, not available")
                continue
            res = _stream_one(hop.provider, hop.model, prompt, callback, options, on_thinking)
            if res.success:
                self.ledger.clear(hop.key)
                res.model_used = endpoint_key(
                    getattr(hop.provider, "provider_name", res.provider_name or "cloud"),
                    hop.model,
                )
                return res
            block = self.ledger.record_failure(hop.key, res)
            suffix = f" [cooling {int(block.remaining(self._now()))}s]" if block else ""
            errors.append(f"{hop.key}: {res.error_message}{suffix}")
        return ProviderResponse(
            False, "",
            "free-tier router failed: " + " | ".join(errors) + self._next_note(),
            provider_name=self.provider_name,
        )

    def is_available(self) -> bool:
        hops, _ = self.plan("")
        return bool(hops)

    def _next_note(self) -> str:
        until = self.ledger.next_available()
        if until is None:
            return ""
        stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(until))
        return f" | next free model available at {stamp}"


def free_router(ledger: Optional[QuotaLedger] = None) -> FreeTierRouter:
    """A router over today's cloud keys, free tiers first."""
    return FreeTierRouter(ledger=ledger)
