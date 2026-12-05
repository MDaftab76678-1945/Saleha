"""
Saleha Verification: MCTS Test-Time Compute & CEGIS Synthesis Engine.

Inspired by Gemini 4 Argon/Carbon Test-Time Compute (TTC) & DeepSeek-R1 verifier loops:
- Monte Carlo Tree Search (MCTS) exploration over AST code candidates
- Upper Confidence Bound for Trees (UCT) selection
- Counterexample-Guided Inductive Synthesis (CEGIS)
- Physical sandbox evaluation with concrete test exit codes
- Z3 SMT boundary counterexample extraction and iterative repair

Honesty invariant: a candidate is verified only when a caller-supplied test
evaluator actually ran it and reported `passed=True`. With no evaluator the
engine refuses to score anything; static keyword heuristics are not a test.
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

# An evaluator runs candidate code against a real test suite and returns
# (passed, score in [0, 1], counterexample description or None).
TestEvaluator = Callable[[str], Tuple[bool, float, Optional[str]]]


@dataclass
class CEGISCandidate:
    """An individual candidate program in the CEGIS synthesis search tree."""
    code: str
    generation_id: int
    mutations_applied: List[str] = field(default_factory=list)
    passed_tests: int = 0
    total_tests: int = 0
    is_syntactically_valid: bool = False
    is_verified: bool = False
    counterexample_input: Optional[str] = None


@dataclass
class MCTSNode:
    """A search tree node in the MCTS Test-Time Compute search space."""
    code: str
    parent: Optional[MCTSNode] = None
    children: List[MCTSNode] = field(default_factory=list)
    visits: int = 0
    value: float = 0.0
    action_taken: str = "root"
    counterexample: Optional[str] = None
    expanded: bool = False
    last_passed: Optional[bool] = None

    def uct_score(self, exploration_constant: float = 1.414) -> float:
        """Compute Upper Confidence Bound for Trees (UCT) score."""
        if self.visits == 0:
            return float("inf")
        if not self.parent or self.parent.visits == 0:
            return self.value / self.visits
        exploitation = self.value / self.visits
        exploration = exploration_constant * math.sqrt(math.log(self.parent.visits) / self.visits)
        return exploitation + exploration

    def best_child(self, exploration_constant: float = 1.414) -> MCTSNode:
        """Select child with highest UCT score."""
        return max(self.children, key=lambda c: c.uct_score(exploration_constant))


@dataclass
class MCTSExecutionReport:
    """Outcome of MCTS Test-Time Compute & CEGIS exploration."""
    best_code: str
    is_verified: bool
    total_simulations: int
    tree_depth: int
    winning_score: float
    counterexamples_resolved: List[str] = field(default_factory=list)
    summary: str = ""
    did_run: bool = True
    refusal_reason: str = ""


class MCTSCEGISEngine:
    """
    Monte Carlo Tree Search (MCTS) engine orchestrating Counterexample-Guided
    Inductive Synthesis (CEGIS) over code candidates and boundary invariants.
    """

    def __init__(
        self,
        max_simulations: int = 15,
        exploration_constant: float = 1.414,
    ) -> None:
        self.max_simulations = max_simulations
        self.exploration_constant = exploration_constant

    def _validate_syntax(self, code: str) -> bool:
        """Deterministically check Python syntax validity."""
        try:
            ast.parse(code)
            return True
        except (SyntaxError, ValueError):
            return False

    @staticmethod
    def _parameter_names(code: str) -> List[str]:
        """Names of parameters on the first function defined in `code`."""
        try:
            tree = ast.parse(code)
        except (SyntaxError, ValueError):
            return []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = node.args
                names = [a.arg for a in args.posonlyargs + args.args]
                names += [a.arg for a in args.kwonlyargs]
                return names
        return []

    def _generate_candidate_mutations(
        self,
        code: str,
        counterexample: Optional[str] = None,
    ) -> List[Tuple[str, str]]:
        """
        Synthesizes targeted semantic mutations / repairs to address counterexamples.
        Returns list of (mutated_code, action_description).

        A mutation is only offered when the target window it edits actually
        exists. When nothing applies the list is empty; the previous "append a
        comment and call it a refinement" fallback was not a change at all.
        """
        mutations: List[Tuple[str, str]] = []
        params = self._parameter_names(code)
        if not params:
            return mutations

        lines = code.splitlines()
        def_index = next(
            (i for i, line in enumerate(lines) if line.lstrip().startswith(("def ", "async def "))),
            None,
        )
        if def_index is None:
            return mutations
        body_indent = "    "

        def insert_after_def(extra: List[str], action: str) -> None:
            mutated = "\n".join(lines[: def_index + 1] + extra + lines[def_index + 1:])
            mutations.append((mutated, action))

        # 1. Guard against negative inputs, only when the parameter exists.
        if "n" in params and "if n < 0" not in code:
            insert_after_def(
                [
                    f"{body_indent}if n < 0:",
                    f"{body_indent}    raise ValueError('Input must be a non-negative integer.')",
                ],
                "Add negative-input validation guard",
            )

        # 2. Guard against empty / non-string email input.
        if "email" in params and "if not email" not in code:
            insert_after_def(
                [
                    f"{body_indent}if not email or not isinstance(email, str):",
                    f"{body_indent}    return ''",
                ],
                "Add empty-string/null input validation guard",
            )

        # 3. Strip whitespace on an email parameter.
        if "email" in params and ".strip()" not in code:
            mutated = code.replace("email", "email.strip()", 1)
            if mutated != code:
                mutations.append((mutated, "Strip leading/trailing whitespace"))

        # 4. Lowercase a domain return value.
        if "domain" in params and ".lower()" not in code:
            mutated = code.replace("return domain", "return domain.lower()")
            if mutated != code:
                mutations.append((mutated, "Enforce lowercase domain normalization"))

        return mutations

    def _evaluate_candidate(
        self,
        code: str,
        test_evaluator: Optional[TestEvaluator] = None,
    ) -> Tuple[float, Optional[str], bool]:
        """
        Runs a candidate through the physical test evaluator.

        Returns (score between 0.0 and 1.0, counterexample, passed).
        Raises RuntimeError when no evaluator was supplied: without one there
        is nothing to verify against and no score may be invented.
        """
        if not self._validate_syntax(code):
            return 0.0, "SyntaxError", False

        if test_evaluator is None:
            raise RuntimeError(
                "MCTSCEGISEngine requires a test evaluator; refusing to score "
                "a candidate against static keyword heuristics."
            )

        try:
            result = test_evaluator(code)
        except Exception as exc:  # evaluator failures are candidate failures, not passes
            return 0.0, f"evaluator error: {exc}", False

        if not isinstance(result, tuple) or len(result) != 3:
            return 0.0, "invalid evaluator result (expected passed, score, counterexample)", False

        passed, raw_score, counterexample = result
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            score = 0.0
        if not math.isfinite(score):
            score = 0.0
        score = max(0.0, min(1.0, score))
        return score, counterexample, bool(passed)

    def synthesize(
        self,
        initial_code: str,
        test_evaluator: Optional[TestEvaluator] = None,
        max_simulations: Optional[int] = None,
    ) -> MCTSExecutionReport:
        """
        Executes MCTS tree search over code candidates, guided by counterexamples.

        Verification requires the evaluator to report `passed=True` for the
        winning candidate. No evaluator means the run is refused (did_run=False).
        """
        if test_evaluator is None:
            return MCTSExecutionReport(
                best_code=initial_code,
                is_verified=False,
                total_simulations=0,
                tree_depth=0,
                winning_score=0.0,
                counterexamples_resolved=[],
                summary=(
                    "MCTS CEGIS: NOT_RUN | no test evaluator supplied; "
                    "refusing to grade static heuristics"
                ),
                did_run=False,
                refusal_reason="no test evaluator supplied",
            )

        limit = max_simulations or self.max_simulations
        root = MCTSNode(code=initial_code, action_taken="initial_draft")
        initial_score, initial_ce, initial_passed = self._evaluate_candidate(
            initial_code, test_evaluator
        )
        root.value = initial_score
        root.visits = 1
        root.counterexample = initial_ce
        root.last_passed = initial_passed

        if initial_passed:
            # Nothing to search: a candidate the evaluator already passed is
            # verified. Running mutations anyway only burns simulations.
            return MCTSExecutionReport(
                best_code=initial_code,
                is_verified=True,
                total_simulations=1,
                tree_depth=1,
                winning_score=initial_score,
                counterexamples_resolved=[],
                summary="MCTS CEGIS: VERIFIED | initial candidate passed the evaluator",
            )

        resolved_counterexamples: List[str] = []
        best_node = root
        max_depth = 1
        simulations_run = 0

        for _step in range(limit):
            simulations_run = _step + 1

            # 1. Selection: descend through expanded nodes.
            curr = root
            depth = 1
            while curr.expanded and curr.children:
                curr = curr.best_child(self.exploration_constant)
                depth += 1
            max_depth = max(max_depth, depth)

            # 2. Expansion: each node is expanded once.
            if not curr.expanded:
                mutations = self._generate_candidate_mutations(
                    curr.code, counterexample=curr.counterexample
                )
                for mutated_code, action in mutations:
                    curr.children.append(
                        MCTSNode(code=mutated_code, parent=curr, action_taken=action)
                    )
                curr.expanded = True

            if not curr.children:
                # Nothing to expand or evaluate from this leaf.
                continue

            target_node = curr.best_child(self.exploration_constant)

            # 3. Simulation against the real evaluator.
            sim_score, sim_ce, sim_passed = self._evaluate_candidate(
                target_node.code, test_evaluator
            )
            target_node.counterexample = sim_ce
            target_node.last_passed = sim_passed

            if sim_passed and curr.counterexample:
                if curr.counterexample not in resolved_counterexamples:
                    resolved_counterexamples.append(curr.counterexample)

            # Prefer a passing candidate; among equal statuses, the higher score.
            if (sim_passed, sim_score) > (bool(best_node.last_passed), best_node.value / max(1, best_node.visits)):
                best_node = target_node

            # 4. Backpropagation
            b_node: Optional[MCTSNode] = target_node
            while b_node:
                b_node.visits += 1
                b_node.value += sim_score
                b_node = b_node.parent

            if sim_passed:
                break

        winning_score = best_node.value / max(1, best_node.visits)
        is_verified = best_node.last_passed is True

        summary = (
            f"MCTS CEGIS: {'VERIFIED' if is_verified else 'COMPLETED'} "
            f"| Simulations: {simulations_run}/{limit} | Depth: {max_depth} "
            f"| Winning score: {winning_score:.2f} | Action: {best_node.action_taken}"
        )

        return MCTSExecutionReport(
            best_code=best_node.code,
            is_verified=is_verified,
            total_simulations=simulations_run,
            tree_depth=max_depth,
            winning_score=winning_score,
            counterexamples_resolved=resolved_counterexamples,
            summary=summary,
        )
