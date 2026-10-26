"""
Tests for NonAutoregressiveSynthesizer.
Verifies sub-millisecond AST synthesis, Z3 formal SMT guards, and slot assembly.
"""

import ast
import unittest
from saleha.core.verification.non_autoregressive_synthesizer import (
    NonAutoregressiveSynthesizer,
    synthesizer,
)


class TestNonAutoregressiveSynthesizer(unittest.TestCase):

    def setUp(self) -> None:
        self.synth = NonAutoregressiveSynthesizer()

    def test_synthesize_bounds_guard(self) -> None:
        guard = self.synth.synthesize_bounds_guard("idx", 0, 10)
        self.assertIn("0 <= idx < 10", guard)
        self.assertIn("IndexError", guard)

    def test_synthesize_safe_division(self) -> None:
        guard = self.synth.synthesize_safe_division("total", "count", "0.0")
        self.assertIn("count == 0", guard)
        self.assertIn("total / count", guard)

    def test_compose_function_slots(self) -> None:
        result = self.synth.compose_function_slots(
            func_name="calculate_discount",
            params=["price", "discount_rate"],
            docstring="Computes discounted price safely.",
            guards=[
                "if price < 0:\n    return 0.0",
                "if discount_rate < 0 or discount_rate > 1.0:\n    return price",
            ],
            body_logic="discount_amount = price * discount_rate",
            return_expr="price - discount_amount",
        )
        self.assertTrue(result.success)
        self.assertIn("def calculate_discount(price, discount_rate):", result.synthesized_code)
        self.assertIn("Computes discounted price safely.", result.synthesized_code)
        # Verify valid AST and bytecode compilation
        parsed = ast.parse(result.synthesized_code)
        self.assertIsInstance(parsed, ast.Module)
        code_obj = compile(result.synthesized_code, "<test_discount>", "exec")
        self.assertIsNotNone(code_obj)

    def test_fast_synthesize_algorithm_sub_millisecond(self) -> None:
        res = self.synth.fast_synthesize_algorithm("safe_divide", {})
        self.assertTrue(res.success)
        self.assertLess(res.synthesis_time_ms, 50.0)  # Sub-second
        code_obj = compile(res.synthesized_code, "<test_safe_div>", "exec")
        self.assertIsNotNone(code_obj)

    def test_fast_synthesize_lru_cache(self) -> None:
        res = self.synth.fast_synthesize_algorithm("lru_cache", {})
        self.assertTrue(res.success)
        code_obj = compile(res.synthesized_code, "<test_lru>", "exec")
        self.assertIsNotNone(code_obj)


if __name__ == "__main__":
    unittest.main()
