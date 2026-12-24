import subprocess
import unittest
from unittest.mock import MagicMock, mock_open, patch

from saleha.core.sandbox.docker_sandbox import DockerSandboxRunner, is_docker_available


class DockerSandboxTests(unittest.TestCase):
    def test_docker_availability_detection(self):
        with patch("shutil.which", return_value=None):
            self.assertFalse(is_docker_available())

    def test_docker_unavailable_does_not_fallback_to_host(self):
        with patch("saleha.core.sandbox.docker_sandbox.is_docker_available", return_value=False):
            runner = DockerSandboxRunner(fallback_to_venv=True)
            res = runner.run_code("print('fallback ok')", language="python")
            self.assertFalse(res.success)
            self.assertTrue(res.blocked)
            self.assertIn("host fallback is disabled", res.error)

    def test_docker_unavailable_does_not_fallback_to_polyglot(self):
        with patch("saleha.core.sandbox.docker_sandbox.is_docker_available", return_value=False), \
             patch("saleha.core.polyglot.polyglot_executor.polyglot_executor.execute") as mock_poly:
            from saleha.core.polyglot.polyglot_executor import PolyglotExecutionResult
            mock_poly.return_value = PolyglotExecutionResult(
                success=True, language="javascript", output="polyglot js output"
            )
            runner = DockerSandboxRunner(fallback_to_venv=True)
            res = runner.run_code("console.log('js');", language="javascript")
            self.assertFalse(res.success)
            self.assertTrue(res.blocked)
            mock_poly.assert_not_called()

    def test_docker_execution_mock(self):
        with patch("saleha.core.sandbox.docker_sandbox.is_docker_available", return_value=True), \
             patch("saleha.core.sandbox.docker_sandbox.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="container output", stderr="")
            runner = DockerSandboxRunner()
            res = runner.run_code("console.log('node');", language="javascript")
            self.assertTrue(res.success, msg=f"Error: {res.error}")
            self.assertEqual(res.output, "container output")

    def test_docker_timeout_kills_container(self):
        with patch("saleha.core.sandbox.docker_sandbox.is_docker_available", return_value=True), \
             patch("saleha.core.sandbox.docker_sandbox.subprocess.run", side_effect=[subprocess.TimeoutExpired(["docker", "run"], 1), MagicMock(returncode=0)]) as mock_run, \
             patch("builtins.open", mock_open(read_data="container-123")):
            result = DockerSandboxRunner().run_code("while True: pass", timeout=1)
        self.assertFalse(result.success)
        self.assertTrue(result.timed_out)
        self.assertEqual(mock_run.call_args_list[1].args[0], ["docker", "kill", "container-123"])

    def test_timeout_removes_container_when_kill_returns_nonzero(self):
        with patch("saleha.core.sandbox.docker_sandbox.is_docker_available", return_value=True), \
             patch(
                 "saleha.core.sandbox.docker_sandbox.subprocess.run",
                 side_effect=[
                     subprocess.TimeoutExpired(["docker", "run"], 1),
                     MagicMock(returncode=1),
                     MagicMock(returncode=0),
                 ],
             ) as mock_run, \
             patch("builtins.open", mock_open(read_data="container-stuck")):
            result = DockerSandboxRunner().run_code("while True: pass", timeout=1)

        self.assertFalse(result.success)
        self.assertTrue(result.timed_out)
        self.assertEqual(
            mock_run.call_args_list[2].args[0],
            ["docker", "rm", "-f", "container-stuck"],
        )

    def test_docker_run_script_in_container(self):
        with patch("saleha.core.sandbox.docker_sandbox.is_docker_available", return_value=True), \
             patch("saleha.core.sandbox.docker_sandbox.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="script output\nSALEHA_TESTS_DONE:123", stderr="")
            runner = DockerSandboxRunner()
            rc, stdout, stderr = runner.run_script_in_container("print('test')")
            self.assertEqual(rc, 0)
            self.assertIn("SALEHA_TESTS_DONE:123", stdout)

    def test_script_timeout_kills_container_and_mount_is_traversable(self):
        import os

        calls = []

        def fake_run(command, *args, **kwargs):
            calls.append(command)
            if command[:3] == ["docker", "run", "--rm"]:
                cid_path = command[command.index("--cidfile") + 1]
                mount = command[command.index("-v") + 1]
                host_dir = mount.rsplit(":", 2)[0]
                if os.name != "nt":
                    self.assertEqual(os.stat(host_dir).st_mode & 0o777, 0o755)
                with open(cid_path, "w", encoding="utf-8") as handle:
                    handle.write("container-456")
                raise subprocess.TimeoutExpired(command, 1)
            return MagicMock(returncode=0)

        with patch("saleha.core.sandbox.docker_sandbox.is_docker_available", return_value=True), \\
             patch("saleha.core.sandbox.docker_sandbox.subprocess.run", side_effect=fake_run):
            rc, stdout, stderr = DockerSandboxRunner().run_script_in_container(
                "while True: pass", timeout=1
            )

        self.assertEqual(rc, -1)
        self.assertIn("termination was requested", stderr)
        self.assertEqual(calls[1], ["docker", "kill", "container-456"])

    def test_docker_image_resolution(self):
        runner = DockerSandboxRunner()
        with patch.object(runner, "_available_images", return_value={"python:3.14-slim", "python:3.11-slim"}):
            resolved = runner._resolve_image("python")
            self.assertEqual(resolved, "python:3.14-slim")


if __name__ == "__main__":
    unittest.main()
