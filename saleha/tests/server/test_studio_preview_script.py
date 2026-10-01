"""The studio's live preview builds its iframe document from string pieces; what it emits must parse."""

import shutil
import subprocess
import unittest

from saleha.server.web_server import HTML_PAGE


@unittest.skipUnless(shutil.which("node"), "needs node to parse the emitted script")
class PreviewScriptTests(unittest.TestCase):
    def test_the_preview_error_handler_is_valid_javascript(self) -> None:
        """Its catch block built HTML with \\"-quoted attributes that reached the iframe as bare
        quotes, so Babel rejected the whole preview script ("Missing semicolon", seen in a
        headless browser on the studio's first load) and the preview rendered nothing."""
        lines = HTML_PAGE.splitlines()
        start = next(n for n, line in enumerate(lines) if "try { ReactDOM.createRoot" in line)
        end = next(n for n in range(start, len(lines)) if "'/script></body></html>'" in lines[n])
        expr = " ".join(line.strip() for line in lines[start:end]).rstrip("+ ")
        emitted = subprocess.run(["node", "-e", f"process.stdout.write({expr})"], capture_output=True,
                                 text=True, encoding="utf-8", timeout=60)
        self.assertEqual(emitted.returncode, 0, emitted.stderr)
        script = emitted.stdout.replace("<App />", "null")     # JSX aside, it is plain JavaScript
        parsed = subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(0, 'utf8'))"],
                                input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(parsed.returncode, 0, f"{parsed.stderr}\n--- emitted script ---\n{script}")


if __name__ == "__main__":
    unittest.main()
