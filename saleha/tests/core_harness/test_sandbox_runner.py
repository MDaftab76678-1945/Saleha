"""Unit tests for Isolated Container & Process Sandbox Execution Engine."""

import os
import unittest

from saleha.core.harness.sandbox_runner import SandboxExecutionResult, SandboxRunner


class TestSandboxRunner(unittest.TestCase):
    """Test suite for SandboxRunner process containment and safety checks."""

    def setUp(self):
        self.previous_mode = os.environ.get("SALEHA_SANDBOX")
        os.environ["SALEHA_SANDBOX"] = "local"
        self.runner = SandboxRunner(default_timeout_sec=5.0)

    def tearDown(self):
        if self.previous_mode is None:
            os.environ.pop("SALEHA_SANDBOX", None)
        else:
            os.environ["SALEHA_SANDBOX"] = self.previous_mode

    def test_run_python_code_success(self):
        res = self.runner.run_python_code("print('SANDBOX_OK')")
        self.assertIsInstance(res, SandboxExecutionResult)
        self.assertTrue(res.success)
        self.assertEqual(res.exit_code, 0)
        self.assertIn("SANDBOX_OK", res.stdout)
        self.assertFalse(res.blocked_by_safety)

    def test_host_execution_is_denied_without_trusted_local_mode(self):
        previous = os.environ.pop("SALEHA_SANDBOX", None)
        try:
            res = self.runner.run_python_code("print(1)")
            self.assertFalse(res.success)
            self.assertTrue(res.blocked)
        finally:
            if previous is None:
                os.environ.pop("SALEHA_SANDBOX", None)
            else:
                os.environ["SALEHA_SANDBOX"] = previous

    def test_blocks_dangerous_command(self):
        res = self.runner.run_command(["rm", "-rf", "/"])
        self.assertFalse(res.success)
        self.assertTrue(res.blocked_by_safety)
        self.assertIn("Security Alert", res.stderr)


if __name__ == "__main__":
    unittest.main()
