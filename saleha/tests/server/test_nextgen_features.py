"""
Unit tests for Saleha Next-Gen Developer Superpowers:
1. Interactive SQL Database Studio (/api/db/query & /api/db/seed)
2. Autonomous GitHub PR Generator (/api/git/pr/generate)
3. In-Browser Sandbox Terminal Shell (/api/terminal/exec)
4. Workspace Direct Disk Sync (/api/workspace/sync)
5. 3-Way Semantic AST Conflict Merger (/api/ast/merge)
"""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from typing import Any, Dict

from saleha.server import web_server
from saleha.server.web_server import SalehaAPIHandler


class NextGenFeaturesTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        web_server.set_auth_token("nextgen-test-token")
        cls.token = "nextgen-test-token"
        cls.server = HTTPServer(("127.0.0.1", 0), SalehaAPIHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _post(self, path: str, payload: dict) -> Dict[str, Any]:
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Saleha-Token": self.token},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_sql_query_endpoint(self) -> None:
        schema = "CREATE TABLE test_users (id INT, name TEXT); INSERT INTO test_users VALUES (1, 'Alice'), (2, 'Bob');"
        payload = {
            "query": "SELECT * FROM test_users ORDER BY id ASC",
            "schema_sql": schema
        }
        data = self._post("/api/db/query", payload)
        self.assertTrue(data["success"])
        self.assertEqual(data["columns"], ["id", "name"])
        self.assertEqual(len(data["rows"]), 2)
        self.assertEqual(data["rows"][0], [1, "Alice"])

    def test_sql_seed_endpoint(self) -> None:
        schema = "CREATE TABLE subscriptions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INT, plan TEXT, mrr_cents INT);"
        payload = {
            "table": "subscriptions",
            "count": 5,
            "schema_sql": schema
        }
        data = self._post("/api/db/seed", payload)
        self.assertTrue(data["success"])
        self.assertEqual(data["inserted_records"], 5)

    def test_git_pr_generate_endpoint(self) -> None:
        payload = {
            "files": {
                "index.html": "<h1>Test App</h1>",
                "app.js": "console.log('Test');"
            }
        }
        data = self._post("/api/git/pr/generate", payload)
        self.assertTrue(data["success"])
        self.assertIn("feat:", data["pr_title"])
        self.assertIn("Pull Request", data["pr_markdown"])
        self.assertTrue(data["ast_clean"])
        self.assertTrue(data["security_clean"])

    def test_git_pr_generate_reports_real_syntax_error(self) -> None:
        # A broken .py file must make ast_clean False and surface the real
        # reason in the PR body, not a pre-ticked "Passed" checkbox.
        payload = {"files": {"broken.py": "def fn(:\n    pass"}}
        data = self._post("/api/git/pr/generate", payload)
        self.assertFalse(data["success"])
        self.assertFalse(data["ast_clean"])
        self.assertIn("Failed", data["pr_markdown"])

    def test_terminal_exec_endpoint(self) -> None:
        payload = {"command": "echo Hello Saleha Terminal"}
        data = self._post("/api/terminal/exec", payload)
        self.assertTrue(data["success"])
        self.assertIn("Hello Saleha Terminal", data["output"])

    def test_terminal_exec_restricted_command(self) -> None:
        payload = {"command": "powershell_evil_command"}
        data = self._post("/api/terminal/exec", payload)
        self.assertFalse(data["success"])
        self.assertIn("restricted", data["output"])

    def test_terminal_exec_blocks_injection(self) -> None:
        # Semicolon injection
        data = self._post("/api/terminal/exec", {"command": "git status; whoami"})
        self.assertFalse(data["success"])
        self.assertIn("restricted for security", data["output"])

        # AND chaining injection
        data2 = self._post("/api/terminal/exec", {"command": "echo safe && calc.exe"})
        self.assertFalse(data2["success"])
        self.assertIn("restricted for security", data2["output"])

    def test_terminal_exec_runs_in_requested_folder(self) -> None:
        # The desktop terminal sends the folder the user opened; the command
        # must run there, not wherever the engine process was started.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            open(os.path.join(tmp_dir, "marker_in_cwd.txt"), "w").close()
            data = self._post("/api/terminal/exec", {"command": "dir /b" if os.name == "nt" else "ls", "cwd": tmp_dir})
            self.assertTrue(data["success"], data["output"])
            self.assertIn("marker_in_cwd.txt", data["output"])
            self.assertEqual(data["exit_code"], 0)

    def test_terminal_exec_rejects_missing_folder(self) -> None:
        missing = os.path.join(tempfile.gettempdir(), "saleha-no-such-folder-xyz")
        data = self._post("/api/terminal/exec", {"command": "echo hi", "cwd": missing})
        self.assertFalse(data["success"])
        self.assertIn("Folder not found", data["output"])

    def test_scheduler_add_registers_a_real_task(self) -> None:
        from saleha.core.daemons import task_scheduler as ts_module

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            original = ts_module.task_scheduler
            ts_module.task_scheduler = ts_module.TaskSchedulerEngine(path=os.path.join(tmp_dir, "schedule.json"))
            try:
                data = self._post("/api/scheduler/add", {"cron_expression": "0 9 * * *", "goal": "Run the tests", "agent": "QA"})
                task = data["task"]
                self.assertEqual(task["cron_expression"], "0 9 * * *")
                self.assertEqual(task["goal"], "Run the tests")
                self.assertIn(task["task_id"], [t.task_id for t in ts_module.task_scheduler.list_tasks()])
                with self.assertRaises(urllib.error.HTTPError) as bad:
                    self._post("/api/scheduler/add", {"cron_expression": "every day", "goal": "x"})
                self.assertEqual(bad.exception.code, 400)

                # Removing it takes it out of the engine's store; a second remove is a 404.
                self.assertEqual(self._post("/api/scheduler/cancel", {"task_id": task["task_id"]})["cancelled"], task["task_id"])
                self.assertNotIn(task["task_id"], [t.task_id for t in ts_module.task_scheduler.list_tasks()])
                with self.assertRaises(urllib.error.HTTPError) as gone:
                    self._post("/api/scheduler/cancel", {"task_id": task["task_id"]})
                self.assertEqual(gone.exception.code, 404)
            finally:
                ts_module.task_scheduler = original

    def test_mcp_servers_lists_the_hub_without_claiming_connections(self) -> None:
        from saleha.core.platform.mcp_hub import mcp_hub

        req = urllib.request.Request(self.base + "/api/mcp/servers", headers={"X-Saleha-Token": self.token})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        names = [s["name"] for s in data["servers"]]
        self.assertEqual(sorted(names), sorted(s.name for s in mcp_hub.list_servers()))
        fs = next(s for s in data["servers"] if s["name"] == "filesystem")
        self.assertEqual(fs["launch_command_found"], shutil.which("npx") is not None)
        self.assertNotIn("connected", fs)

    def test_workspace_sync_endpoint(self) -> None:
        tmp_dir = tempfile.mkdtemp()
        try:
            payload = {
                "directory": tmp_dir,
                "files": {
                    "server.py": "print('Synced server')",
                    "style.css": "body { background: #000; }"
                }
            }
            data = self._post("/api/workspace/sync", payload)
            self.assertTrue(data["success"])
            self.assertEqual(data["synced_files"], 2)
            self.assertTrue(os.path.exists(os.path.join(tmp_dir, "server.py")))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_ast_merge_endpoint(self) -> None:
        payload = {
            "ours": "def local(): return True",
            "theirs": "def remote(): return False"
        }
        data = self._post("/api/ast/merge", payload)
        self.assertTrue(data["success"])
        self.assertTrue(data["ast_valid"])
        self.assertIn("def local(): return True", data["merged_code"])


if __name__ == "__main__":
    unittest.main()
