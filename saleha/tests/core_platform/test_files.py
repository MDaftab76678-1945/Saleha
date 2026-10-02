"""The file/code tools the agent profiles name: read, write, list, search, run."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from saleha.core.platform import files
from saleha.core.platform.files import FileToolError
from saleha.core.skills.tool_calling import ToolRegistry


class FileToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _path(self, name: str) -> str:
        return os.path.join(self.tmp.name, name)

    def test_read_write_list_roundtrip(self) -> None:
        with mock.patch("saleha.core.harness.approval_gate.approval_gate.check", return_value=True):
            wrote = files.write_file(self._path("a.txt"), "one\ntwo\nthree\n")
            self.assertTrue(wrote.startswith("Wrote 14 characters"))
            self.assertEqual(files.read_file(self._path("a.txt")), "one\ntwo\nthree\n")
            self.assertEqual(files.read_file(self._path("a.txt"), head=1), "one\n")
            self.assertEqual(files.read_file(self._path("a.txt"), tail=1), "three\n")
            self.assertIn("[FILE] a.txt", files.list_dir(self.tmp.name))

    def test_missing_and_denied(self) -> None:
        with self.assertRaises(FileToolError):
            files.read_file(self._path("nope.txt"))
        with self.assertRaises(FileToolError):
            files.list_dir(self._path("nope"))
        with self.assertRaises(FileToolError):
            files.search_repo("[", root=self.tmp.name)
        with mock.patch("saleha.core.harness.approval_gate.approval_gate.check", return_value=False):
            with self.assertRaises(FileToolError) as denied:
                files.write_file(self._path("a.txt"), "x")
            self.assertIn("approval", str(denied.exception).lower())

    def test_search_repo_finds_and_skips_venvs(self) -> None:
        os.makedirs(os.path.join(self.tmp.name, ".venv"))
        with open(os.path.join(self.tmp.name, ".venv", "x.py"), "w") as fh:
            fh.write("needle here")
        with open(os.path.join(self.tmp.name, "app.py"), "w") as fh:
            fh.write("nothing\nneedle here\n")
        out = files.search_repo("needle", root=self.tmp.name)
        self.assertIn("app.py:2:", out)
        self.assertNotIn(".venv", out)
        self.assertIn("No matches", files.search_repo("zzz-nope", root=self.tmp.name))

    def test_run_code_sandboxed(self) -> None:
        with mock.patch("saleha.core.harness.approval_gate.approval_gate.check", return_value=True):
            out = files.run_code("print(40 + 2)")
        self.assertIn("42", out)

    def test_registry_names_match_profiles(self) -> None:
        reg = ToolRegistry()
        for name in files.FILE_TOOLS:
            self.assertIsNotNone(reg.get(name), name)
        res = reg.execute("read_file", path=self._path("nope.txt"))
        self.assertFalse(res.success)


if __name__ == "__main__":
    unittest.main()
