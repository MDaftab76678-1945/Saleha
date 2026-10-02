"""The agent browser reads what JavaScript draws, not the raw markup."""

from __future__ import annotations

import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from saleha.core.platform import browser
from saleha.core.platform.browser import BrowserError
from saleha.core.skills.tool_calling import ToolRegistry

PAGE = (b"<html><head><title>JS Rate Board</title></head>"
        b"<body><div id='r'></div><script>"
        b"document.getElementById('r').textContent = 'Dollar rate 88.42 today';"
        b"</script></body></html>")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a: object) -> None:
        pass

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_open_reads_rendered_text(self) -> None:
        text = browser.open_page(self.base + "/board")
        self.assertIn("Page title: JS Rate Board", text)
        # urllib alone would only see the <script>; the browser ran it.
        self.assertIn("Dollar rate 88.42 today", text)
        self.assertNotIn("<script>", text)

    def test_shot_saves_a_png(self) -> None:
        import os
        path = browser.shoot_page(self.base + "/board")
        self.assertTrue(path.endswith(".png"))
        self.assertGreater(os.path.getsize(path), 1000)
        os.remove(path)

    def test_bad_urls_refused(self) -> None:
        for bad in ("", "file:///etc/passwd", "http://metadata.google.internal/x"):
            with self.assertRaises(BrowserError):
                browser.open_page(bad)

    def test_tools_registered(self) -> None:
        reg = ToolRegistry()
        for name in browser.BROWSER_TOOLS:
            self.assertIsNotNone(reg.get(name), name)


if __name__ == "__main__":
    unittest.main()
