"""The studio's working endpoints: the agent roster, using an agent, and fixing a repo."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from unittest import mock

from saleha.server import studio_api, web_server
from saleha.server.web_server import SalehaAPIHandler

PYTEST = f'"{sys.executable}" -m pytest -q -p no:cacheprovider'


def _git(root: str, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, timeout=60)


def _buggy_repo(root: str) -> None:
    Path(root, "price.py").write_bytes(b"def discount(q):\n    if q > 10:\n        return 0.1\n    return 0.0\n")
    Path(root, "test_price.py").write_bytes(b"from price import discount\n\n\ndef test_ten():\n    assert discount(10) == 0.1\n")
    for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"],
                 ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "-q", "-m", "init"]):
        _git(root, *args)


class AgentsPayloadTests(unittest.TestCase):
    def test_simple_chat_routes_to_an_installed_working_model(self) -> None:
        from saleha.core.platform.agent_profile_loader import profile_registry

        profile = profile_registry.get("agent_simple_chat")
        self.assertIsNotNone(profile)
        assert profile is not None
        self.assertEqual(profile.llm_routing.get("model"), "qwen3.5:4b")

    def test_every_agent_has_an_id_a_name_and_a_description(self) -> None:
        """The old endpoint read persona/specialties/tools, which AgentProfile does not
        have, so every agent arrived with empty fields."""
        agents = studio_api.agents_payload()
        self.assertGreater(len(agents), 0)
        for a in agents:
            self.assertTrue(a["id"] and a["name"], a)
        self.assertGreater(sum(1 for a in agents if a["summary"]), len(agents) // 2)

    def test_run_agent_refuses_an_unknown_agent_and_an_empty_task(self) -> None:
        with self.assertRaises(LookupError):
            studio_api.run_agent("no-such-agent-anywhere", "do it")
        agent_id = studio_api.agents_payload()[0]["id"]
        with self.assertRaises(ValueError):
            studio_api.run_agent(agent_id, "   ")

    def test_run_agent_returns_the_answer_with_its_checks(self) -> None:
        from saleha.core.platform.agent_profile_loader import ProfileAgent, ProfileWork
        agent_id = studio_api.agents_payload()[0]["id"]
        work = ProfileWork(profile_id=agent_id, content="ok", success=True,
                           checks=[{"name": "answer has content", "status": "pass", "detail": ""}])
        with mock.patch.object(ProfileAgent, "work", return_value=work) as called:
            result = studio_api.run_agent(agent_id, "  explain the module  ")
        called.assert_called_once_with("explain the module")
        self.assertEqual((result["content"], result["success"], result["agent"]["id"]), ("ok", True, agent_id))
        self.assertEqual(result["checks"][0]["name"], "answer has content")


class FixJobsTests(unittest.TestCase):
    def test_a_fix_runs_in_the_background_and_reports_progress_then_the_verdict(self) -> None:
        jobs = studio_api.FixJobs()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            _buggy_repo(d)
            job_id = jobs.start(d, use_model=False)
            job: Optional[Dict[str, Any]] = None
            for _ in range(240):
                job = jobs.get(job_id)
                assert job is not None
                if job["status"] != "running":
                    break
                time.sleep(0.5)
            assert job is not None
            self.assertEqual(job["status"], "done", job.get("error"))
            self.assertEqual(job["result"]["verdict"], "FIXED", job["result"]["reason"])
            stages = [e["stage"] for e in job["events"]]
            self.assertIn("baseline", stages)
            self.assertIn("receipt", stages)

    def test_a_path_that_is_not_a_folder_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            studio_api.FixJobs().start(os.path.join(tempfile.gettempdir(), "no-such-folder-saleha"))


class StudioEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token("studio-api-token")
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _call(self, method: str, path: str, payload: Optional[dict] = None) -> Tuple[int, Dict[str, Any]]:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", "X-Saleha-Token": "studio-api-token"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read().decode() or "{}")

    def test_agents_endpoint_sends_descriptions(self) -> None:
        status, data = self._call("GET", "/api/agents")
        self.assertEqual(status, 200)
        self.assertTrue(all(p["id"] and p["name"] for p in data["profiles"]))

    def test_bad_requests_get_clear_errors(self) -> None:
        self.assertEqual(self._call("POST", "/api/agents/run", {"agent": "no-such-agent-anywhere", "task": "x"})[0], 404)
        self.assertEqual(self._call("POST", "/api/fix", {"repo": "Z:/definitely/not/here"})[0], 400)
        self.assertEqual(self._call("GET", "/api/fix/unknownjob")[0], 404)


if __name__ == "__main__":
    unittest.main()
