"""Tests for saleha.core.daemons.continuous_learning_daemon."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from saleha.core.alignment import RLHFStore
from saleha.core.daemons.continuous_learning_daemon import (
    ContinuousLearningDaemon,
    DaemonCycleResult,
)


class ContinuousLearningDaemonTests(unittest.TestCase):
    def test_is_system_idle_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            daemon = ContinuousLearningDaemon(
                repo_root=Path(tmp),
                export_dir=Path(tmp) / "dpo",
            )
            with mock.patch.dict(os.environ, {"SALEHA_FORCE_IDLE": "1"}):
                self.assertTrue(daemon.is_system_idle())
            with mock.patch.dict(os.environ, {"SALEHA_FORCE_IDLE": "0", "SALEHA_TEST_MODE": "1"}):
                self.assertTrue(daemon.is_system_idle())

    def test_find_untested_core_modules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            core_dir = tmp_path / "saleha" / "core"
            tests_dir = tmp_path / "saleha" / "tests"
            core_dir.mkdir(parents=True, exist_ok=True)
            tests_dir.mkdir(parents=True, exist_ok=True)

            # module_a has test_module_a.py, module_b does not
            (core_dir / "module_a.py").write_text("x = 1\n", encoding="utf-8")
            (core_dir / "module_b.py").write_text("y = 2\n", encoding="utf-8")
            (tests_dir / "test_module_a.py").write_text("def test_a(): pass\n", encoding="utf-8")

            daemon = ContinuousLearningDaemon(
                repo_root=tmp_path,
                export_dir=tmp_path / "dpo",
            )
            untested = daemon.find_untested_core_modules()
            self.assertEqual(untested, ["module_b"])

    def test_execute_single_cycle_busy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            daemon = ContinuousLearningDaemon(
                repo_root=Path(tmp),
                export_dir=Path(tmp) / "dpo",
            )
            with mock.patch.object(daemon, "is_system_idle", return_value=False):
                res = daemon.execute_single_cycle()
                self.assertFalse(res.idle_detected)
                self.assertIn("System is busy", res.actions_taken[0])

    def test_execute_single_cycle_idle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = mock.Mock(spec=RLHFStore)
            store.get_summary.return_value = {"total_contrastive_pairs": 0}
            daemon = ContinuousLearningDaemon(
                repo_root=Path(tmp),
                rlhf_store=store,
                export_dir=Path(tmp) / "dpo",
            )
            with mock.patch.object(daemon, "is_system_idle", return_value=True):
                res = daemon.execute_single_cycle()
                self.assertTrue(res.idle_detected)
                self.assertEqual(len(daemon.history), 1)
                self.assertGreaterEqual(res.duration_ms, 0.0)


if __name__ == "__main__":
    unittest.main()
