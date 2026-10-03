"""Accounts and settings used by the Studio apps: first-run setup, sign-up,
profiles, and cloud-provider keys that the engine must actually use."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from typing import Any, Dict, Optional
from unittest import mock

from saleha.core.platform import user_store as user_store_module
from saleha.core.platform.user_store import ROLE_ADMIN, ROLE_USER, UserStore, UserStoreError
from saleha.core.security.vault import EncryptedVault
from saleha.server import account_api, web_server
from saleha.server.web_server import SalehaAPIHandler

PASSWORD = "correct-horse-battery"
LAUNCH_TOKEN = "account-api-test-token"


class AccountLogicTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = UserStore(os.path.join(self.tmp.name, "users.json"), os.path.join(self.tmp.name, "sessions.json"))
        self.vault = EncryptedVault(os.path.join(self.tmp.name, "vault.enc"), passphrase="test-passphrase")
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for spec in account_api.PROVIDER_KEYS.values():
            os.environ.pop(spec["env"], None)
        os.environ.pop("SALEHA_ALLOW_SIGNUP", None)

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def test_first_account_is_admin_and_later_signup_is_closed(self) -> None:
        self.assertEqual(account_api.setup_state(self.store), {"has_users": False, "can_register": True, "signup_open": False})
        first = account_api.register(self.store, "Aftab", PASSWORD, display_name="Aftab Alam", email="a@example.com")
        self.assertEqual(first.user.role, ROLE_ADMIN)
        self.assertEqual(first.user.display_name, "Aftab Alam")
        self.assertEqual(self.store.resolve_session(first.token).username, "aftab")
        self.assertFalse(account_api.setup_state(self.store)["can_register"])
        with self.assertRaises(PermissionError):
            account_api.register(self.store, "someone", PASSWORD)

    def test_open_signup_makes_ordinary_users(self) -> None:
        account_api.register(self.store, "owner", PASSWORD)
        os.environ["SALEHA_ALLOW_SIGNUP"] = "1"
        second = account_api.register(self.store, "guest", PASSWORD)
        self.assertEqual(second.user.role, ROLE_USER)

    def test_profile_rejects_a_bad_email_and_keeps_the_old_one(self) -> None:
        self.store.create_user("u1", PASSWORD)
        self.store.update_profile("u1", display_name="  Name  ", email="me@example.com")
        with self.assertRaises(UserStoreError):
            self.store.update_profile("u1", email="not-an-email")
        user = self.store.get_user("u1")
        self.assertEqual((user.display_name, user.email), ("Name", "me@example.com"))

    def test_provider_key_is_used_by_the_engine_and_never_returned(self) -> None:
        status = account_api.set_provider_key(self.vault, "gemini", "AIzaSy-real-looking-key-1234")
        self.assertEqual(os.environ["GEMINI_API_KEY"], "AIzaSy-real-looking-key-1234")
        self.assertTrue(status["configured"])
        self.assertEqual(status["source"], "settings")
        self.assertNotIn("real-looking", json.dumps(account_api.providers_status(self.vault)))

        # A restart: the environment is empty again, the vault still has it.
        os.environ.pop("GEMINI_API_KEY")
        self.assertEqual(account_api.load_provider_keys_into_env(self.vault), ["GEMINI_API_KEY"])
        self.assertEqual(os.environ["GEMINI_API_KEY"], "AIzaSy-real-looking-key-1234")

        account_api.set_provider_key(self.vault, "gemini", "")
        self.assertNotIn("GEMINI_API_KEY", os.environ)
        self.assertIsNone(self.vault.get_secret("GEMINI_API_KEY", allow_env_fallback=False))

    def test_a_key_from_the_environment_is_not_overridden_at_start(self) -> None:
        self.vault.set_secret("OPENAI_API_KEY", "saved-in-vault-000000")
        os.environ["OPENAI_API_KEY"] = "from-environment-11111"
        self.assertEqual(account_api.load_provider_keys_into_env(self.vault), [])
        openai = next(p for p in account_api.providers_status(self.vault) if p["id"] == "openai")
        self.assertEqual(openai["source"], "environment")

    def test_unknown_provider_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            account_api.set_provider_key(self.vault, "nope", "x")


class AccountHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token(LAUNCH_TOKEN)
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        store = UserStore(os.path.join(self.tmp.name, "users.json"), os.path.join(self.tmp.name, "sessions.json"))
        vault = EncryptedVault(os.path.join(self.tmp.name, "vault.enc"), passphrase="test-passphrase")
        self.patches = [
            mock.patch.object(user_store_module, "user_store", store),
            mock.patch.object(web_server, "vault", vault),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for p in self.patches:
            p.start()
        os.environ.pop("SALEHA_ALLOW_SIGNUP", None)
        os.environ.pop("GROQ_API_KEY", None)

    def tearDown(self) -> None:
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _call(self, path: str, body: Optional[Dict[str, Any]] = None, token: str = "") -> Dict[str, Any]:
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers={"Content-Type": "application/json", **({"X-Saleha-Token": token} if token else {})},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _status(self, path: str, body: Optional[Dict[str, Any]] = None, token: str = "") -> int:
        try:
            self._call(path, body, token)
            return 200
        except urllib.error.HTTPError as err:
            return err.code

    def test_first_run_register_sign_in_and_profile(self) -> None:
        self.assertTrue(self._call("/api/auth/setup")["can_register"])
        reg = self._call("/api/auth/register", {"username": "owner", "password": PASSWORD, "display_name": "Owner"})
        self.assertEqual(reg["user"]["role"], ROLE_ADMIN)
        me = self._call("/api/auth/me", token=reg["token"])["user"]
        self.assertEqual((me["username"], me["display_name"]), ("owner", "Owner"))

        updated = self._call("/api/auth/profile", {"email": "owner@example.com"}, token=reg["token"])["user"]
        self.assertEqual(updated["email"], "owner@example.com")
        self.assertEqual(self._status("/api/auth/profile", {"email": "nope"}, token=reg["token"]), 400)

        # Sign-up is now closed; signing in still works and signing out ends the session.
        self.assertEqual(self._status("/api/auth/register", {"username": "x", "password": PASSWORD}), 403)
        login = self._call("/api/auth/login", {"username": "owner", "password": PASSWORD})
        self.assertTrue(self._call("/api/auth/logout", {}, token=login["token"])["revoked"])
        self.assertEqual(self._status("/api/auth/me", token=login["token"]), 401)

    def test_launch_token_has_no_profile_to_edit(self) -> None:
        self.assertEqual(self._status("/api/auth/profile", {"display_name": "x"}, token=LAUNCH_TOKEN), 400)

    def test_only_an_admin_sets_provider_keys(self) -> None:
        owner = self._call("/api/auth/register", {"username": "owner", "password": PASSWORD})
        user_store_module.user_store.create_user("member", PASSWORD)
        member = self._call("/api/auth/login", {"username": "member", "password": PASSWORD})
        self.assertEqual(self._status("/api/settings/providers", {"provider": "groq", "key": "gsk_123456789"}, token=member["token"]), 403)
        saved = self._call("/api/settings/providers", {"provider": "groq", "key": "gsk_123456789"}, token=owner["token"])["provider"]
        self.assertTrue(saved["configured"])
        self.assertEqual(os.environ["GROQ_API_KEY"], "gsk_123456789")
        listed = self._call("/api/settings/providers", token=member["token"])
        self.assertNotIn("gsk_123456789", json.dumps(listed))


if __name__ == "__main__":
    unittest.main()
