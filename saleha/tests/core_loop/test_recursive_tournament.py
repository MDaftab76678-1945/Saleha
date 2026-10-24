"""Tests for Recursive Tournament Voting (RTV) and Test-Time Search Engine."""

from __future__ import annotations

import unittest

from saleha.core.loop.recursive_tournament import (
    ASTMetricsAnalyzer,
    RecursiveTournamentEngine,
    RecursiveTournamentJudge,
    TournamentContender,
)


class TestRecursiveTournament(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = RecursiveTournamentEngine()

    def test_ast_complexity_calculation(self) -> None:
        simple_code = "def add(a: int, b: int) -> int:\n    return a + b\n"
        ok, comp, errs = ASTMetricsAnalyzer.calculate_cyclomatic_complexity(simple_code)
        self.assertTrue(ok)
        self.assertEqual(comp, 1)
        self.assertEqual(len(errs), 0)

        complex_code = """
def process(items: list, flag: bool) -> list:
    out = []
    if flag:
        for x in items:
            if x > 0:
                out.append(x)
            else:
                out.append(0)
    return out
"""
        ok2, comp2, _ = ASTMetricsAnalyzer.calculate_cyclomatic_complexity(complex_code)
        self.assertTrue(ok2)
        self.assertGreater(comp2, 2)

    def test_contender_evaluation_valid_syntax_and_prm(self) -> None:
        code = """
def compute_area(radius: float) -> float:
    \"\"\"Calculates circle area.\"\"\"
    assert radius >= 0.0, "Radius must be non-negative"
    import math
    return math.pi * (radius ** 2)
"""
        contender = self.engine.evaluate_contender(
            candidate_id="c_valid",
            code=code,
            strategy="idiomatic",
        )
        self.assertTrue(contender.syntax_valid)
        self.assertTrue(contender.security_clean)
        self.assertGreater(contender.prm_score, 0.4)
        self.assertEqual(contender.cyclomatic_complexity, 1)

    def test_judge_prioritizes_physically_passing_code(self) -> None:
        c1 = TournamentContender(
            candidate_id="c_pass",
            code="def f(x):\n    return x + 1\n",
            syntax_valid=True,
            security_clean=True,
            tests_passed=True,
            exit_code=0,
            composite_score=1.5,
        )
        c2 = TournamentContender(
            candidate_id="c_fail",
            code="def f(x):\n    return x - 1\n",
            syntax_valid=True,
            security_clean=True,
            tests_passed=False,
            exit_code=1,
            composite_score=0.9,
        )

        match = RecursiveTournamentJudge.judge_match(c1, c2, round_number=1)
        self.assertEqual(match.winner_id, "c_pass")
        self.assertIn("Physical verification", match.reason)

        # Inverse order
        match_inv = RecursiveTournamentJudge.judge_match(c2, c1, round_number=1)
        self.assertEqual(match_inv.winner_id, "c_pass")

    def test_judge_disqualifies_security_violations(self) -> None:
        c_clean = TournamentContender(
            candidate_id="c_clean",
            code="def safe():\n    return 42\n",
            syntax_valid=True,
            security_clean=True,
            composite_score=0.7,
        )
        c_unsafe = TournamentContender(
            candidate_id="c_unsafe",
            code="import os\nos.system('echo dangerous')\n",
            syntax_valid=True,
            security_clean=False,
            security_violations=["Forbidden module import: 'os'"],
            composite_score=0.1,
        )

        match = RecursiveTournamentJudge.judge_match(c_clean, c_unsafe, round_number=1)
        self.assertEqual(match.winner_id, "c_clean")
        self.assertIn("Security audit", match.reason)

    def test_full_recursive_tournament_bracket_progression(self) -> None:
        candidates = [
            ("cand_1", "def solve(n: int) -> int:\n    return n * 1\n"),
            ("cand_2", "def solve(n: int) -> int:\n    return n * 2\n"),
            ("cand_3", "def solve(n: int) -> int:\n    return n * 3\n"),
            ("cand_4", "def solve(n: int) -> int:\n    return n * 4\n"),
            ("cand_5", "def solve(n: int) -> int:\n    return n * 5\n"),
            ("cand_6", "def solve(n: int) -> int:\n    return n * 6\n"),
            ("cand_7", "def solve(n: int) -> int:\n    return n * 7\n"),
            ("cand_8", "def solve(n: int) -> int:\n    return n * 8\n"),
        ]
        # Only cand_4 satisfies the test suite
        test_suite = "assert solve(10) == 40\n"

        res = self.engine.run_tournament(
            problem="Calculate quadruple",
            candidates=candidates,
            test_suite=test_suite,
        )

        self.assertEqual(res.total_contenders, 8)
        self.assertEqual(res.total_rounds, 3)
        self.assertEqual(len(res.matches), 7)  # 4 + 2 + 1 = 7 matches in an 8-bracket
        self.assertEqual(res.winner.candidate_id, "cand_4")
        self.assertTrue(res.passed_verification)

    def test_tiebreaker_prefers_lower_complexity(self) -> None:
        c_simple = TournamentContender(
            candidate_id="simple",
            code="x = 1\n",
            syntax_valid=True,
            security_clean=True,
            cyclomatic_complexity=1,
            composite_score=0.8,
        )
        c_complex = TournamentContender(
            candidate_id="complex",
            code="x = 1 if True else 0\n",
            syntax_valid=True,
            security_clean=True,
            cyclomatic_complexity=3,
            composite_score=0.8,
        )

        match = RecursiveTournamentJudge.judge_match(c_simple, c_complex, round_number=1)
        self.assertEqual(match.winner_id, "simple")
        self.assertIn("lower complexity", match.reason)

    def test_mcts_refinement_fixes_boundary_case(self) -> None:
        # Candidate lacks a None check that the test suite requires
        base_code = """
def double_val(val: int) -> int:
    return val * 2
"""
        test_suite = """
try:
    double_val(None)
    assert False, "Should have raised ValueError"
except ValueError:
    pass

assert double_val(5) == 10
"""
        # Run tournament with 1 candidate that initially fails because double_val(None) causes TypeError
        res = self.engine.run_tournament(
            problem="Double value with validation",
            candidates=[("cand_unvalidated", base_code)],
            test_suite=test_suite,
        )

        self.assertGreaterEqual(res.mcts_refinements_attempted, 1)
        self.assertTrue(res.passed_verification)
        self.assertIn("cand_unvalidated_mcts_r1", res.winner.candidate_id)
        self.assertIn("if val is None", res.winner.code)
