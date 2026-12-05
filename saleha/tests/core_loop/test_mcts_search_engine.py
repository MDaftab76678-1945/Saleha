"""
Unit and integration tests for Monte Carlo Tree Search (MCTS) Engine.
Validates UCB1 exploration policy, multi-depth expansion, rollout evaluation, and backpropagation.
"""

from __future__ import annotations

import ast

from saleha.core.loop.mcts_search_engine import MCTSExecutionResult, MCTSNode, MCTSSearchEngine


class TestMCTSSearchEngine:
    def setup_method(self) -> None:
        self.engine = MCTSSearchEngine(max_branches=4, max_depth=1)

    def test_ucb1_policy_unvisited_returns_infinity(self) -> None:
        node = MCTSNode(node_id="leaf_1", code_candidate="x = 1", depth=1)
        assert node.visits == 0
        score = node.ucb1(total_parent_visits=10)
        assert score == float("inf")

    def test_ucb1_policy_visited_computes_tradeoff(self) -> None:
        node = MCTSNode(node_id="leaf_2", code_candidate="x = 2", depth=1, visits=4, total_reward=3.0)
        score = node.ucb1(total_parent_visits=16, exploration_weight=1.414)
        assert 0.0 < score < float("inf")
        # exploitation = 3/4 = 0.75, exploration = 1.414 * sqrt(ln(16)/4) = 1.414 * sqrt(0.693) ~ 1.176
        assert score > 0.75

    def test_single_depth_search_selects_clean_winner(self) -> None:
        res: MCTSExecutionResult = self.engine.search("Implement sorting with binary boundary checks")
        assert res.total_branches_explored == 4
        assert res.passed_branches_count > 0
        assert res.winner_code
        assert res.best_score >= 0.5
        assert res.tree_depth == 1

        # Winner must be valid Python code
        parsed = ast.parse(res.winner_code)
        assert parsed is not None

    def test_multi_depth_mcts_search_expands_tree(self) -> None:
        multi_engine = MCTSSearchEngine(max_branches=3, max_depth=2, iterations=4)
        res: MCTSExecutionResult = multi_engine.search("Implement high performance cache", max_depth=2)
        assert res.total_branches_explored > 3  # Root branches (3) + expanded child nodes
        assert res.tree_depth >= 2
        assert res.winner_code
        assert res.best_score > 0.0

        parsed = ast.parse(res.winner_code)
        assert parsed is not None

    def test_refinement_expansion_and_backpropagation(self) -> None:
        root = MCTSNode(node_id="root", code_candidate="", depth=0)
        child = MCTSNode(
            node_id="child_1",
            code_candidate="""
from typing import Any, Dict
def solve(input_data: Any) -> Dict[str, Any]:
    return {'status': 'SUCCESS', 'result': input_data}
""",
            depth=1,
            parent=root,
        )
        root.children.append(child)

        refinements = self.engine._expand_refinements(child, "Cache lookup")
        assert len(refinements) == 2
        assert child.is_expanded is True

        # Test backpropagation
        self.engine._backpropagate(refinements[0], reward=0.8)
        assert child.visits == 1
        assert child.total_reward == 0.8
        assert root.visits == 1
        assert root.total_reward == 0.8

    def test_search_with_ground_truth_test_suite_passing(self) -> None:
        seed = '''def solve(x):
    return x * 2
'''
        test_suite = "assert solve(5) == 10\nassert solve(0) == 0\n"
        res = self.engine.search(
            task_prompt="Double an integer",
            test_suite=test_suite,
            num_branches=2,
            seed_code=seed,
        )
        assert res.passed_branches_count >= 1
        assert res.winner_code == seed
        assert res.verified_clean is True

    def test_search_with_failing_test_suite_isolates_error(self) -> None:
        seed = '''def solve(x):
    return x + 1
'''
        failing_test = "assert solve(5) == 99999\n"
        res = self.engine.search(
            task_prompt="Multiply by 10",
            test_suite=failing_test,
            num_branches=2,
            seed_code=seed,
        )
        assert res.passed_branches_count == 0
        assert res.verified_clean is False

    def test_mcts_causal_operator_refinement_fixes_code(self) -> None:
        broken_seed = """def solve(x, y):
    return x - y
"""
        test_suite = "assert solve(10, 5) == 15\nassert solve(20, 20) == 40\n"
        engine = MCTSSearchEngine(max_branches=2, max_depth=2, iterations=2)
        res = engine.search(
            task_prompt="Sum two numbers",
            test_suite=test_suite,
            num_branches=2,
            seed_code=broken_seed,
        )
        assert res.passed_branches_count >= 1
        assert res.verified_clean is True
        assert "x + y" in res.winner_code

    def test_prm_step_evaluation_and_scores_tracked(self) -> None:
        seed = '''def solve(x: int) -> int:
    """Computes square."""
    return x * x
'''
        test_suite = "assert solve(4) == 16\n"
        res = self.engine.search(
            task_prompt="Square an integer",
            test_suite=test_suite,
            num_branches=2,
            seed_code=seed,
        )
        assert res.passed_branches_count >= 1
        assert res.best_prm_score >= 0.50
        assert res.winner_code == seed

    def test_prm_early_pruning_on_syntax_errors(self) -> None:
        broken_node = MCTSNode(
            node_id="broken_syntax",
            code_candidate="def solve(x:\n    return x +",
            depth=1,
        )
        reward = self.engine._evaluate_node(broken_node)
        assert reward == 0.0
        assert broken_node.is_pruned is True
        assert broken_node.passed_tests is False
        assert "SyntaxError" in broken_node.test_error

    def test_select_prioritizes_unpruned_branches(self) -> None:
        root = MCTSNode(node_id="root", code_candidate="", depth=0, visits=2, is_expanded=True)
        pruned_child = MCTSNode(node_id="pruned", code_candidate="", depth=1, is_pruned=True, visits=1, total_reward=0.1)
        valid_child = MCTSNode(node_id="valid", code_candidate="", depth=1, is_pruned=False, visits=1, total_reward=0.8)
        root.children.extend([pruned_child, valid_child])

        selected = self.engine._select(root)
        assert selected.node_id == "valid"
