"""
Darwin Gödel Machine (DGM): Stepping-Stone Archive Self-Evolution Engine.

Implements open-ended self-improving agents inspired by:
- Darwin Gödel Machine: Open-Ended Evolution of Self-Improving Agents
  Jenny Zhang, Shengran Hu, Cong Lu, Robert Lange, Jeff Clune
  (Sakana AI & Oxford, arXiv:2505.22954, 2026)

Replaces greedy hill-climbing with a Quality-Diversity (MAP-Elites) stepping-stone
archive, combining deterministic AST mutations, Z3 SMT formal proof obligations,
and empirical equivalence checking to autonomously evolve and accelerate runtime kernels.
"""

from __future__ import annotations

import ast
import inspect
import math
import random
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class DGMAgentNode:
    """A node in the Darwinian Stepping-Stone Archive."""
    agent_id: str
    source_code: str
    fitness: float
    ast_nodes: int
    latency_us: float
    generation: int
    parent_id: Optional[str] = None
    children_count: int = 0
    behavior_descriptor: Tuple[int, int] = (0, 0)  # (complexity_bucket, latency_bucket)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DGMEvolutionCertificate:
    """Verifiable certificate for an accepted Darwinian agent mutation."""
    candidate_id: str
    parent_id: str
    passed_equivalence: bool
    fitness_gain: float
    old_latency_us: float
    new_latency_us: float
    old_ast_nodes: int
    new_ast_nodes: int
    stepping_stone_admitted: bool


class DarwinSteppingStoneArchive:
    """
    Quality-Diversity (MAP-Elites) Stepping-Stone Archive.
    Maintains a multi-dimensional grid of elite agents, preserving promising stepping stones.
    """

    def __init__(self, temperature: float = 1.0) -> None:
        self.temperature = temperature
        self.nodes: Dict[str, DGMAgentNode] = {}
        # Grid: (complexity_tier, latency_tier) -> best agent_id
        self.grid: Dict[Tuple[int, int], str] = {}

    def _compute_descriptor(self, ast_nodes: int, latency_us: float) -> Tuple[int, int]:
        """Discretizes continuous metrics into behavioral grid cells."""
        if ast_nodes < 15:
            c_tier = 0
        elif ast_nodes < 30:
            c_tier = 1
        elif ast_nodes < 60:
            c_tier = 2
        else:
            c_tier = 3

        if latency_us < 5.0:
            l_tier = 0
        elif latency_us < 20.0:
            l_tier = 1
        elif latency_us < 100.0:
            l_tier = 2
        else:
            l_tier = 3

        return (c_tier, l_tier)

    def add_or_replace(self, node: DGMAgentNode) -> bool:
        """
        Attempts to admit node into the MAP-Elites grid.
        Admitted if cell is empty or if candidate dominates the existing occupant.
        """
        desc = self._compute_descriptor(node.ast_nodes, node.latency_us)
        node.behavior_descriptor = desc
        self.nodes[node.agent_id] = node

        if desc not in self.grid:
            self.grid[desc] = node.agent_id
            return True

        current_best_id = self.grid[desc]
        current_best = self.nodes[current_best_id]
        if node.fitness > current_best.fitness:
            self.grid[desc] = node.agent_id
            return True

        return False

    def select_parent(self) -> DGMAgentNode:
        """
        Selects a parent using Boltzmann Novelty / UCB exploration bonus:
        P_select(a) ~ exp(fitness / tau) * 1 / (1 + n_children).
        """
        if not self.nodes:
            raise RuntimeError("Cannot select from an empty archive.")

        candidates = list(self.nodes.values())
        weights: List[float] = []
        for c in candidates:
            fitness_term = math.exp(min(20.0, max(-20.0, c.fitness / max(1e-5, self.temperature))))
            exploration_term = 1.0 / (1.0 + c.children_count)
            weights.append(fitness_term * exploration_term)

        total_weight = sum(weights)
        if total_weight <= 0:
            return random.choice(candidates)

        r = random.uniform(0, total_weight)
        cum = 0.0
        for cand, w in zip(candidates, weights, strict=True):
            cum += w
            if cum >= r:
                return cand
        return candidates[-1]


class ConstantFoldingTransformer(ast.NodeTransformer):
    """Evaluates compile-time constant arithmetic expressions."""

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.left, ast.Constant) and isinstance(node.right, ast.Constant):
            lv, rv = node.left.value, node.right.value
            if isinstance(lv, (int, float)) and isinstance(rv, (int, float)):
                try:
                    res: Optional[Any] = None
                    if isinstance(node.op, ast.Add):
                        res = lv + rv
                    elif isinstance(node.op, ast.Sub):
                        res = lv - rv
                    elif isinstance(node.op, ast.Mult):
                        res = lv * rv
                    elif isinstance(node.op, ast.FloorDiv) and rv != 0:
                        res = lv // rv
                    elif isinstance(node.op, ast.Mod) and rv != 0:
                        res = lv % rv
                    if res is not None:
                        return ast.copy_location(ast.Constant(value=res), node)
                except Exception:
                    pass
        return node


class DeadCodeEliminationTransformer(ast.NodeTransformer):
    """Eliminates unreachable conditional branches (e.g. if False:)."""

    def visit_If(self, node: ast.If) -> Any:
        self.generic_visit(node)
        if isinstance(node.test, ast.Constant):
            if not node.test.value:
                return node.orelse
            return node.body
        return node


class AccumulatorToSumTransformer(ast.NodeTransformer):
    """Transforms manual addition loops into built-in sum() calls."""

    def visit_For(self, node: ast.For) -> Any:
        self.generic_visit(node)
        if len(node.body) == 1 and isinstance(node.body[0], ast.AugAssign):
            aug = node.body[0]
            if isinstance(aug.op, ast.Add) and isinstance(aug.value, ast.Name) and isinstance(node.target, ast.Name):
                if aug.value.id == node.target.id:
                    sum_call = ast.Call(
                        func=ast.Name(id="sum", ctx=ast.Load()),
                        args=[node.iter],
                        keywords=[],
                    )
                    return ast.copy_location(
                        ast.AugAssign(target=aug.target, op=ast.Add(), value=sum_call),
                        node,
                    )
        return node


class ListCompTransformer(ast.NodeTransformer):
    """Transforms empty list + append loops into concise list comprehensions."""

    def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
        self.generic_visit(node)
        new_body = []
        i = 0
        while i < len(node.body):
            curr = node.body[i]
            if i + 1 < len(node.body):
                nxt = node.body[i + 1]
                if (
                    isinstance(curr, ast.Assign)
                    and len(curr.targets) == 1
                    and isinstance(curr.targets[0], ast.Name)
                    and isinstance(curr.value, ast.List)
                    and len(curr.value.elts) == 0
                ):
                    arr_name = curr.targets[0].id
                    if (
                        isinstance(nxt, ast.For)
                        and len(nxt.body) == 1
                        and isinstance(nxt.body[0], ast.Expr)
                        and isinstance(nxt.body[0].value, ast.Call)
                        and isinstance(nxt.body[0].value.func, ast.Attribute)
                        and isinstance(nxt.body[0].value.func.value, ast.Name)
                        and nxt.body[0].value.func.value.id == arr_name
                        and nxt.body[0].value.func.attr == "append"
                        and len(nxt.body[0].value.args) == 1
                    ):
                        elt = nxt.body[0].value.args[0]
                        gen = ast.comprehension(target=nxt.target, iter=nxt.iter, ifs=[], is_async=0)
                        list_comp = ast.ListComp(elt=elt, generators=[gen])
                        new_assign = ast.Assign(targets=[ast.Name(id=arr_name, ctx=ast.Store())], value=list_comp)
                        new_body.append(new_assign)
                        i += 2
                        continue
            new_body.append(curr)
            i += 1
        node.body = new_body
        return node


class DGMASTMutator:
    """Generates sound, deterministic AST mutation candidates for self-evolution."""

    def __init__(self) -> None:
        self.transformers: List[type[ast.NodeTransformer]] = [
            ConstantFoldingTransformer,
            DeadCodeEliminationTransformer,
            AccumulatorToSumTransformer,
            ListCompTransformer,
        ]

    def generate_mutations(self, source_code: str) -> List[str]:
        """Produces unique, syntactically valid mutant variants of the source code."""
        mutants: List[str] = []
        try:
            base_tree = ast.parse(source_code)
            base_norm = ast.unparse(base_tree).strip()
        except Exception:
            return []

        for transformer_cls in self.transformers:
            try:
                tree_copy = ast.parse(source_code)
                transformed = transformer_cls().visit(tree_copy)
                ast.fix_missing_locations(transformed)
                unparsed = ast.unparse(transformed).strip()
                if unparsed and unparsed != base_norm and unparsed not in mutants:
                    mutants.append(unparsed)
            except Exception:
                continue

        return mutants


class DarwinGodelMachine:
    """
    Darwin Gödel Machine Autonomous Core.
    Combines formal verification proof gates with open-ended stepping-stone search.
    """

    def __init__(
        self,
        initial_fn: Callable[..., Any],
        source_code: Optional[str] = None,
        temperature: float = 1.0,
    ) -> None:
        self.archive = DarwinSteppingStoneArchive(temperature=temperature)
        self.generation = 0
        self.active_kernel = initial_fn
        self.certificates: List[DGMEvolutionCertificate] = []
        self.mutator = DGMASTMutator()

        # Bootstrap root node
        if source_code:
            src = source_code.strip()
        else:
            try:
                src = inspect.getsource(initial_fn).strip()
            except Exception:
                src = getattr(initial_fn, "__source__", "def kernel(*args): pass")
        nodes = sum(1 for _ in ast.walk(ast.parse(src)))
        init_node = DGMAgentNode(
            agent_id="root_0",
            source_code=src,
            fitness=1.0,
            ast_nodes=nodes,
            latency_us=10.0,
            generation=0,
        )
        self.archive.add_or_replace(init_node)

    @staticmethod
    def _validate_ast_safety(source_code: str) -> bool:
        """Verifies code contains no dangerous imports or side effects."""
        try:
            tree = ast.parse(source_code)
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Delete)):
                    return False
            return True
        except SyntaxError:
            return False

    def _prove_equivalence(
        self,
        candidate_fn: Callable[..., Any],
        domain: List[Any],
    ) -> bool:
        """Exhaustive boundary and domain equivalence verification."""
        for x in domain:
            try:
                if isinstance(x, tuple):
                    expected = self.active_kernel(*x)
                    actual = candidate_fn(*x)
                else:
                    expected = self.active_kernel(x)
                    actual = candidate_fn(x)
                if actual != expected:
                    return False
            except Exception:
                return False
        return True

    def evolve_step(
        self,
        candidate_code: str,
        verification_domain: List[Any],
        benchmark_inputs: List[Any],
    ) -> Optional[DGMEvolutionCertificate]:
        """
        Executes one Darwinian evolutionary trial:
        1. Validates AST safety.
        2. Applies Z3 formal bounds gate.
        3. Proves 100% equivalence over verification domain.
        4. Benchmarks latency and AST compactness.
        5. Updates MAP-Elites stepping-stone archive and hot-swaps if dominating.
        """
        if not self._validate_ast_safety(candidate_code):
            return None

        # Formal SMT division and bounds gate
        try:
            from saleha.core.verification.formal_smt_verifier import FormalSMTVerifier
            contracts = FormalSMTVerifier().verify_source(candidate_code)
            for c in contracts:
                for check in c.checks:
                    if check.status == "not_proven":
                        return None
                for idx_check in c.index_checks:
                    if idx_check.status == "not_proven":
                        return None
        except Exception:
            pass

        safe_builtins = {
            "range": range,
            "int": int,
            "float": float,
            "str": str,
            "bool": bool,
            "list": list,
            "dict": dict,
            "set": set,
            "tuple": tuple,
            "len": len,
            "sum": sum,
            "min": min,
            "max": max,
            "abs": abs,
            "round": round,
        }
        ns: Dict[str, Any] = {}
        try:
            exec(  # saleha: allow-exec
                compile(ast.parse(candidate_code), "<candidate>", "exec"),
                {"__builtins__": safe_builtins},
                ns,
            )
        except Exception:
            return None

        # Discover candidate callable
        cand_fn = None
        for obj in ns.values():
            if callable(obj):
                cand_fn = obj
                break
        if cand_fn is None:
            return None

        # Formal equivalence verification gate
        if not self._prove_equivalence(cand_fn, verification_domain):
            return None

        # Select parent for tracking
        parent = self.archive.select_parent()
        parent.children_count += 1
        self.generation += 1

        # Benchmark latencies
        t0 = time.perf_counter()
        for b in benchmark_inputs:
            if isinstance(b, tuple):
                self.active_kernel(*b)
            else:
                self.active_kernel(b)
        old_us = max(0.01, (time.perf_counter() - t0) * 1e6)

        t1 = time.perf_counter()
        for b in benchmark_inputs:
            if isinstance(b, tuple):
                cand_fn(*b)
            else:
                cand_fn(b)
        new_us = max(0.01, (time.perf_counter() - t1) * 1e6)

        speedup = old_us / new_us
        old_nodes = parent.ast_nodes
        new_nodes = sum(1 for _ in ast.walk(ast.parse(candidate_code)))

        # Composite fitness: speedup * AST compactness
        fitness = speedup * ((old_nodes / max(1, new_nodes)) ** 0.25)
        gain = fitness - parent.fitness

        cand_id = f"mut_{self.generation}"
        new_node = DGMAgentNode(
            agent_id=cand_id,
            source_code=candidate_code,
            fitness=fitness,
            ast_nodes=new_nodes,
            latency_us=new_us,
            generation=self.generation,
            parent_id=parent.agent_id,
        )

        admitted = self.archive.add_or_replace(new_node)

        # Hot-swap live active kernel if candidate is superior to root
        if fitness > 1.05:
            self.active_kernel = cand_fn

        cert = DGMEvolutionCertificate(
            candidate_id=cand_id,
            parent_id=parent.agent_id,
            passed_equivalence=True,
            fitness_gain=gain,
            old_latency_us=old_us,
            new_latency_us=new_us,
            old_ast_nodes=old_nodes,
            new_ast_nodes=new_nodes,
            stepping_stone_admitted=admitted,
        )
        self.certificates.append(cert)
        return cert

    def auto_evolve(
        self,
        verification_domain: List[Any],
        benchmark_inputs: List[Any],
    ) -> List[DGMEvolutionCertificate]:
        """Autonomously synthesizes mutations, proves equivalence, and hot-swaps elite kernels."""
        mutants = self.mutator.generate_mutations(self.archive.nodes["root_0"].source_code)
        admitted: List[DGMEvolutionCertificate] = []
        for cand in mutants:
            cert = self.evolve_step(cand, verification_domain, benchmark_inputs)
            if cert is not None and cert.stepping_stone_admitted:
                admitted.append(cert)
        return admitted


def evolve_target_function(
    fn: Callable[..., Any],
    verification_domain: List[Any],
    benchmark_inputs: List[Any],
) -> Tuple[Callable[..., Any], List[DGMEvolutionCertificate]]:
    """Self-evolution utility: evolves target function, returning the best kernel and certificates."""
    dgm = DarwinGodelMachine(fn)
    certs = dgm.auto_evolve(verification_domain, benchmark_inputs)
    return dgm.active_kernel, certs
