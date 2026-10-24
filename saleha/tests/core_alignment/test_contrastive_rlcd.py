"""Unit tests for Reinforcement Learning from Contrastive Dialogue (RLCD).

Verifies AST perturbation transformations, reward margin evaluation,
and physical verification invariants for contrastive preference pairs.
"""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from saleha.core.alignment.contrastive_rlcd import RLCDGenerator, RLCDPair
from saleha.core.alignment.verifiable_rewards import RewardSignal


class ContrastiveRLCDTests(unittest.TestCase):
    def setUp(self) -> None:
        self.generator = RLCDGenerator(min_margin=0.10)

    def test_rlcd_pair_data_structures(self) -> None:
        """Verifies RLCDPair serialization to dictionary and DPO preference format."""
        pair = RLCDPair(
            pair_id="rlcd_test123",
            prompt="Write a function to square numbers",
            critique="The baseline is missing docstrings and type hints.",
            chosen="def square(x: int) -> int:\n    return x * x\n",
            rejected="def square(x):\n    return x * x\n",
            chosen_reward=0.95,
            rejected_reward=0.70,
            margin_score=0.25,
            verified=True,
            metadata={"source": "unit_test"},
        )

        d = pair.to_dict()
        self.assertEqual(d["pair_id"], "rlcd_test123")
        self.assertEqual(d["margin_score"], 0.25)
        self.assertTrue(d["verified"])

        dpo = pair.to_dpo(language="python", category="math")
        self.assertEqual(dpo.pair_id, "rlcd_test123")
        self.assertEqual(dpo.language, "python")
        self.assertEqual(dpo.category, "math")
        self.assertEqual(dpo.margin_score, 0.25)

    def test_strip_type_annotations_ast(self) -> None:
        """Verifies that _strip_type_annotations cleanly removes types while preserving AST validity."""
        typed_code = (
            "def calculate(a: int, b: float = 1.0) -> float:\n"
            "    res: float = a + b\n"
            "    return res\n"
        )
        untyped = self.generator._strip_type_annotations(typed_code)
        self.assertIsNotNone(untyped)
        assert untyped is not None
        self.assertNotIn("int", untyped)
        self.assertNotIn("float", untyped)
        self.assertNotIn("->", untyped)
        self.assertIn("def calculate(a, b=1.0):", untyped)

    def test_strip_assertions_ast(self) -> None:
        """Verifies that _strip_assertions removes assert statements from function bodies."""
        guarded_code = (
            "def divide(a: int, b: int) -> float:\n"
            "    assert b != 0, 'Zero division'\n"
            "    return a / b\n"
        )
        unguarded = self.generator._strip_assertions(guarded_code)
        self.assertIsNotNone(unguarded)
        assert unguarded is not None
        self.assertNotIn("assert", unguarded)
        self.assertIn("return a / b", unguarded)

    def test_synthesize_pair_from_candidates_success(self) -> None:
        """Verifies pair synthesis when revised candidate exceeds baseline by min_margin."""
        mock_verifier = MagicMock()
        mock_verifier.verify_code.side_effect = [
            RewardSignal(
                hardware_reward=0.85,
                ai_feedback_reward=0.95,
                composite_score=0.90,
                ast_valid=True,
                passed_tests=True,
                execution_time_ms=5.0,
            ),
            RewardSignal(
                hardware_reward=0.60,
                ai_feedback_reward=0.60,
                composite_score=0.60,
                ast_valid=True,
                passed_tests=True,
                execution_time_ms=6.0,
            ),
        ]

        gen = RLCDGenerator(verifier=mock_verifier, min_margin=0.20)
        pair = gen.synthesize_pair_from_candidates(
            prompt="Compute sum",
            baseline_code="def s(a, b): return a + b",
            revised_code="def s(a: int, b: int) -> int:\n    return a + b",
            critique="Add type annotations",
            test_code="assert s(1, 2) == 3",
        )

        self.assertIsNotNone(pair)
        assert pair is not None
        self.assertGreaterEqual(pair.margin_score, 0.20)
        self.assertEqual(pair.chosen_reward, 0.90)
        self.assertEqual(pair.rejected_reward, 0.60)
        self.assertTrue(pair.verified)

    def test_synthesize_pair_rejects_insufficient_margin(self) -> None:
        """Verifies pair synthesis rejects candidates that do not meet min_margin."""
        mock_verifier = MagicMock()
        mock_verifier.verify_code.side_effect = [
            RewardSignal(hardware_reward=0.75, ai_feedback_reward=0.75, composite_score=0.75, ast_valid=True, passed_tests=True),
            RewardSignal(hardware_reward=0.70, ai_feedback_reward=0.70, composite_score=0.70, ast_valid=True, passed_tests=True),
        ]

        gen = RLCDGenerator(verifier=mock_verifier, min_margin=0.20)
        pair = gen.synthesize_pair_from_candidates(
            prompt="Compute sum",
            baseline_code="def s(a, b): return a + b",
            revised_code="def s(a: int, b: int) -> int:\n    return a + b",
            critique="Add type hints",
        )
        self.assertIsNone(pair)

    def test_synthesize_pair_rejects_invalid_ast(self) -> None:
        """Verifies pair synthesis strictly rejects revised code with invalid AST."""
        mock_verifier = MagicMock()
        mock_verifier.verify_code.side_effect = [
            RewardSignal(hardware_reward=0.0, ai_feedback_reward=0.0, composite_score=0.0, ast_valid=False, passed_tests=False),
            RewardSignal(hardware_reward=0.5, ai_feedback_reward=0.5, composite_score=0.5, ast_valid=True, passed_tests=True),
        ]

        gen = RLCDGenerator(verifier=mock_verifier, min_margin=0.10)
        pair = gen.synthesize_pair_from_candidates(
            prompt="Bad code",
            baseline_code="x = 1",
            revised_code="def broken_syntax(",
            critique="Syntax broken",
        )
        self.assertIsNone(pair)


if __name__ == "__main__":
    unittest.main()
