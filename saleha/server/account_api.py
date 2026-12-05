"""
Accounts and settings for the Studio apps: first-run setup, sign-up, profile,
and the cloud-provider keys a server owner configures from the app.

The HTTP routing lives in web_server.py; this module holds the logic so it can
be tested without a socket.

Provider keys: the model gateway (saleha/core/platform/hybrid_gateway.py) reads
keys such as GEMINI_API_KEY from the process environment. A key saved here is
stored encrypted in the vault *and* put into this process's environment, and
on start-up every saved key the environment does not already set is loaded
back -- so a key entered in Settings is the key the engine actually uses.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from saleha.core.platform.user_store import (
    ROLE_ADMIN,
    ROLE_USER,
    Session,
    UserStore,
    UserStoreError,
)

PROVIDER_KEYS: Dict[str, Dict[str, str]] = {
    "gemini": {"env": "GEMINI_API_KEY", "label": "Google Gemini"},
    "anthropic": {"env": "ANTHROPIC_API_KEY", "label": "Anthropic Claude"},
    "openai": {"env": "OPENAI_API_KEY", "label": "OpenAI"},
    "openrouter": {"env": "OPENROUTER_API_KEY", "label": "OpenRouter"},
    "groq": {"env": "GROQ_API_KEY", "label": "Groq"},
}


def signup_open() -> bool:
    """Self sign-up is off unless the server owner turns it on."""
    return os.getenv("SALEHA_ALLOW_SIGNUP", "").strip().lower() in ("1", "true", "yes")


def setup_state(store: UserStore) -> Dict[str, Any]:
    has_users = store.has_users()
    return {
        "has_users": has_users,
        # The very first account is always allowed: it becomes the admin.
        "can_register": (not has_users) or signup_open(),
        "signup_open": signup_open(),
    }


def register(store: UserStore, username: str, password: str, display_name: str = "", email: str = "") -> Session:
    """Creates an account and signs it in.

    The first account on a server becomes its admin. After that, sign-up works
    only when SALEHA_ALLOW_SIGNUP is set; otherwise an admin creates accounts.
    Raises PermissionError when sign-up is closed and UserStoreError for a bad
    username/password.
    """
    first = not store.has_users()
    if not first and not signup_open():
        raise PermissionError("Sign-up is closed on this server. Ask its admin for an account.")
    user = store.create_user(username, password, ROLE_ADMIN if first else ROLE_USER)
    if display_name or email:
        store.update_profile(user.username, display_name=display_name or None, email=email or None)
    return store.authenticate(username, password)


def _mask(value: str) -> str:
    return "set" if len(value) <= 8 else f"{value[:4]}…{value[-4:]}"


def providers_status(vault: Any) -> List[Dict[str, Any]]:
    """Which cloud providers have a key, and where it comes from. Never returns a key."""
    out = []
    for pid, spec in PROVIDER_KEYS.items():
        env_name = spec["env"]
        saved = vault.get_secret(env_name, allow_env_fallback=False)
        live = os.getenv(env_name) or ""
        # A key set outside Saleha (in the environment) wins over a saved one.
        source = "environment" if live and live != saved else "settings" if saved else ""
        out.append({
            "id": pid,
            "label": spec["label"],
            "env": env_name,
            "configured": bool(live or saved),
            "source": source,
            "preview": _mask(live or saved or "") if (live or saved) else "",
        })
    return out


def set_provider_key(vault: Any, provider: str, key: Optional[str]) -> Dict[str, Any]:
    """Saves (or, with an empty key, removes) a provider key and applies it now."""
    spec = PROVIDER_KEYS.get(provider)
    if not spec:
        raise ValueError(f"Unknown provider: {provider}. Known: {', '.join(PROVIDER_KEYS)}.")
    env_name = spec["env"]
    value = (key or "").strip()
    if value:
        if not vault.set_secret(env_name, value, description=f"{spec['label']} API key (set in Settings)"):
            raise OSError("The vault could not be written.")
        os.environ[env_name] = value
    else:
        vault.delete_secret(env_name)
        os.environ.pop(env_name, None)
    return next(p for p in providers_status(vault) if p["id"] == provider)


def load_provider_keys_into_env(vault: Any) -> List[str]:
    """At start-up: put saved keys into the environment unless it already sets them."""
    loaded = []
    for spec in PROVIDER_KEYS.values():
        env_name = spec["env"]
        if os.getenv(env_name):
            continue
        try:
            saved = vault.get_secret(env_name, allow_env_fallback=False)
        except Exception:
            saved = None
        if saved:
            os.environ[env_name] = saved
            loaded.append(env_name)
    return loaded


__all__ = [
    "PROVIDER_KEYS", "UserStoreError", "load_provider_keys_into_env", "providers_status",
    "register", "set_provider_key", "setup_state", "signup_open",
]
