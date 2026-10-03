"""The web studio connects by itself: /api/studio/pair and /api/health's `authorized`."""

import http.client
import json
import threading
import unittest
import uuid
from http.server import HTTPServer
from typing import Dict, Tuple

from saleha.server import web_server
from saleha.server.web_server import SalehaAPIHandler, _is_loopback_host

AUTH_TOKEN = "tok-" + uuid.uuid4().hex[:16]


class StudioPairingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token(AUTH_TOKEN)
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.port = cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path: str, headers: Dict[str, str]) -> Tuple[int, dict]:
        # http.client, not urllib: urllib would rewrite the Host header.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
            return resp.status, json.loads(resp.read() or b"{}")
        finally:
            conn.close()

    def test_local_studio_page_is_handed_the_token(self) -> None:
        status, body = self._get("/api/studio/pair", {"Origin": "http://localhost:3001",
                                                      "Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(status, 200)
        self.assertEqual(body["token"], AUTH_TOKEN)

    def test_a_website_is_refused(self) -> None:
        status, body = self._get("/api/studio/pair", {"Origin": "https://evil.example",
                                                      "Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(status, 403)
        self.assertNotIn("token", body)

    def test_no_origin_is_refused(self) -> None:
        status, body = self._get("/api/studio/pair", {"Host": f"127.0.0.1:{self.port}"})
        self.assertEqual(status, 403)
        self.assertNotIn("token", body)

    def test_dns_rebinding_host_is_refused(self) -> None:
        # A rebinding page reaches 127.0.0.1 under its own domain name.
        status, body = self._get("/api/studio/pair", {"Origin": "http://localhost:3001",
                                                      "Host": f"evil.example:{self.port}"})
        self.assertEqual(status, 403)
        self.assertNotIn("token", body)

    def test_health_says_whether_the_token_is_accepted(self) -> None:
        host = {"Host": f"127.0.0.1:{self.port}"}
        _, good = self._get("/api/health", {**host, "X-Saleha-Token": AUTH_TOKEN})
        _, bad = self._get("/api/health", {**host, "X-Saleha-Token": "wrong"})
        _, none = self._get("/api/health", host)
        self.assertIs(good["authorized"], True)
        self.assertIs(bad["authorized"], False)
        self.assertIs(none["authorized"], False)

    def test_loopback_host_names(self) -> None:
        for ok in ("localhost", "localhost:8000", "127.0.0.1:8000", "[::1]:8000", "LOCALHOST"):
            self.assertTrue(_is_loopback_host(ok), ok)
        for bad in ("", "evil.example", "evil.example:8000", "127.0.0.1.evil.example", "192.168.1.5:8000"):
            self.assertFalse(_is_loopback_host(bad), bad)


if __name__ == "__main__":
    unittest.main()
