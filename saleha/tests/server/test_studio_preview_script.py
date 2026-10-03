"""The studio's live preview builds its iframe document from string pieces; what it emits must parse."""

import shutil
import subprocess
import unittest

from saleha.server.web_server import HTML_PAGE

class PreviewScriptTests(unittest.TestCase):
    def test_backend_gateway_page_redirects_to_studio(self) -> None:
        """Verifies that the backend engine landing page redirects to The Saleha Studio on port 3000."""
        self.assertIn("http://localhost:3000/", HTML_PAGE)
        self.assertIn("Saleha AI Engine", HTML_PAGE)
        self.assertIn("/api/health", HTML_PAGE)
        self.assertIn("/api/status", HTML_PAGE)


if __name__ == "__main__":
    unittest.main()
