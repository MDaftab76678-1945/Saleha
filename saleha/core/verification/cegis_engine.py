"""
Saleha Core: Counterexample-Guided Inductive Synthesis (CEGIS) Engine.

Bridges inductive candidate synthesis with formal SMT verification using Z3.
Synthesizes candidate solutions and iteratively prunes the search space using
concrete counterexamples produced by Z3 until a proof of correctness is established.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

try:
    import z3  # type: ignore

    Z3_AVAILABLE = True
except Exception:
    Z3_AVAILABLE = False


@dataclass
class CEGISVerificationResult:
    status: str
    verified: bool
    counterexample: Optional[Dict[str, str]] = None
    explanation: str = ""
    error: Optional[str] = None


@dataclass
class CEGISSynthesisResult:
    status: str
    synthesized: bool
    solution: Optional[str] = None
    params: Optional[Dict[str, float]] = None
    rounds: int = 0
    history: List[Dict[str, Any]] = field(default_factory=list)
    counterexamples: List[float] = field(default_factory=list)
    message: str = ""


def _safe_eval_ast_expr(expr_str: str, env: Dict[str, Any]) -> Any:
    """Safely evaluates an expression AST against env variables without arbitrary eval().

    Only permits constants, variable lookups, arithmetic, comparisons, and logic.
    """
    try:
        tree = ast.parse(expr_str.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid expression syntax: {exc}") from exc

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        elif isinstance(node, ast.Constant):
            return node.value
        elif isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            raise ValueError(f"Undefined variable in expression: '{node.id}'")
        elif isinstance(node, ast.UnaryOp):
            val = _eval(node.operand)
            if isinstance(node.op, ast.Not):
                return z3.Not(val) if Z3_AVAILABLE and isinstance(val, z3.AstRef) else not val
            elif isinstance(node.op, ast.USub):
                return -val
            elif isinstance(node.op, ast.UAdd):
                return +val
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        elif isinstance(node, ast.BinOp):
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            elif isinstance(node.op, ast.Sub):
                return left - right
            elif isinstance(node.op, ast.Mult):
                return left * right
            elif isinstance(node.op, ast.Div):
                return left / right
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        elif isinstance(node, ast.Compare):
            left = _eval(node.left)
            comparisons = []
            curr_left = left
            for op, comparator in zip(node.ops, node.comparators, strict=True):
                right = _eval(comparator)
                if isinstance(op, ast.Lt):
                    cmp_res = curr_left < right
                elif isinstance(op, ast.LtE):
                    cmp_res = curr_left <= right
                elif isinstance(op, ast.Gt):
                    cmp_res = curr_left > right
                elif isinstance(op, ast.GtE):
                    cmp_res = curr_left >= right
                elif isinstance(op, ast.Eq):
                    cmp_res = curr_left == right
                elif isinstance(op, ast.NotEq):
                    cmp_res = curr_left != right
                else:
                    raise ValueError(f"Unsupported comparison: {type(op).__name__}")
                comparisons.append(cmp_res)
                curr_left = right
            if len(comparisons) == 1:
                return comparisons[0]
            if Z3_AVAILABLE and any(isinstance(c, z3.AstRef) for c in comparisons):
                return z3.And(*comparisons)
            return all(comparisons)
        elif isinstance(node, ast.BoolOp):
            values = [_eval(v) for v in node.values]
            if isinstance(node.op, ast.And):
                if Z3_AVAILABLE and any(isinstance(v, z3.AstRef) for v in values):
                    return z3.And(*values)
                return all(values)
            elif isinstance(node.op, ast.Or):
                if Z3_AVAILABLE and any(isinstance(v, z3.AstRef) for v in values):
                    return z3.Or(*values)
                return any(values)
            raise ValueError(f"Unsupported boolean operator: {type(node.op).__name__}")
        else:
            raise ValueError(f"Unsupported construct in formal expression: {type(node).__name__}")

    return _eval(tree.body)


def verify_numeric_postcondition(
    precond_expr: str,
    postcond_expr: str,
    variable_name: str = "x",
) -> CEGISVerificationResult:
    """Uses Z3 to verify if precond_expr implies postcond_expr.

    Finds a counterexample if the property does not hold.
    """
    if not Z3_AVAILABLE:
        return CEGISVerificationResult(
            status="UNAVAILABLE",
            verified=False,
            explanation="z3-solver is not available in the active environment.",
        )

    x = z3.Real(variable_name)
    solver = z3.Solver()

    env = {variable_name: x}

    try:
        precond = _safe_eval_ast_expr(precond_expr, env)
        postcond = _safe_eval_ast_expr(postcond_expr, env)

        solver.add(precond)
        solver.add(z3.Not(postcond))

        check_res = solver.check()
        if check_res == z3.sat:
            model = solver.model()
            counterexample_val = str(model[x])
            return CEGISVerificationResult(
                status="COUNTEREXAMPLE_FOUND",
                verified=False,
                counterexample={variable_name: counterexample_val},
                explanation=f"Specification violated when {variable_name} = {counterexample_val}",
            )
        elif check_res == z3.unsat:
            return CEGISVerificationResult(
                status="PROVEN",
                verified=True,
                explanation="Formally verified: No counterexample exists across domain space.",
            )
        else:
            return CEGISVerificationResult(
                status="UNKNOWN",
                verified=False,
                explanation="SMT solver could not determine satisfiability.",
            )
    except Exception as e:
        return CEGISVerificationResult(
            status="ERROR",
            verified=False,
            error=str(e),
            explanation=f"SMT evaluation error: {e}",
        )


def cegis_synthesize_affine(
    precond_expr: str,
    postcond_template: str,
    max_rounds: int = 5,
    variable_name: str = "x",
) -> CEGISSynthesisResult:
    """Full Counterexample-Guided Inductive Synthesis loop.

    Synthesizes parameters (a, b) for an affine candidate f(x) = a*x + b
    such that precond(x) implies postcond(x, f(x)) across the continuous domain.
    """
    if not Z3_AVAILABLE:
        return CEGISSynthesisResult(
            status="UNAVAILABLE",
            synthesized=False,
            message="z3-solver is required for CEGIS synthesis.",
        )

    accumulated_counterexamples: List[float] = [0.0]
    history: List[Dict[str, Any]] = []

    candidate_params = [
        (1.0, 1.0),
        (1.0, 0.0),
        (2.0, 0.0),
        (0.5, 1.0),
        (1.0, 10.0),
        (0.0, 1.0),
        (1.0, -1.0),
    ]

    for round_idx in range(1, max_rounds + 1):
        candidate_found = False
        selected_a, selected_b = 1.0, 1.0

        for a, b in candidate_params:
            candidate_valid_on_ces = True
            for ce in accumulated_counterexamples:
                x_val = ce
                fx_val = a * x_val + b
                test_env = {
                    variable_name: x_val,
                    "fx": fx_val,
                }
                try:
                    res = _safe_eval_ast_expr(postcond_template, test_env)
                    if not res:
                        candidate_valid_on_ces = False
                        break
                except Exception:
                    candidate_valid_on_ces = False
                    break

            if candidate_valid_on_ces:
                selected_a, selected_b = a, b
                candidate_found = True
                break

        if not candidate_found:
            return CEGISSynthesisResult(
                status="SYNTHESIS_EXHAUSTED",
                rounds=round_idx,
                synthesized=False,
                message="No candidate in sketch space satisfied all counterexamples.",
                counterexamples=accumulated_counterexamples,
            )

        candidate_code = f"{selected_a} * {variable_name} + {selected_b}"

        x = z3.Real(variable_name)
        fx = selected_a * x + selected_b
        solver = z3.Solver()

        env = {variable_name: x, "fx": fx}
        try:
            precond = _safe_eval_ast_expr(precond_expr, env)
            postcond = _safe_eval_ast_expr(postcond_template, env)

            solver.add(precond)
            solver.add(z3.Not(postcond))

            check_res = solver.check()
            if check_res == z3.unsat:
                history.append({
                    "round": round_idx,
                    "candidate": candidate_code,
                    "verifier_status": "PROVEN",
                })
                return CEGISSynthesisResult(
                    status="SYNTHESIZED_AND_PROVEN",
                    synthesized=True,
                    solution=candidate_code,
                    params={"a": selected_a, "b": selected_b},
                    rounds=round_idx,
                    history=history,
                )
            elif check_res == z3.sat:
                model = solver.model()
                ce_val = float(model[x].as_fraction()) if hasattr(model[x], "as_fraction") else float(str(model[x]))
                accumulated_counterexamples.append(ce_val)
                history.append({
                    "round": round_idx,
                    "candidate": candidate_code,
                    "verifier_status": "COUNTEREXAMPLE_FOUND",
                    "counterexample": ce_val,
                })
        except Exception as exc:
            return CEGISSynthesisResult(
                status="ERROR",
                synthesized=False,
                message=f"CEGIS verification crash: {exc}",
            )

    return CEGISSynthesisResult(
        status="MAX_ROUNDS_REACHED",
        synthesized=False,
        rounds=max_rounds,
        counterexamples=accumulated_counterexamples,
        history=history,
    )
