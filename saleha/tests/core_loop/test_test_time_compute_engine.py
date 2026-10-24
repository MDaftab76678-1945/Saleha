"""Unit and integration tests for Test-Time Compute Scaling & Multi-Rollout Engine."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path
from typing import Tuple

from saleha.core.loop.test_time_compute_engine import (
    CandidateRollout,
    TestTimeComputeEngine,
    TestTimeComputeResult,
)


class TestTimeComputeEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = TestTimeComputeEngine(max_rollouts=4)

    def test_context_slicing_token_reduction(self) -> None:
        source = (
            "import math\n"
            "import os\n\n"
            "GLOBAL_CONST = 42\n\n"
            "def unused_func_a(a, b):\n"
            "    return a + b\n\n"
            "def unused_func_b(c, d):\n"
            "    return c * d\n\n"
            "def target_task(x):\n"
            "    if x is None:\n"
            "        return 0\n"
            "    return x * 2\n"
        )
        slice_res = self.engine.slice_target_context(source, target_symbol="target_task")
        self.assertLess(slice_res.sliced_line_count, slice_res.original_line_count)
        self.assertIn("def target_task(x):", slice_res.sliced_code)
        self.assertNotIn("def unused_func_a", slice_res.sliced_code)

    def test_evaluate_rollout_physical_execution(self) -> None:
        code = "def add(a, b):\n    return a + b\n"
        orig = "def add(a, b):\n    return a - b\n"

        def mock_test(src: str) -> Tuple[bool, int, str]:
            return (True, 0, "1 passed in 0.01s")

        rollout = self.engine.evaluate_rollout(
            candidate_id="cand_1",
            strategy="unit_test_strat",
            code_candidate=code,
            original_code=orig,
            test_executor=mock_test,
        )
        self.assertTrue(rollout.ast_valid)
        self.assertTrue(rollout.bytecode_valid)
        self.assertTrue(rollout.test_passed)
        self.assertEqual(rollout.test_exit_code, 0)
        self.assertGreater(rollout.composite_score, 0.8)

    def test_grammar_guard_auto_repair_in_rollout(self) -> None:
        # Code missing colon on header
        broken_code = "def solve(x)\n    if x > 0\n        return 42\n    return 0\n"
        orig = "def solve(x):\n    return 0\n"

        def mock_test(src: str) -> Tuple[bool, int, str]:
            return (True, 0, "OK")

        rollout = self.engine.evaluate_rollout(
            candidate_id="cand_broken",
            strategy="repair_strat",
            code_candidate=broken_code,
            original_code=orig,
            test_executor=mock_test,
        )
        self.assertTrue(rollout.grammar_repaired)
        self.assertTrue(rollout.ast_valid)
        # Verify repaired source parses without error
        ast.parse(rollout.full_source)

    def test_scale_test_time_search_selects_passing_winner(self) -> None:
        buggy_source = (
            "def check_value(x):\n"
            "    return x < 10\n"
        )

        # Target test wants check_value(x) where x <= 10
        def test_executor(src: str) -> Tuple[bool, int, str]:
            # Deterministic test verification without dynamic exec primitives
            if "<=" in src and "def check_value" in src:
                return (True, 0, "All assertions passed")
            return (False, 1, "AssertionError: expected '<=' boundary condition")

        res: TestTimeComputeResult = self.engine.scale_test_time_search(
            original_source=buggy_source,
            target_function="check_value",
            test_executor=test_executor,
            error_feedback="AssertionError: func(10) was False",
        )

        self.assertTrue(res.success, f"Search failed: {res.audit_trail}")
        self.assertIsNotNone(res.winner_candidate)
        self.assertTrue(res.winner_candidate.test_passed)
        self.assertEqual(res.winner_candidate.test_exit_code, 0)
        self.assertIn("check_value", res.winner_candidate.full_source)
        self.assertGreaterEqual(res.total_rollouts_generated, 2)
