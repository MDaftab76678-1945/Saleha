"""Tests for closed-loop agentic self-repair in benchmark harness."""

from __future__ import annotations

import unittest
from unittest import mock

from saleha.core.harness.real_task_bench import Task, extract_code, run_benchmark


class AgenticRepairBenchTest(unittest.TestCase):
    def test_extract_code_autopatches_missing_imports(self) -> None:
        raw_output = """
```python
def min_meeting_rooms(intervals):
    heap = []
    heapq.heappush(heap, 1)
    q = deque([1, 2])
    return len(heap)
```
"""
        code = extract_code(raw_output)
        self.assertIn("import heapq", code)
        self.assertIn("from collections import deque", code)
        self.assertIn("def min_meeting_rooms", code)

    def test_run_benchmark_without_repairs_records_failure(self) -> None:
        dummy_task = Task(
            task_id="test_fixable",
            prompt="Write a function add_two(x) that returns x + 2",
            test="assert add_two(3) == 5\nassert add_two(0) == 2\n",
            wrong_impl="def add_two(x): return x + 1\n",
        )

        with mock.patch("saleha.core.harness.real_task_bench.generate") as mock_gen:
            # Model returns buggy code (x + 10)
            mock_gen.return_value = "def add_two(x): return x + 10\n"
            report = run_benchmark(tasks=[dummy_task], max_repairs=0)
            self.assertEqual(report.passed, 0)
            self.assertEqual(report.total, 1)
            self.assertFalse(report.outcomes[0].passed)
            self.assertEqual(mock_gen.call_count, 1)

    def test_run_benchmark_with_repairs_succeeds_on_physical_rerun(self) -> None:
        dummy_task = Task(
            task_id="test_fixable_loop",
            prompt="Write a function add_two(x) that returns x + 2",
            test="assert add_two(3) == 5\nassert add_two(0) == 2\n",
            wrong_impl="def add_two(x): return x + 1\n",
        )

        with mock.patch("saleha.core.harness.real_task_bench.generate") as mock_gen:
            # Attempt 0: buggy implementation
            # Attempt 1 (repair prompt): corrected implementation
            mock_gen.side_effect = [
                "def add_two(x): return x + 10\n",
                "def add_two(x): return x + 2\n",
            ]
            report = run_benchmark(tasks=[dummy_task], max_repairs=2)
            self.assertEqual(report.passed, 1)
            self.assertEqual(report.total, 1)
            self.assertTrue(report.outcomes[0].passed)
            self.assertEqual(mock_gen.call_count, 2)


if __name__ == "__main__":
    unittest.main()
