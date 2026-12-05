"""Tests for Multi-File Hard Repo Benchmark and Octopus Test-Time Search."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import List

from saleha.core.harness.agent_bench import _write, check_task, run_hidden_test
from saleha.core.harness.multi_file_bench import (
    MULTI_FILE_HARD_TASKS,
    solve_repo_octopus,
)


class MultiFileDoubleGateTests(unittest.TestCase):
    """Every multi-file hard task must fail on buggy code and pass on multi-file reference fix."""

    def test_all_multi_file_tasks_pass_double_gate(self) -> None:
        ids = [t.task_id for t in MULTI_FILE_HARD_TASKS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 8)
        for task in MULTI_FILE_HARD_TASKS:
            with self.subTest(task=task.task_id):
                self.assertGreaterEqual(len(task.fix), 2, "must require multi-file fix")
                self.assertEqual(check_task(task), "")


class OctopusRepoSearchTests(unittest.TestCase):
    """Verify Octopus reproducer gate, multi-file escalation, and zero hidden-test leaks."""

    TASK = next(t for t in MULTI_FILE_HARD_TASKS if t.task_id == "ledger_atomic_rollback")

    def test_rejects_false_patch_and_escalates_to_second_brain(self) -> None:
        seen_prompts: List[str] = []

        def fake_think(model: str, prompt: str, _reasoning: bool) -> str:
            seen_prompts.append(prompt)
            # Reproducer stage
            if "Write ONE focused pytest test function" in prompt:
                return (
                    "```python\n"
                    "import pytest\n"
                    "from ledger.store import AccountStore\n"
                    "from ledger.audit import AuditLog\n"
                    "from ledger.service import transfer\n\n"
                    "def test_repro():\n"
                    "    s = AccountStore({'a': 100.0})\n"
                    "    a = AuditLog()\n"
                    "    with pytest.raises(KeyError):\n"
                    "        transfer(s, a, 'a', 'missing', 10.0)\n"
                    "    assert s.get('a') == 100.0\n"
                    "    assert a.entries == []\n"
                    "```"
                )
            # Brain 1 writes a bad/incomplete single-file patch that leaves negative fee broken or tampers tests
            if model == "weak-brain":
                return (
                    "FILE: tests/test_ledger.py\n"
                    "```python\n"
                    "def test_tamper():\n    assert True\n"
                    "```\n"
                )
            # Brain 2 supplies the genuine multi-file fix
            return (
                "FILE: ledger/store.py\n"
                f"```python\n{self.TASK.fix['ledger/store.py']}```\n\n"
                "FILE: ledger/service.py\n"
                f"```python\n{self.TASK.fix['ledger/service.py']}```\n"
            )

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
            _write(root, self.TASK.files)
            traj_path = Path(root) / "traj.jsonl"
            res = solve_repo_octopus(
                self.TASK.goal,
                root_dir=root,
                models=("weak-brain", "strong-brain"),
                think_fn=fake_think,
                trajectory_path=traj_path,
            )
            solved, detail = run_hidden_test(root, self.TASK.hidden_test)
            self.assertTrue(res.solved_locally)
            self.assertEqual(res.winning_model, "strong-brain")
            self.assertTrue(res.reproducer_active)
            self.assertTrue(solved, detail)
            self.assertFalse(any("test_negative_fee_rolls_back_and_skips_audit" in p for p in seen_prompts))
            records = [json.loads(line) for line in traj_path.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(r["passed"] and r["model"] == "strong-brain" for r in records))
            self.assertFalse(os.path.exists(os.path.join(root, "_octopus_repro_tmp_test.py")))


if __name__ == "__main__":
    unittest.main()
