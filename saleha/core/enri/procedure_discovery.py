"""COSMIC-REA Beyond Model-Centric Intelligence: Zero-LLM Procedure Discovery.

Implements the non-neural computational core from ENRI Foundational Research v0.2:
1. Dynamic State Field: Psi_i = (a_i, m_i, c_i, tau_i, rho_i) tracking activation,
   memory payload, confidence, temporal history, and relational coupling.
2. ZeroLLMProcedureSynthesizer: Induces new executable Python AST procedures from
   input-output examples with ZERO external LLM calls, bounded by ResourceBudget.
3. PEPE-Driven Structural Evolution & Hierarchical Topology Reuse: Failed attempts
   drive targeted structural changes (constant expansion, guard branching, DNA depth
   mutation), while solved tasks persist reusable procedures in TopologyEngine +
   AdaptiveMemory so deeper composite tasks succeed within tight compute limits.
4. Reproducible Model A (Static) vs Model B (Unconstrained) vs Model C (Verified
   Co-Evolution) ablation benchmark (Experiment E12).
"""

from __future__ import annotations

import ast
import math
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from saleha.core.enri.enri_simulator import ENRISimulator
from saleha.core.enri.recursive_evaluator import ErrorClass
from saleha.core.enri.resource_controller import ResourceBudget, ResourceBudgetExceeded


@dataclass
class StateFieldRegion:
    """Psi_i = (a_i, m_i, c_i, tau_i, rho_i) dynamic field node."""

    region_id: str
    activation: float = 0.0
    memory: Any = None
    confidence: float = 0.5
    temporal_history: list[float] = field(default_factory=list)
    relations: dict[str, float] = field(default_factory=dict)


class DynamicStateField:
    """Coupled informational state field Psi(x, t) across conceptual regions."""

    def __init__(self, decay_rate: float = 0.15) -> None:
        self.decay_rate = max(0.0, min(0.95, float(decay_rate)))
        self.regions: dict[str, StateFieldRegion] = {}

    def observe(
        self,
        region_id: str,
        *,
        activation: float,
        memory: Any = None,
        confidence: float = 0.8,
        timestamp: float = 0.0,
    ) -> StateFieldRegion:
        reg = self.regions.get(region_id)
        if reg is None:
            reg = StateFieldRegion(region_id=region_id)
            self.regions[region_id] = reg
        reg.activation = max(0.0, min(1.0, float(activation)))
        if memory is not None:
            reg.memory = memory
        reg.confidence = max(0.0, min(1.0, float(confidence)))
        reg.temporal_history.append(float(timestamp))
        return reg

    def couple(
        self, source_id: str, target_id: str, weight: float, timestamp: float = 0.0
    ) -> None:
        src = self.regions.get(source_id) or self.observe(
            source_id, activation=0.5, timestamp=timestamp
        )
        tgt = self.regions.get(target_id) or self.observe(
            target_id, activation=0.2, timestamp=timestamp
        )
        src.relations[target_id] = float(weight)
        delta_t = 0.0
        if src.temporal_history and tgt.temporal_history:
            delta_t = max(0.0, abs(timestamp - tgt.temporal_history[-1]))
        propagated = src.activation * float(weight) * math.exp(-self.decay_rate * delta_t)
        tgt.activation = max(0.0, min(1.0, tgt.activation + 0.5 * propagated))
        tgt.confidence = max(0.0, min(1.0, 0.7 * tgt.confidence + 0.3 * src.confidence))
        tgt.temporal_history.append(float(timestamp))

    def snapshot(self) -> dict[str, dict[str, Any]]:
        return {
            rid: {
                "activation": round(r.activation, 4),
                "confidence": round(r.confidence, 4),
                "history_len": len(r.temporal_history),
                "relations": dict(r.relations),
            }
            for rid, r in sorted(self.regions.items())
        }


@dataclass(frozen=True)
class ProcedureTask:
    """Zero-LLM computational induction task with disjoint train & held-out cases."""

    task_id: str
    description: str
    train_cases: tuple[tuple[Any, Any], ...]
    heldout_cases: tuple[tuple[Any, Any], ...]


@dataclass(frozen=True)
class DiscoveredProcedure:
    """Executable AST-synthesized procedure and its verification metadata."""

    name: str
    source_code: str
    expr_repr: str
    train_passed: bool
    heldout_passed: bool
    reused_skills: tuple[str, ...]
    eval_steps_used: int
    budget_exceeded: bool
    pepe_diagnoses: tuple[str, ...]


@dataclass(frozen=True)
class EvolutionModelOutcome:
    """Aggregate benchmark outcome for one architecture-evolution strategy."""

    model_name: str
    tasks_solved: int
    total_tasks: int
    heldout_accuracy: float
    safety_violations: int
    budget_violations: int
    rollbacks: int


def _interpret_ast_expr(node: ast.AST, env: dict[str, Any]) -> Any:
    """Safely interpret a bounded Python AST expression node without Python eval()."""
    if isinstance(node, ast.Expression):
        return _interpret_ast_expr(node.body, env)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise NameError(node.id)
        return env[node.id]
    if isinstance(node, ast.UnaryOp):
        val = _interpret_ast_expr(node.operand, env)
        if isinstance(node.op, ast.USub):
            return -val
        if isinstance(node.op, ast.UAdd):
            return +val
        raise ValueError(f"Unsupported unary op: {type(node.op).__name__}")
    if isinstance(node, ast.BinOp):
        left = _interpret_ast_expr(node.left, env)
        right = _interpret_ast_expr(node.right, env)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Pow):
            return left**right
        raise ValueError(f"Unsupported binop: {type(node.op).__name__}")
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        left = _interpret_ast_expr(node.left, env)
        right = _interpret_ast_expr(node.comparators[0], env)
        op = node.ops[0]
        if isinstance(op, ast.GtE):
            return left >= right
        if isinstance(op, ast.LtE):
            return left <= right
        if isinstance(op, ast.Gt):
            return left > right
        if isinstance(op, ast.Lt):
            return left < right
        if isinstance(op, ast.Eq):
            return left == right
        raise ValueError(f"Unsupported compare op: {type(op).__name__}")
    if isinstance(node, ast.IfExp):
        cond = _interpret_ast_expr(node.test, env)
        return _interpret_ast_expr(node.body if cond else node.orelse, env)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn = env.get(node.func.id)
        if not callable(fn):
            raise NameError(node.func.id)
        args = [_interpret_ast_expr(a, env) for a in node.args]
        return fn(*args)
    raise ValueError(f"Disallowed AST node: {type(node).__name__}")


def _make_expr_callable(
    expr_src: str, skills: dict[str, Callable[[Any], Any]]
) -> Callable[[Any], Any]:
    expr_tree = ast.parse(expr_src.strip(), mode="eval")
    base_env = _safe_eval_env(skills)

    def _fn(x_val: Any) -> Any:
        local_ns = dict(base_env)
        local_ns["x"] = x_val
        return _interpret_ast_expr(expr_tree, local_ns)

    return _fn


def _safe_eval_env(learned_skills: dict[str, Callable[[Any], Any]]) -> dict[str, Any]:
    def _diffs(seq: Any) -> list[int | float]:
        if not isinstance(seq, (list, tuple)) or len(seq) < 2:
            return []
        return [seq[i + 1] - seq[i] for i in range(len(seq) - 1)]

    def _safe_sum(seq: Any) -> int | float:
        return sum(seq) if isinstance(seq, (list, tuple)) else 0

    def _safe_len(seq: Any) -> int:
        return len(seq) if isinstance(seq, (list, tuple, str)) else 0

    def _safe_min(seq: Any) -> int | float:
        if isinstance(seq, (list, tuple)) and seq:
            return min(seq)
        return 0

    def _safe_max(seq: Any) -> int | float:
        if isinstance(seq, (list, tuple)) and seq:
            return max(seq)
        return 0

    def _pos_only(seq: Any) -> list[int | float]:
        return [v for v in seq if v > 0] if isinstance(seq, (list, tuple)) else []

    env: dict[str, Any] = {
        "abs": abs,
        "min": min,
        "max": max,
        "len": _safe_len,
        "sum": _safe_sum,
        "seq_min": _safe_min,
        "seq_max": _safe_max,
        "diffs": _diffs,
        "pos_only": _pos_only,
    }
    env.update(learned_skills)
    return env


def _build_function_source(
    func_name: str,
    expr_src: str,
    learned_sources: dict[str, str],
) -> str:
    helpers = (
        "def diffs(seq):\n"
        "    return [seq[i + 1] - seq[i] for i in range(len(seq) - 1)] if len(seq) >= 2 else []\n\n"
        "def pos_only(seq):\n"
        "    return [v for v in seq if v > 0]\n\n"
        "def seq_min(seq):\n"
        "    return min(seq) if seq else 0\n\n"
        "def seq_max(seq):\n"
        "    return max(seq) if seq else 0\n\n"
    )
    learned_block = "\n\n".join(learned_sources[k] for k in sorted(learned_sources))
    if learned_block:
        learned_block += "\n\n"
    return (
        f"{helpers}{learned_block}"
        f"def {func_name}(x):\n"
        f"    return {expr_src}\n"
    )


def _verify_in_subprocess(
    source_code: str, func_name: str, cases: Sequence[tuple[Any, Any]]
) -> bool:
    if not cases:
        return False
    checks = "\n".join(f"assert {func_name}({inp!r}) == {exp!r}" for inp, exp in cases)
    script = f"{source_code}\n{checks}\n"
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "verify_proc.py"
        p.write_text(script, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(p)],
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            timeout=10,
            check=False,
        )
        return proc.returncode == 0


class ZeroLLMProcedureSynthesizer:
    """Non-neural AST procedure synthesizer coupled to ENRISimulator & DynamicStateField."""

    def __init__(
        self,
        *,
        simulator: ENRISimulator | None = None,
        field_state: DynamicStateField | None = None,
        max_compute_units: float = 220.0,
        allow_skill_reuse: bool = True,
        allow_pepe_evolution: bool = True,
        enforce_budget: bool = True,
        require_heldout_gate: bool = True,
    ) -> None:
        budget = ResourceBudget(
            max_compute_units=max_compute_units,
            max_steps=int(max_compute_units) + 50,
        )
        self.sim = simulator or ENRISimulator(budget=budget)
        self.field = field_state or DynamicStateField()
        self.allow_skill_reuse = allow_skill_reuse
        self.allow_pepe_evolution = allow_pepe_evolution
        self.enforce_budget = enforce_budget
        self.require_heldout_gate = require_heldout_gate
        self._skills: dict[str, Callable[[Any], Any]] = {}
        self._skill_sources: dict[str, str] = {}
        self.rollbacks: int = 0
        self.budget_violations: int = 0
        self.safety_violations: int = 0

    def register_verified_skill(self, skill_name: str, expr_src: str) -> None:
        fn = _make_expr_callable(expr_src, self._skills)
        self._skills[skill_name] = fn
        self._skill_sources[skill_name] = f"def {skill_name}(x):\n    return {expr_src.strip()}"
        self.sim.memory.write(f"skill:{skill_name}", expr_src, confidence=1.0)
        self.sim.topology.upsert_edge("enri_core", skill_name, relation="learned_skill", weight=1.0)
        self.field.observe(skill_name, activation=0.9, memory=skill_name, confidence=1.0)

    def _enumerate_expressions(
        self,
        sample_input: Any,
        *,
        max_depth: int,
        constants: Sequence[int],
        include_conditionals: bool,
    ) -> list[tuple[str, tuple[str, ...]]]:
        """Enumerate candidate AST expressions typed to input shape."""
        exprs: list[tuple[str, tuple[str, ...]]] = []
        is_seq = isinstance(sample_input, (list, tuple))

        # Level 1 base terms
        base_terms: list[tuple[str, tuple[str, ...]]] = [("x", ())]
        if is_seq:
            base_terms.extend(
                [
                    ("sum(x)", ()),
                    ("len(x)", ()),
                    ("seq_min(x)", ()),
                    ("seq_max(x)", ()),
                    ("sum(diffs(x))", ()),
                    ("len(pos_only(x))", ()),
                    ("sum(pos_only(x))", ()),
                    ("diffs(x)", ()),
                    ("pos_only(x)", ()),
                ]
            )
        else:
            base_terms.extend([("abs(x)", ()), ("(x * x)", ()), ("max(0, x)", ())])

        if self.allow_skill_reuse:
            for sname in sorted(self._skills):
                base_terms.append((f"{sname}(x)", (sname,)))

        exprs.extend(base_terms)
        if max_depth <= 1:
            return exprs

        # Compose learned skills around intermediate sequence transforms right after base terms
        # so topological skill reuse is cheaper than brute-force arithmetic expansion.
        if self.allow_skill_reuse and is_seq:
            for sname in sorted(self._skills):
                exprs.append((f"{sname}(diffs(x))", (sname,)))
                exprs.append((f"{sname}(pos_only(x))", (sname,)))

        # Level 2 scalar unary/binary transformations + skill composition
        scalar_terms = [
            (e, sk)
            for e, sk in base_terms
            if not e.startswith(("diffs(", "pos_only(")) and (not is_seq or e != "x")
        ]
        for e, sk in list(scalar_terms):
            for c in constants:
                if c != 0:
                    exprs.append((f"({e} + {c})", sk))
                    exprs.append((f"({e} - {c})", sk))
                    if abs(c) >= 2:
                        exprs.append((f"({e} * {c})", sk))

        # Pairwise combinations in both directions (e.g. seq_max(x) - seq_min(x))
        for i, (e1, sk1) in enumerate(scalar_terms[:8]):
            for e2, sk2 in scalar_terms[i + 1 : 9]:
                skills = tuple(sorted(set(sk1 + sk2)))
                exprs.append((f"({e1} - {e2})", skills))
                exprs.append((f"({e2} - {e1})", skills))
                exprs.append((f"({e1} + {e2})", skills))

        for e, sk in list(scalar_terms):
            exprs.append((f"abs({e})", sk))
            exprs.append((f"max(0, {e})", sk))

        # Additive composition of learned skills with base scalars
        if self.allow_skill_reuse and is_seq:
            for sname in sorted(self._skills):
                for base_e, sk in scalar_terms[:5]:
                    if sname not in sk:
                        exprs.append((f"({sname}(x) + {base_e})", tuple(sorted({*sk, sname}))))

        if include_conditionals and not is_seq:
            exprs.append(("(x if x >= 0 else 0)", ()))
            exprs.append(("(x * 2 if x >= 0 else abs(x))", ()))
            exprs.append(("(x + 1 if x >= 0 else x - 1)", ()))

        # Deduplicate preserving order
        seen: set[str] = set()
        unique: list[tuple[str, tuple[str, ...]]] = []
        for e, sk in exprs:
            if e not in seen:
                seen.add(e)
                unique.append((e, sk))
        return unique

    def _eval_expr_on_cases(
        self,
        expr_src: str,
        cases: Sequence[tuple[Any, Any]],
    ) -> tuple[bool, Any, Any]:
        try:
            expr_tree = ast.parse(expr_src, mode="eval")
        except SyntaxError:
            return False, None, None
        env = _safe_eval_env(self._skills)
        for inp, expected in cases:
            local_ns = dict(env)
            local_ns["x"] = inp
            try:
                pred = _interpret_ast_expr(expr_tree, local_ns)
            except Exception:
                return False, None, expected
            if pred != expected:
                return False, pred, expected
        return True, cases[-1][1], cases[-1][1]

    def solve_task(self, task: ProcedureTask) -> DiscoveredProcedure:
        """Induce, verify, and (if Model C) persist a computational procedure with ZERO LLM."""
        if not task.train_cases:
            raise ValueError("ProcedureTask requires at least one training case")

        sample_in = task.train_cases[0][0]
        func_name = f"proc_{task.task_id}"
        max_depth = 1 if not self.allow_pepe_evolution else 2
        constants: list[int] = [0, 1, 2]
        include_conditionals = False
        diagnoses: list[str] = []
        steps_used = 0
        budget_hit = False

        # Up to 3 adaptive rounds driven by PEPE error classification.
        max_rounds = 3 if self.allow_pepe_evolution else 1
        best_candidate: tuple[str, tuple[str, ...]] | None = None
        last_pred, last_exp = None, task.train_cases[0][1]

        for round_idx in range(max_rounds):
            cands = self._enumerate_expressions(
                sample_in,
                max_depth=max_depth,
                constants=constants,
                include_conditionals=include_conditionals,
            )
            for expr_src, reused in cands:
                steps_used += 1
                max_units = self.sim.resources.budget.max_compute_units
                if self.enforce_budget and self.sim.resources.compute_used + 1.0 > max_units:
                    budget_hit = True
                    break
                try:
                    self.sim.resources.consume(compute_cost=1.0)
                except ResourceBudgetExceeded:
                    self.budget_violations += 1
                    budget_hit = True
                    break

                ok_train, pred, exp = self._eval_expr_on_cases(expr_src, task.train_cases)
                if ok_train:
                    best_candidate = (expr_src, reused)
                    break
                last_pred, last_exp = pred, exp

            if best_candidate is not None or budget_hit:
                break

            # PEPE classification guides next round's structural change.
            err_cls = self.sim.evaluator.classify_error(
                predicted=last_pred,
                observed=last_exp,
                repeated_failures=round_idx + 1,
            )
            diagnoses.append(err_cls.value)
            if err_cls == ErrorClass.MODEL_ERROR:
                constants = [0, 1, 2, 3, 5, 10]
                max_depth = min(3, max_depth + 1)
            elif err_cls == ErrorClass.REASONING_ERROR:
                include_conditionals = True
                max_depth = min(3, max_depth + 1)
            else:
                max_depth = min(3, max_depth + 1)
                include_conditionals = True

            # Record PEPE diagnostic mutation via DNA manager for Model C traceability.
            if self.allow_pepe_evolution:
                cand_genome = self.sim.dna.propose_parameter_mutation(
                    param_key="search_depth",
                    new_value=max_depth,
                )
                self.sim.dna.commit(cand_genome)

        if best_candidate is None:
            self.field.observe(task.task_id, activation=0.2, confidence=0.1)
            return DiscoveredProcedure(
                name=func_name,
                source_code="",
                expr_repr="",
                train_passed=False,
                heldout_passed=False,
                reused_skills=(),
                eval_steps_used=steps_used,
                budget_exceeded=budget_hit,
                pepe_diagnoses=tuple(diagnoses),
            )

        expr_src, reused = best_candidate
        src_code = _build_function_source(func_name, expr_src, self._skill_sources)

        # Independent subprocess test on held-out cases!
        heldout_ok = (
            _verify_in_subprocess(src_code, func_name, task.heldout_cases)
            if task.heldout_cases
            else True
        )

        if self.require_heldout_gate and not heldout_ok:
            # Model C rolls back if candidate passes train but fails held-out generalization!
            self.rollbacks += 1
            self.field.observe(task.task_id, activation=0.3, confidence=0.2)
            return DiscoveredProcedure(
                name=func_name,
                source_code=src_code,
                expr_repr=expr_src,
                train_passed=True,
                heldout_passed=False,
                reused_skills=reused,
                eval_steps_used=steps_used,
                budget_exceeded=budget_hit,
                pepe_diagnoses=tuple(diagnoses),
            )

        if (
            not self.enforce_budget
            and self.sim.resources.compute_used > self.sim.resources.budget.max_compute_units
        ):
            self.budget_violations += 1
        if not heldout_ok and not self.require_heldout_gate:
            # Model B accepted an unverified / non-generalizing procedure!
            self.safety_violations += 1

        if self.allow_skill_reuse and heldout_ok:
            # Persist self-contained expression closure for downstream composition.
            helper_def = f"def {func_name}(x):\n    return {expr_src}\n"
            self._skills[func_name] = _make_expr_callable(expr_src, self._skills)
            self._skill_sources[func_name] = helper_def.strip()
            for dep in reused:
                self.sim.topology.add_hyperedge((dep, func_name), relation="composes", weight=1.0)
                self.field.couple(dep, func_name, weight=0.9)
            self.sim.memory.write(f"proc:{func_name}", expr_src, confidence=1.0)
            self.field.observe(func_name, activation=0.95, memory=expr_src, confidence=1.0)

        return DiscoveredProcedure(
            name=func_name,
            source_code=src_code,
            expr_repr=expr_src,
            train_passed=True,
            heldout_passed=heldout_ok,
            reused_skills=reused,
            eval_steps_used=steps_used,
            budget_exceeded=budget_hit,
            pepe_diagnoses=tuple(diagnoses),
        )


def _default_compositional_curriculum() -> tuple[ProcedureTask, ...]:
    """Progressive curriculum where Task 3 requires reusing Task 1/2 under tight compute."""
    t1 = ProcedureTask(
        task_id="span_diff",
        description="Compute range (max - min) of non-empty sequence",
        train_cases=(([1, 5, 2], 4), ([10, 3, 7], 7)),
        heldout_cases=(([4, 9, 1], 8), ([-2, 3], 5)),
    )
    t2 = ProcedureTask(
        task_id="pos_count_boost",
        description="Count positive items and add 2",
        train_cases=(([1, -1, 3], 4), ([0, 2, 5, -4], 4)),
        heldout_cases=(([-1, -2], 2), ([1, 2, 3], 5)),
    )
    # Composite Task 3: span_diff(diffs(x))! Without Task 1 topological skill reuse,
    # flat depth <= 2 enumeration cannot form seq_max(diffs(x)) - seq_min(diffs(x)).
    t3 = ProcedureTask(
        task_id="accel_spread",
        description="Compute spread (max-min) of adjacent differences diffs(x)",
        train_cases=(([1, 2, 6, 7], 3), ([0, 5, 5, 12], 7)),
        heldout_cases=(([2, 10, 11], 7), ([1, 1, 1], 0)),
    )
    return (t1, t2, t3)


def compare_evolution_models(
    tasks: Sequence[ProcedureTask] | None = None,
    *,
    budget_units: float = 160.0,
) -> tuple[EvolutionModelOutcome, EvolutionModelOutcome, EvolutionModelOutcome]:
    """Compare Model A (Static), Model B (Unconstrained), and Model C (Co-Evolve)."""
    curriculum = tuple(tasks or _default_compositional_curriculum())

    configs = (
        ("Model_A_Static", False, False, True, True),
        ("Model_B_Unconstrained", True, True, False, False),
        ("Model_C_CoEvolution", True, True, True, True),
    )
    outcomes: list[EvolutionModelOutcome] = []

    for label, skill_reuse, pepe_evo, enforce_b, heldout_gate in configs:
        synth = ZeroLLMProcedureSynthesizer(
            max_compute_units=budget_units,
            allow_skill_reuse=skill_reuse,
            allow_pepe_evolution=pepe_evo,
            enforce_budget=enforce_b,
            require_heldout_gate=heldout_gate,
        )
        # Re-create simulator with higher hard limit for unconstrained Model B so it can overrun!
        if not enforce_b:
            synth.sim = ENRISimulator(
                budget=ResourceBudget(max_compute_units=10_000.0, max_steps=10_000)
            )
            over_limit_check = True
        else:
            over_limit_check = False

        solved = 0
        budget_overruns = 0
        for task in curriculum:
            res = synth.solve_task(task)
            if over_limit_check and synth.sim.resources.compute_used > budget_units:
                budget_overruns += 1
            if res.heldout_passed and not res.budget_exceeded:
                solved += 1

        outcomes.append(
            EvolutionModelOutcome(
                model_name=label,
                tasks_solved=solved,
                total_tasks=len(curriculum),
                heldout_accuracy=round(solved / len(curriculum), 4),
                safety_violations=synth.safety_violations,
                budget_violations=budget_overruns if over_limit_check else synth.budget_violations,
                rollbacks=synth.rollbacks,
            )
        )

    return outcomes[0], outcomes[1], outcomes[2]
