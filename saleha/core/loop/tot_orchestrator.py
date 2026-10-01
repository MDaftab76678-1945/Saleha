"""
Saleha Core: Tree-of-Thoughts (ToT) Dynamic Branching & Self-Evolving Heuristics Engine

Provides advanced state-space search over code solutions with branching evaluation,
pruning, backtracking, and lifelong learned heuristic distillation.
"""

from __future__ import annotations

import ast
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from saleha.core.harness.sandbox_runner import SandboxRunner
from saleha.core.verification.security_scanner import ASTSecurityScanner


@dataclass
class ThoughtNode:
    node_id: str
    parent_id: Optional[str]
    depth: int
    hypothesis: str
    code_patch: str
    score: float = 0.0
    status: str = "exploring"  # "exploring", "passed", "pruned", "backtracked"
    test_output: str = ""
    heuristics_learned: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "parent_id": self.parent_id,
            "depth": self.depth,
            "hypothesis": self.hypothesis,
            "score": self.score,
            "status": self.status,
            "heuristics_learned": self.heuristics_learned,
        }


@dataclass
class ToTResult:
    success: bool
    final_code: str
    total_nodes_explored: int
    pruned_nodes: int
    winning_path: List[ThoughtNode]
    learned_heuristics: List[str]
    execution_log: List[str] = field(default_factory=list)


class TreeOfThoughtsOrchestrator:
    """State-Space Search Orchestrator using Tree-of-Thoughts & Backtracking."""

    def __init__(self, memory_dir: str = ".saleha",
                 model: str = "qwen2.5-coder:3b", inference=None):
        self.model = model
        # Injected in tests; built lazily so import opens no connection.
        self.inference = inference
        self.memory_dir = Path(memory_dir)
        self.heuristics_file = self.memory_dir / "learned_heuristics.json"
        self.sandbox = SandboxRunner()
        self.security = ASTSecurityScanner()

    def _ensure_storage(self):
        """Creates the memory directory. Called before a write, never on
        construction: the module-level singleton below is built at import
        time, so doing this in __init__ made merely importing this module
        create a .saleha/ directory in whatever the caller's cwd happened
        to be."""
        if not self.memory_dir.exists():
            self.memory_dir.mkdir(parents=True, exist_ok=True)

    def get_learned_heuristics(self) -> List[Dict[str, Any]]:
        try:
            with open(self.heuristics_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def record_learned_heuristic(self, bug_type: str, rule: str, context: str):
        heuristics = self.get_learned_heuristics()
        if not any(h.get("rule") == rule for h in heuristics):
            heuristics.append({
                "id": str(uuid.uuid4())[:8],
                "bug_type": bug_type,
                "rule": rule,
                "context": context
            })
            self._ensure_storage()
            with open(self.heuristics_file, "w", encoding="utf-8") as f:
                json.dump(heuristics, f, indent=2)

    def evaluate_code_node(self, code: str, tests: str) -> Tuple[float, bool, str]:
        """Calculates composite heuristic score: AST (0.3), SAST (0.2), Tests (0.5)."""
        score = 0.0

        # 1. AST Syntax Check (0.3)
        try:
            ast.parse(code)
            score += 0.3
        except SyntaxError as e:
            return 0.0, False, f"SyntaxError: {e}"

        # 2. SAST Security Check (0.2)
        # scan_code returns the findings list. This read `.is_safe` off it, which
        # raised, so the except gave every candidate 0.1 -- eval() scored like clean code.
        try:
            findings = self.security.scan_code(code)
            if not any(f.severity == "HIGH" for f in findings):
                score += 0.2
            else:
                score += 0.1
        except Exception:
            score += 0.1

        # 3. Test Runner Execution (0.5)
        combined_script = f"{code}\n\n# Verification Tests\n{tests}"
        try:
            res = self.sandbox.run_python_code(combined_script, timeout_sec=5)
            if res.success:
                score += 0.5
                return score, True, res.stdout or "All assertions passed cleanly."
            else:
                return score, False, res.stderr or "Assertions failed."
        except Exception as ex:
            return score, False, str(ex)

    def solve_task_with_tot(
        self,
        goal: str,
        initial_code: str,
        test_suite: str,
        max_depth: int = 3,
        branching_factor: int = 3
    ) -> ToTResult:
        """Executes Tree-of-Thoughts exploration over solution space with state backtracking."""
        log: List[str] = [f"[ToT Initialized] Goal: {goal}"]
        nodes: Dict[str, ThoughtNode] = {}
        winning_path: List[ThoughtNode] = []
        pruned_count = 0
        learned_rules: List[str] = []

        # Root Node
        root_id = "root_0"
        root_score, root_pass, root_out = self.evaluate_code_node(initial_code, test_suite)
        root_node = ThoughtNode(
            node_id=root_id,
            parent_id=None,
            depth=0,
            hypothesis="Baseline initial implementation",
            code_patch=initial_code,
            score=root_score,
            status="passed" if root_pass else "exploring",
            test_output=root_out
        )
        nodes[root_id] = root_node

        if root_pass:
            log.append("[ToT Success] Baseline implementation passed all constraints on root evaluation!")
            return ToTResult(
                success=True,
                final_code=initial_code,
                total_nodes_explored=1,
                pruned_nodes=0,
                winning_path=[root_node],
                learned_heuristics=[],
                execution_log=log
            )

        # Priority Queue for Best-First Exploration
        frontier: List[str] = [root_id]

        while frontier:
            # Pop best scoring node
            current_id = max(frontier, key=lambda nid: nodes[nid].score)
            frontier.remove(current_id)
            curr = nodes[current_id]

            if curr.depth >= max_depth:
                curr.status = "pruned"
                pruned_count += 1
                log.append(f"[ToT Pruned] Max depth {max_depth} reached on branch {curr.node_id}")
                continue

            log.append(f"[ToT Expanding] Node {curr.node_id} (Depth {curr.depth}, Score {curr.score:.2f})")

            # Generate k child hypothesis branches
            hypotheses = [
                f"Branch {chr(65 + i)}: {nm}"
                for i, (nm, _) in enumerate(self.BRANCH_STRATEGIES)
            ][:branching_factor]

            for i, hyp in enumerate(hypotheses):
                child_id = f"node_d{curr.depth + 1}_{i}_{str(uuid.uuid4())[:4]}"
                
                # Apply simulated branch patch refinement
                refined_code = self._generate_branch_code(
                    curr.code_patch, i, curr.test_output, goal=goal)
                score, passed, test_out = self.evaluate_code_node(refined_code, test_suite)

                child_node = ThoughtNode(
                    node_id=child_id,
                    parent_id=curr.node_id,
                    depth=curr.depth + 1,
                    hypothesis=hyp,
                    code_patch=refined_code,
                    score=score,
                    status="passed" if passed else "exploring",
                    test_output=test_out
                )
                nodes[child_id] = child_node

                if passed:
                    child_node.status = "passed"
                    # Reconstruct winning path
                    path_ptr = child_node
                    while path_ptr:
                        winning_path.insert(0, path_ptr)
                        path_ptr = nodes.get(path_ptr.parent_id) if path_ptr.parent_id else None

                    rule = f"Invariant: Resolved '{curr.test_output[:60]}' using {hyp}"
                    self.record_learned_heuristic("logic_repair", rule, goal)
                    learned_rules.append(rule)
                    log.append(f"[ToT Solved] Branch {child_id} passed 100% tests with score {score:.2f}!")

                    return ToTResult(
                        success=True,
                        final_code=refined_code,
                        total_nodes_explored=len(nodes),
                        pruned_nodes=pruned_count,
                        winning_path=winning_path,
                        learned_heuristics=learned_rules,
                        execution_log=log
                    )

                if score > curr.score:
                    frontier.append(child_id)
                else:
                    child_node.status = "pruned"
                    pruned_count += 1
                    log.append(f"[ToT Backtrack] Branch {child_id} scored lower ({score:.2f} <= {curr.score:.2f}), pruning.")

        # If loop exhausts without full pass, return best found node
        best_node = max(nodes.values(), key=lambda n: n.score)
        log.append(f"[ToT Complete] Exhausted search. Best candidate score: {best_node.score:.2f}")
        return ToTResult(
            success=False,
            final_code=best_node.code_patch,
            total_nodes_explored=len(nodes),
            pruned_nodes=pruned_count,
            winning_path=[best_node],
            learned_heuristics=[],
            execution_log=log
        )

    # Repair angles. Each branch attacks the failure differently so the three
    # children are genuinely distinct hypotheses rather than one patch applied
    # three times.
    BRANCH_STRATEGIES = [
        ("Boundary and null guards",
         "Fix the failure by handling boundary conditions, empty input and None."),
        ("Algorithmic restructuring",
         "Fix the failure by correcting the core logic or return structure."),
        ("Type and exception handling",
         "Fix the failure by correcting types and handling the raised exception."),
    ]

    def _generate_branch_code(self, base_code: str, branch_idx: int,
                              error_msg: str, goal: str = "") -> str:
        """
        Produce one repaired variant of `base_code` for this branch.

        This used to ignore both `error_msg` and the branch semantics entirely:
        branch 0 prepended a literal `if not True: pass` block, branch 1
        appended a comment, branch 2 called `.strip()`. None of them changed
        behaviour, so a failing test still failed and the "search" only ever
        explored cosmetic variants of the same broken code. The parameter
        `error_msg` was accepted and never read.

        Now the model is asked for a real fix, given the actual error. If it is
        unreachable the ORIGINAL code is returned unchanged -- a no-op variant
        scores the same as its parent and gets pruned, which is the honest
        outcome, rather than a cosmetic edit masquerading as a repair.
        """
        from saleha.core.loop.parallel_solver import extract_code
        from saleha.core.platform.fast_inference import (
            FastInference,
            InferenceRequest,
        )

        name, instruction = self.BRANCH_STRATEGIES[
            branch_idx % len(self.BRANCH_STRATEGIES)]
        engine = getattr(self, "inference", None) or FastInference()

        res = engine.run(InferenceRequest(
            prompt=("This Python code fails its tests. Repair it.\n\n"
                    + ("Goal: " + goal + "\n\n" if goal else "")
                    + "Code:\n```python\n" + (base_code or "") + "\n```\n\n"
                    + "Test failure:\n" + (error_msg or "(no output captured)")[:1200]
                    + "\n\nRepair strategy: " + instruction
                    + "\nReply with the complete fixed code in one ```python "
                      "block and nothing else."),
            model=self.model,
            options={"temperature": 0.2 + 0.2 * branch_idx, "num_predict": 1200},
            tag="branch%d" % branch_idx,
        ), use_cache=False)

        if not res.success:
            return base_code
        fixed = extract_code(res.content)
        return fixed if fixed.strip() else base_code


class _LazyToTOrchestrator:
    """Defers construction until the singleton is actually used.

    Building it at import time constructed a SandboxRunner and an
    ASTSecurityScanner for any process that merely imported
    `saleha.core.loop`, which re-exports this name at module level.
    """

    __slots__ = ("_impl",)

    def __init__(self) -> None:
        self._impl: Optional[TreeOfThoughtsOrchestrator] = None

    def _get(self) -> TreeOfThoughtsOrchestrator:
        if self._impl is None:
            self._impl = TreeOfThoughtsOrchestrator()
        return self._impl

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get(), name)


# Global Singleton ToT Orchestrator
tot_orchestrator = _LazyToTOrchestrator()
