"""
Tests for Test-Time Compute (TTC) Search Controller.

Verifies:
- Difficulty estimation and adaptive budget allocation
- Confidence-Filtered Beam Search (CF-Beam)
- PRM early pruning of defective AST branches
- Physical terminal execution and early termination
"""

from __future__ import annotations

import unittest
from typing import List

from saleha.core.alignment.test_time_search import TestTimeSearchController


class TestTimeSearchControllerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = TestTimeSearchController()

    def test_difficulty_estimation_and_budget_allocation(self) -> None:
        low_diff = self.controller.estimate_task_difficulty("print hello world")
        self.assertEqual(low_diff, "LOW")
        b_low = self.controller.allocate_budget(low_diff)
        self.assertEqual(b_low["beam_width"], 1)

        high_diff = self.controller.estimate_task_difficulty("Optimize distributed concurrency algorithm")
        self.assertEqual(high_diff, "HIGH")
        b_high = self.controller.allocate_budget(high_diff)
        self.assertEqual(b_high["beam_width"], 4)

    def test_early_success_termination_depth_1(self) -> None:
        initial_code = "def get_pi() -> float:\n    return 0.0\n"
        test_harness = "assert get_pi() == 3.14159\n"

        def mock_generator(code: str, depth: int) -> List[str]:
            # Generate 2 candidates: one wrong, one correct
            return [
                "def get_pi() -> float:\n    return 3.0\n",
                "def get_pi() -> float:\n    return 3.14159\n",
            ]

        result = self.controller.run_search(
            initial_code=initial_code,
            test_harness=test_harness,
            generator_fn=mock_generator,
            difficulty="MEDIUM",
        )

        self.assertTrue(result.success)
        self.assertIn("3.14159", result.selected_code)
        self.assertEqual(result.max_depth_reached, 1)

    def test_confidence_filtering_prunes_invalid_syntax(self) -> None:
        initial_code = "def compute() -> int:\n    return 1\n"
        test_harness = "assert compute() == 10\n"

        def mock_generator(code: str, depth: int) -> List[str]:
            # Candidate 1: syntax error (must be pruned by PRM)
            # Candidate 2: clean but failing
            return [
                "def compute() -> :::\n",
                "def compute() -> int:\n    return 5\n",
            ]

        result = self.controller.run_search(
            initial_code=initial_code,
            test_harness=test_harness,
            generator_fn=mock_generator,
            difficulty="LOW",
        )

        # Candidate 1 was pruned due to invalid AST
        self.assertGreaterEqual(result.nodes_pruned, 1)


if __name__ == "__main__":
    unittest.main()

