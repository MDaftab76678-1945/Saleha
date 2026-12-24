"""
Unit and integration tests for Universal Multi-Platform Sandbox & Process Isolation.

Validates hardware process containment across:
1. Safe execution with exit code 0.
2. Runtime failure capture.
3. Timeout enforcement with guaranteed process tree termination.
4. Environment credential sanitization (zero ambient secret leakage).
5. Memory limit ceiling protection.
6. Platform backend reporting.
"""

from __future__ import annotations

import os
import unittest

from saleha.core.sandbox.universal_sandbox import IS_WINDOWS, UniversalSandbox


class TestUniversalSandbox(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_mode = os.environ.get("SALEHA_SANDBOX")
        os.environ["SALEHA_SANDBOX"] = "local"
        self.sandbox = UniversalSandbox(memory_limit_mb=64, timeout_sec=3.0)

    def tearDown(self) -> None:
        if self.previous_mode is None:
            os.environ.pop("SALEHA_SANDBOX", None)
        else:
            os.environ["SALEHA_SANDBOX"] = self.previous_mode

    def test_safe_code_executes_successfully(self) -> None:
        code = "print('UNIVERSAL_SANDBOX_OK'); x = sum([1, 2, 3, 4, 5]); print(f'Sum: {x}')"
        res = self.sandbox.run_isolated_python_snippet(code, timeout_sec=3.0)
        self.assertTrue(res.passed)
        self.assertEqual(res.exit_code, 0)
        self.assertIn("UNIVERSAL_SANDBOX_OK", res.output)
        self.assertIn("Sum: 15", res.output)
        self.assertFalse(res.timed_out)
        self.assertFalse(res.memory_limit_hit)

    def test_runtime_error_captured_faithfully(self) -> None:
        code = "raise KeyError('Test key missing in sandbox')"
        res = self.sandbox.run_isolated_python_snippet(code, timeout_sec=2.0)
        self.assertFalse(res.passed)
        self.assertNotEqual(res.exit_code, 0)
        self.assertIn("KeyError", res.error)
        self.assertIn("Test key missing in sandbox", res.error)

    def test_infinite_loop_timeout_kills_process_tree(self) -> None:
        code = "import time\nwhile True:\n    time.sleep(0.05)"
        res = self.sandbox.run_isolated_python_snippet(code, timeout_sec=0.4)
        self.assertFalse(res.passed)
        self.assertTrue(res.timed_out)
        self.assertIn("timed out", res.error.lower())
        self.assertEqual(res.exit_code, -1)

    def test_environment_sanitizer_strips_ambient_secrets(self) -> None:
        # Code checks if any secret variable leaked into child environment
        test_code = (
            "import os, json\n"
            "keys = [k for k in os.environ.keys() if any(s in k.upper() for s in ['KEY', 'SECRET', 'TOKEN', 'PASSWORD'])]\n"
            "print('LEAKED:' + json.dumps(keys))\n"
        )
        fake_dirty_env = {
            "OPENAI_API_KEY": "sk-test-super-secret",
            "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
            "GITHUB_TOKEN": "ghp_1234567890abcdef",
            "DB_PASSWORD": "supersecretpassword",
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        }
        res = self.sandbox.run_isolated_python_snippet(
            test_code,
            timeout_sec=3.0,
            env=fake_dirty_env,
        )
        self.assertTrue(res.passed, f"Script failed: {res.error}")
        self.assertIn("LEAKED:[]", res.output, "Ambient secrets leaked into sandboxed child environment!")

    @unittest.skipUnless(
        IS_WINDOWS,
        "Win32 Job Object memory limits require Windows platform"
    )
    def test_memory_ceiling_exhaustion_detected(self) -> None:
        strict_sandbox = UniversalSandbox(memory_limit_mb=15, timeout_sec=3.0)
        code = "data = bytearray(80 * 1024 * 1024); print(len(data))"
        res = strict_sandbox.run_isolated_python_snippet(code, timeout_sec=3.0)
        self.assertFalse(res.passed)
        self.assertTrue(res.memory_limit_hit or res.exit_code != 0)

    def test_platform_backend_property_identified(self) -> None:
        backend = self.sandbox.platform_backend
        if IS_WINDOWS:
            self.assertEqual(backend, "win32_job")
        else:
            self.assertIn(backend, ("posix_rlimits", "posix_bounded"))


if __name__ == "__main__":
    unittest.main()
