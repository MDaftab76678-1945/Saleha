"""
Saleha Core: Test-Time Compute (TTC) Deliberation & Search Controller.

Implements compute-optimal test-time scaling (2026 Frontier Standard):
1. Difficulty estimation: allocates inference compute adaptively per task.
   - Low: Single-pass greedy execution (zero token bloat).
   - Medium/High: Confidence-Filtered Beam Search (CF-Beam) with PRM priors.
2. Prefix tree expansion: explores divergent reasoning & code synthesis paths.
3. Process-reward early pruning: trims low-confidence branches (<0.30) before test execution.
4. Terminal grounding: physical sandbox verification on candidate leaves.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from saleha.core.alignment.prm_mcts_engine import ProcessRewardModel
from saleha.core.harness.code_executor import CodeExecutor


@dataclass
class SearchNode:
    """A node in the test-time reasoning prefix tree."""

    node_id: str
    depth: int
    code: str
    prm_score: float
    is_terminal: bool = False
    passed_tests: bool = False
    exit_code: int = -1
    diagnostics: List[str] = field(default_factory=list)
    parent_id: Optional[str] = None


@dataclass
class TestTimeSearchResult:
    """Consolidated outcome of test-time compute search."""

    selected_code: str
    success: bool
    difficulty: str
    nodes_explored: int
    nodes_pruned: int
    max_depth_reached: int
    best_prm_score: float
    total_latency_ms: float
    trajectory: List[SearchNode] = field(default_factory=list)


class TestTimeSearchController:
    """
    Test-Time Compute Search Controller.
    Dynamically scales inference compute via Confidence-Filtered Beam Search.
    """

    __test__ = False

    def __init__(
        self,
        prm: Optional[ProcessRewardModel] = None,
        executor: Optional[CodeExecutor] = None,
    ) -> None:
        self.prm = prm or ProcessRewardModel(prune_threshold=0.30)
        self.executor = executor or CodeExecutor()

    def estimate_task_difficulty(self, prompt: str, code_context: str = "") -> str:
        """
        Estimates prompt & codebase difficulty to determine compute allocation.
        Returns: 'LOW' | 'MEDIUM' | 'HIGH'
        """
        prompt_lower = prompt.lower()
        # High difficulty markers: multi-file, concurrency, formal verification, algorithms
        high_markers = (
            "algorithm", "concurrency", "deadlock", "async", "distributed",
            "optimize", "refactor", "parser", "formal", "smt", "tree", "graph"
        )
        if any(m in prompt_lower for m in high_markers) or len(code_context) > 2000:
            return "HIGH"

        # Medium difficulty markers
        medium_markers = ("fix", "implement", "handle", "verify", "test", "class")
        if any(m in prompt_lower for m in medium_markers) or len(code_context) > 400:
            return "MEDIUM"

        return "LOW"

    def allocate_budget(self, difficulty: str) -> Dict[str, int]:
        """Compute-optimal allocation table based on 2026 scaling laws."""
        if difficulty == "HIGH":
            return {"beam_width": 4, "max_depth": 3, "prune_threshold_pct": 30}
        elif difficulty == "MEDIUM":
            return {"beam_width": 2, "max_depth": 2, "prune_threshold_pct": 30}
        else:
            # Low: Single-trajectory greedy decoding
            return {"beam_width": 1, "max_depth": 1, "prune_threshold_pct": 20}

    def run_search(
        self,
        initial_code: str,
        test_harness: str,
        generator_fn: Callable[[str, int], List[str]],
        difficulty: Optional[str] = None,
        task_prompt: str = "",
    ) -> TestTimeSearchResult:
        """
        Executes Confidence-Filtered Beam Search (CF-Beam) over candidate code mutations.
        """
        t0 = time.perf_counter()
        diff = difficulty or self.estimate_task_difficulty(task_prompt, initial_code)
        budget = self.allocate_budget(diff)

        beam_width = budget["beam_width"]
        max_depth = budget["max_depth"]

        root_step = self.prm.evaluate_step(
            step_index=0,
            step_type="root",
            code_fragment=initial_code,
            cumulative_code=initial_code,
        )

        root_node = SearchNode(
            node_id="node_0",
            depth=0,
            code=initial_code,
            prm_score=root_step.prm_score,
            is_terminal=False,
            diagnostics=root_step.diagnostics,
        )

        # Immediate check if root already satisfies tests
        root_res = self.executor.execute(f"{initial_code}\n{test_harness}\n", timeout=5)
        if root_res.success and root_res.exit_code == 0:
            root_node.passed_tests = True
            root_node.exit_code = 0
            return TestTimeSearchResult(
                selected_code=initial_code,
                success=True,
                difficulty=diff,
                nodes_explored=1,
                nodes_pruned=0,
                max_depth_reached=0,
                best_prm_score=root_step.prm_score,
                total_latency_ms=(time.perf_counter() - t0) * 1000.0,
                trajectory=[root_node],
            )

        current_beam: List[SearchNode] = [root_node]
        nodes_explored = 1
        nodes_pruned = 0
        best_node: SearchNode = root_node

        for depth in range(1, max_depth + 1):
            next_candidates: List[SearchNode] = []

            for parent in current_beam:
                # Generate child variations
                children_code = generator_fn(parent.code, depth)

                for idx, child_code in enumerate(children_code):
                    nodes_explored += 1
                    step = self.prm.evaluate_step(
                        step_index=depth,
                        step_type="mutation",
                        code_fragment=child_code,
                        cumulative_code=child_code,
                    )

                    # Confidence Filtering: prune branches below threshold
                    if not step.is_valid or step.prm_score < self.prm.prune_threshold:
                        nodes_pruned += 1
                        continue

                    child_node = SearchNode(
                        node_id=f"node_{depth}_{idx}",
                        depth=depth,
                        code=child_code,
                        prm_score=step.prm_score,
                        parent_id=parent.node_id,
                        diagnostics=step.diagnostics,
                    )

                    # Physical verification check
                    full_code = f"{child_code}\n{test_harness}\n"
                    exec_res = self.executor.execute(full_code, timeout=5)
                    child_node.exit_code = exec_res.exit_code
                    if exec_res.success and exec_res.exit_code == 0:
                        child_node.passed_tests = True
                        child_node.is_terminal = True
                        # Early success termination
                        latency_ms = (time.perf_counter() - t0) * 1000.0
                        return TestTimeSearchResult(
                            selected_code=child_code,
                            success=True,
                            difficulty=diff,
                            nodes_explored=nodes_explored,
                            nodes_pruned=nodes_pruned,
                            max_depth_reached=depth,
                            best_prm_score=child_node.prm_score,
                            total_latency_ms=latency_ms,
                            trajectory=[root_node, child_node],
                        )

                    next_candidates.append(child_node)

            if not next_candidates:
                break

            # Filter beam: retain top beam_width candidates by PRM score
            next_candidates.sort(key=lambda n: n.prm_score, reverse=True)
            current_beam = next_candidates[:beam_width]
            if current_beam and current_beam[0].prm_score > best_node.prm_score:
                best_node = current_beam[0]

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return TestTimeSearchResult(
            selected_code=best_node.code,
            success=best_node.passed_tests,
            difficulty=diff,
            nodes_explored=nodes_explored,
            nodes_pruned=nodes_pruned,
            max_depth_reached=best_node.depth,
            best_prm_score=best_node.prm_score,
            total_latency_ms=latency_ms,
            trajectory=[root_node, best_node],
        )
