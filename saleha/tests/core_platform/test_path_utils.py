"""Unit tests for saleha.core.platform.path_utils. Had no test coverage before this
file (found during a test-coverage sweep of saleha/core/)."""

import os
import unittest

from saleha.core.platform.path_utils import (
    get_saleha_home,
    get_saleha_projects_dir,
    posix_basename,
    safe_relpath,
)


class SafeRelpathTests(unittest.TestCase):
    def test_normal_case_matches_os_path_relpath(self) -> None:
        start = os.path.join("C:" if os.name == "nt" else "/", "a")
        path = os.path.join(start, "b", "c.py")
        self.assertEqual(safe_relpath(path, start), os.path.relpath(path, start))

    def test_cross_drive_falls_back_to_absolute_path(self) -> None:
        if os.name != "nt":
            self.skipTest("cross-drive ValueError is a Windows-only os.path.relpath behavior")
        # D:\ vs C:\ raises ValueError from os.path.relpath on Windows.
        result = safe_relpath(r"D:\project\file.py", r"C:\other")
        self.assertEqual(result, os.path.abspath(r"D:\project\file.py"))


class PosixBasenameTests(unittest.TestCase):
    def test_forward_slash_path(self) -> None:
        self.assertEqual(posix_basename("a/b/c.py"), "c.py")

    def test_backslash_path(self) -> None:
        self.assertEqual(posix_basename("a\\b\\c.py"), "c.py")

    def test_mixed_separators(self) -> None:
        self.assertEqual(posix_basename("a/b\\c/d.py"), "d.py")

    def test_no_separator_returns_whole_string(self) -> None:
        self.assertEqual(posix_basename("solo.py"), "solo.py")


class GetSalehaHomeTests(unittest.TestCase):
    def test_custom_path_overrides_all(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            custom = os.path.join(td, "my_saleha")
            res = get_saleha_home(custom)
            self.assertEqual(str(res), os.path.abspath(custom))

    def test_env_var_overrides(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            env_val = os.path.join(td, "env_saleha")
            old = os.environ.get("SALEHA_HOME")
            try:
                os.environ["SALEHA_HOME"] = env_val
                res = get_saleha_home()
                self.assertEqual(str(res), os.path.abspath(env_val))
            finally:
                if old is not None:
                    os.environ["SALEHA_HOME"] = old
                else:
                    os.environ.pop("SALEHA_HOME", None)

    def test_in_repo_defaults_to_repo_saleha(self) -> None:
        # get_saleha_home() only prefers REPO_ROOT/.saleha when
        # SALEHA_HOME_REPO_LOCAL is set; without it the user home wins.
        old = os.environ.pop("SALEHA_HOME", None)
        old_local = os.environ.pop("SALEHA_HOME_REPO_LOCAL", None)
        try:
            os.environ["SALEHA_HOME_REPO_LOCAL"] = "1"
            res = get_saleha_home()
            self.assertTrue(str(res).endswith(".saleha"))
            self.assertIn("saleha-0.1", str(res))
        finally:
            if old is not None:
                os.environ["SALEHA_HOME"] = old
            if old_local is not None:
                os.environ["SALEHA_HOME_REPO_LOCAL"] = old_local
            else:
                os.environ.pop("SALEHA_HOME_REPO_LOCAL", None)


class GetSalehaProjectsDirTests(unittest.TestCase):
    def test_custom_path_overrides(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            custom = os.path.join(td, "custom_proj")
            res = get_saleha_projects_dir(custom)
            self.assertEqual(str(res), os.path.abspath(custom))

    def test_in_repo_defaults_to_repo_projects(self) -> None:
        old = os.environ.pop("SALEHA_PROJECTS_DIR", None)
        try:
            res = get_saleha_projects_dir()
            self.assertTrue(str(res).endswith("saleha_projects"))
            self.assertIn("saleha-0.1", str(res))
        finally:
            if old is not None:
                os.environ["SALEHA_PROJECTS_DIR"] = old


if __name__ == "__main__":
    unittest.main()
