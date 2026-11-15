"""Saleha reviews Saleha: market scan, health, saved proposals. No network."""

from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from unittest import mock

from saleha.core import self_loop
from saleha.core.loop.self_loop import SELFLOOP_TOOLS
from saleha.core.skills.tool_calling import ToolRegistry


class SelfLoopTests(unittest.TestCase):
    def test_market_scan_never_fails_the_loop(self) -> None:
        with mock.patch.object(self_loop, "_get_json", side_effect=OSError("down")):
            out = self_loop.market_scan()
        self.assertTrue(any("Could not reach" in f["title"] for f in out["findings"]))

    def test_default_free_model_drift_is_found(self) -> None:
        page = {"data": [{"id": "other:free", "pricing": {"prompt": "0", "completion": "0"}}]}
        with mock.patch.object(self_loop, "_get_json", return_value=page):
            out = self_loop.market_scan()
        self.assertTrue(any("gone" in f["title"] for f in out["findings"]))

    def test_daily_review_saves_and_reads_back(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            page = {"data": [{"id": self_loop.KNOWN_FREE_OPENROUTER,
                              "pricing": {"prompt": "0", "completion": "0"}}]}
            with mock.patch.object(self_loop, "_get_json", return_value=page), \
                    mock.patch.object(self_loop, "SELF_LOOP_DIR", tmp):
                doc = self_loop.daily_review()
                self.assertTrue(doc["path"].startswith(tmp))
                back = self_loop.latest_review()
        self.assertEqual(back["date"], doc["date"])
        self.assertIn("market", back)
        self.assertIn("health", back)

    def test_latest_review_missing_is_none(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            with mock.patch.object(self_loop, "SELF_LOOP_DIR", os.path.join(tmp, "nope")):
                self.assertIsNone(self_loop.latest_review())

    def test_bad_news_becomes_proposals(self) -> None:
        doc = {"market": {"findings": [{"kind": "model", "title": "X is gone", "detail": "y"}]},
               "health": {"findings": [{"kind": "scheduler", "title": "All good", "detail": ""}]}}
        props = self_loop._proposals_from(doc["market"], doc["health"])
        self.assertEqual(len(props), 1)
        self.assertIn("gone", props[0]["title"])

    def test_pending_tasks_are_not_failures(self) -> None:
        task = mock.Mock(last_status="PENDING", task_id="t1")
        sched = mock.Mock()
        sched.list_tasks.return_value = [task]
        with mock.patch("saleha.core.daemons.task_scheduler.TaskSchedulerEngine", return_value=sched), \
                mock.patch("urllib.request.urlopen", side_effect=OSError("down")):
            out = self_loop.health_check()
        self.assertTrue(any("never ran" in f["detail"] for f in out["findings"]))
        self.assertFalse(any("failing" in f["title"] for f in out["findings"]))

    def test_ticker_runs_tasks_and_one_review_a_day(self) -> None:
        from saleha.server import web_server
        sched = mock.Mock()
        sched.run_due_tasks.return_value = [{"task_id": "t"}]
        with mock.patch("saleha.core.daemons.task_scheduler.task_scheduler", sched), \
                mock.patch("saleha.core.loop.self_loop.daily_review", return_value={"ok": True}) as review:
            day = web_server.tick_once("")
            self.assertNotEqual(day, "")
            self.assertEqual(review.call_count, 1)
            sched.run_due_tasks.assert_called_once_with()
            web_server.tick_once(day)  # same day: tasks again, review not again
            self.assertEqual(review.call_count, 1)
            self.assertEqual(sched.run_due_tasks.call_count, 2)

    def test_ticker_never_raises(self) -> None:
        from saleha.server import web_server
        with mock.patch("saleha.core.daemons.task_scheduler.task_scheduler") as sched:
            sched.run_due_tasks.side_effect = RuntimeError("boom")
            with mock.patch("saleha.core.loop.self_loop.daily_review", side_effect=RuntimeError("boom")):
                self.assertEqual(web_server.tick_once("2099-01-01"), "2099-01-01")

    def test_pip_check_reports_real_packages(self) -> None:
        rows = self_loop._pip_outdated()
        self.assertEqual(len(rows), 1)
        self.assertIn(rows[0]["kind"], ("deps",))
        # Either a real count or an honest failure, never a crash.
        self.assertTrue(rows[0]["title"])

    def test_tools_register(self) -> None:
        reg = ToolRegistry()
        for name in SELFLOOP_TOOLS:
            self.assertIsNotNone(reg.get(name), name)

    def test_frontier_standards_audit_verifies_paradigms(self) -> None:
        findings = self_loop.frontier_standards_audit()
        self.assertGreaterEqual(len(findings), 4)
        titles = [f["title"] for f in findings]
        self.assertTrue(any("Hermes 3 XML Tool Schema" in t for t in titles))
        self.assertTrue(any("Claude Code Harness Invariant" in t for t in titles))
        self.assertTrue(any("Test-Time Verification" in t for t in titles))
        self.assertTrue(any("Trajectory Skill Synthesizer" in t for t in titles))


if __name__ == "__main__":
    unittest.main()
