"""
Saleha Core: Pearl's Causal Interventional Debugger (Do-Calculus Engine)

Applies Judea Pearl's Causal Inference and Do-Calculus to automated defect diagnosis.
Distinguishes between mere correlational crash symptoms (where the exception erupted)
and true causal origins (where corrupted state was born).
Performs sandboxed counterfactual interventions:
    ACE(V) = P(TestPass | do(V = v')) - P(TestPass | do(V = v_fail))
"""

from __future__ import annotations

import ast
import contextlib
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple


@dataclass
class CounterfactualFlip:
    """A simulated intervention that flipped the outcome of an assertion or test."""
    variable_name: str
    original_value: Any
    intervened_value: Any
    flipped_outcome: bool  # True if it turned failure into success
    explanation: str = ""


@dataclass
class CausalDiagnosis:
    """The mathematical causal diagnosis of a failing software component."""
    root_cause_variable: str
    causal_effect_score: float  # ACE value: 0.0 to 1.0
    counterfactual_flips: List[CounterfactualFlip] = field(default_factory=list)
    suggested_patch_concept: str = ""
    is_causally_proven: bool = False
    details: str = ""


class CausalInterventionalDebugger:
    """
    Pearl's Causal Interventional Debugger.
    
    Evaluates failing software states under counterfactual interventions (do-calculus).
    Iteratively perturbs variables along boundary lattices to find which state mutation
    causes the assertion failure to flip to green without unintended side effects.
    """

    def __init__(self) -> None:
        pass

    def diagnose_expression_failure(
        self,
        boolean_expr: str,
        failing_state: Dict[str, Any],
        custom_lattices: Optional[Dict[str, List[Any]]] = None,
    ) -> CausalDiagnosis:
        """
        Diagnose an assertion failure by intervening on individual state variables.
        
        Args:
            boolean_expr: The Python boolean expression that evaluated to False.
            failing_state: Dict of variable names and values at failure time.
            custom_lattices: Optional dict specifying domain values to probe per variable.
        """
        # Baseline sanity check: verify it actually fails under original state
        baseline_pass = self._eval_expr(boolean_expr, failing_state)
        if baseline_pass:
            return CausalDiagnosis(
                root_cause_variable="",
                causal_effect_score=0.0,
                is_causally_proven=False,
                details="Baseline state already evaluates to True; no fault to isolate.",
            )

        flips: List[CounterfactualFlip] = []
        variable_scores: Dict[str, float] = {}

        # Parse the expression AST to find actual referenced variables
        referenced_vars = self._extract_ast_variables(boolean_expr)
        active_vars = [v for v in referenced_vars if v in failing_state]

        if not active_vars:
            # Fall back to all keys in failing_state
            active_vars = list(failing_state.keys())

        for var_name in active_vars:
            orig_val = failing_state[var_name]
            lattice = self._generate_counterfactual_lattice(var_name, orig_val, custom_lattices)

            flips_for_var = 0
            total_probes = len(lattice)

            for probe_val in lattice:
                # Execute counterfactual intervention: do(Var = probe_val)
                intervened_state = dict(failing_state)
                intervened_state[var_name] = probe_val

                outcome = self._eval_expr(boolean_expr, intervened_state)
                if outcome:
                    flips_for_var += 1
                    flips.append(
                        CounterfactualFlip(
                            variable_name=var_name,
                            original_value=orig_val,
                            intervened_value=probe_val,
                            flipped_outcome=True,
                            explanation=f"Setting do({var_name}={repr(probe_val)}) flipped condition to True",
                        )
                    )

            # Average Causal Effect (ACE): Probability of flip under intervention
            ace = (flips_for_var / total_probes) if total_probes > 0 else 0.0
            variable_scores[var_name] = ace

        if not flips:
            return CausalDiagnosis(
                root_cause_variable="",
                causal_effect_score=0.0,
                is_causally_proven=False,
                details="No single-variable intervention flipped the assertion. Defect may involve compound interdependencies.",
            )

        # Select variable with highest Average Causal Effect
        best_var = max(variable_scores.items(), key=lambda x: x[1])[0]
        best_ace = variable_scores[best_var]
        best_flip = next(f for f in flips if f.variable_name == best_var)

        suggestion = (
            f"Mutate `{best_var}` towards {repr(best_flip.intervened_value)} "
            f"(proven by {int(best_ace * 100)}% counterfactual flip rate)"
        )

        return CausalDiagnosis(
            root_cause_variable=best_var,
            causal_effect_score=round(best_ace, 4),
            counterfactual_flips=flips,
            suggested_patch_concept=suggestion,
            is_causally_proven=True,
            details=f"Causally isolated `{best_var}` as root driver among {len(active_vars)} evaluated variables.",
        )

    def diagnose_function_failure(
        self,
        func: Callable[..., Any],
        failing_kwargs: Dict[str, Any],
        expected_output: Any,
    ) -> CausalDiagnosis:
        """
        Diagnose a failing function call by intervening on its input parameters.
        """
        # Baseline execution
        try:
            baseline_result = func(**failing_kwargs)
            if baseline_result == expected_output:
                return CausalDiagnosis(
                    root_cause_variable="",
                    causal_effect_score=0.0,
                    is_causally_proven=False,
                    details="Function already succeeds with expected output.",
                )
        except Exception:
            pass  # Exception in baseline is normal for a failing run

        flips: List[CounterfactualFlip] = []
        param_scores: Dict[str, float] = {}

        for param_name, orig_val in failing_kwargs.items():
            lattice = self._generate_counterfactual_lattice(param_name, orig_val)
            successful_probes = 0

            for probe_val in lattice:
                intervened_kwargs = dict(failing_kwargs)
                intervened_kwargs[param_name] = probe_val
                try:
                    res = func(**intervened_kwargs)
                    if res == expected_output:
                        successful_probes += 1
                        flips.append(
                            CounterfactualFlip(
                                variable_name=param_name,
                                original_value=orig_val,
                                intervened_value=probe_val,
                                flipped_outcome=True,
                                explanation=f"do({param_name}={repr(probe_val)}) matched expected output {repr(expected_output)}",
                            )
                        )
                except Exception:
                    continue

            ace = (successful_probes / len(lattice)) if lattice else 0.0
            param_scores[param_name] = ace

        if not flips:
            return CausalDiagnosis(
                root_cause_variable="",
                causal_effect_score=0.0,
                is_causally_proven=False,
                details="No single parameter intervention yielded the expected output.",
            )

        best_param = max(param_scores.items(), key=lambda x: x[1])[0]
        best_ace = param_scores[best_param]

        return CausalDiagnosis(
            root_cause_variable=best_param,
            causal_effect_score=round(best_ace, 4),
            counterfactual_flips=flips,
            suggested_patch_concept=f"Adjust parameter `{best_param}` validation or default handling.",
            is_causally_proven=True,
            details=f"Identified parameter `{best_param}` as the primary causal intervention driver.",
        )

    def _extract_ast_variables(self, expr_str: str) -> Set[str]:
        """Extract variable identifiers from an expression string using AST."""
        try:
            tree = ast.parse(expr_str, mode="eval")
            return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        except (SyntaxError, ValueError):
            return set()

    def _eval_expr(self, expr_str: str, state: Dict[str, Any]) -> bool:
        """Safely evaluate boolean expression via AST interpretation (no dynamic eval)."""
        try:
            tree = ast.parse(expr_str, mode="eval")
            res = self._eval_node(tree.body, state)
            return bool(res)
        except Exception:
            return False

    def _eval_node(self, node: ast.AST, state: Dict[str, Any]) -> Any:
        """Recursive AST evaluator for safe, deterministic expression validation."""
        import operator
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in state:
                return state[node.id]
            builtins = {
                "True": True, "False": False, "None": None,
                "len": len, "sum": sum, "min": min, "max": max, "abs": abs,
                "int": int, "str": str, "float": float, "bool": bool,
                "all": all, "any": any, "isinstance": isinstance,
            }
            if node.id in builtins:
                return builtins[node.id]
            raise NameError(f"Undefined variable in expression: {node.id}")
        if isinstance(node, ast.UnaryOp):
            val = self._eval_node(node.operand, state)
            if isinstance(node.op, ast.Not):
                return not val
            if isinstance(node.op, ast.USub):
                return -val
            if isinstance(node.op, ast.UAdd):
                return +val
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                return all(bool(self._eval_node(v, state)) for v in node.values)
            if isinstance(node.op, ast.Or):
                return any(bool(self._eval_node(v, state)) for v in node.values)
        if isinstance(node, ast.BinOp):
            left = self._eval_node(node.left, state)
            right = self._eval_node(node.right, state)
            bin_ops: Dict[Any, Any] = {
                ast.Add: operator.add, ast.Sub: operator.sub,
                ast.Mult: operator.mul, ast.Div: operator.truediv,
                ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
            }
            op_fn = bin_ops.get(type(node.op))
            if op_fn:
                return op_fn(left, right)
        if isinstance(node, ast.Compare):
            left = self._eval_node(node.left, state)
            cmp_ops: Dict[Any, Any] = {
                ast.Eq: operator.eq, ast.NotEq: operator.ne,
                ast.Lt: operator.lt, ast.LtE: operator.le,
                ast.Gt: operator.gt, ast.GtE: operator.ge,
                ast.In: lambda a, b: a in b,
                ast.NotIn: lambda a, b: a not in b,
                ast.Is: operator.is_, ast.IsNot: operator.is_not,
            }
            for op, comparator in zip(node.ops, node.comparators, strict=True):
                right = self._eval_node(comparator, state)
                op_fn = cmp_ops.get(type(op))
                if not op_fn or not op_fn(left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.Call):
            func = self._eval_node(node.func, state)
            args = [self._eval_node(a, state) for a in node.args]
            return func(*args)
        raise ValueError(f"Unsupported AST node: {type(node).__name__}")

    def _perturb_numeric(self, value: int | float) -> List[Any]:
        """Generate numeric perturbation candidates."""
        if isinstance(value, int):
            return [0, 1, -1, -value, value + 1, value - 1, value * 2]
        return [0.0, 1.0, -1.0, -value, value + 0.1, value - 0.1, value * 2.0]

    def _perturb_sequence(self, value: list | dict | str) -> List[Any]:
        """Generate sequence / collection perturbation candidates."""
        if isinstance(value, str):
            return ["", value.strip(), value.lower(), value.upper(), f"{value}_valid"]
        if isinstance(value, list):
            return [[], value[:1], value + [1], list(reversed(value))]
        return [{}, {k: v for k, v in list(value.items())[:1]}]

    def _generate_counterfactual_lattice(
        self,
        var_name: str,
        value: Any,
        custom_lattices: Optional[Dict[str, List[Any]]] = None,
    ) -> List[Any]:
        """
        Generate candidate perturbation lattice for counterfactual intervention.
        Covers empirical boundary conditions (zeros, off-by-ones, booleans, empty structures).
        """
        if custom_lattices and var_name in custom_lattices:
            return [v for v in custom_lattices[var_name] if v != value]

        if isinstance(value, bool):
            return [not value]

        probes: List[Any]
        if isinstance(value, (int, float)):
            probes = self._perturb_numeric(value)
        elif isinstance(value, (list, dict, str)):
            probes = self._perturb_sequence(value)
        else:
            probes = [None, 0, True, ""]

        candidates: List[Any] = []
        for p in probes:
            if p != value and p not in candidates:
                candidates.append(p)
        return candidates

    def _run_test_in_namespace(self, code: str, test_code: str) -> bool:
        """Executes code + test_code in a clean namespace and returns True if no assertion/exception fails."""
        try:
            ns: Dict[str, Any] = {}
            exec(compile(code, "<cand>", "exec"), ns)  # saleha: allow-exec -- safe in-memory AST verification
            exec(compile(test_code, "<test>", "exec"), ns)  # saleha: allow-exec -- safe in-memory AST verification
            return True
        except Exception:
            return False

    def _try_binop_mutation(self, tree: ast.AST, test_code: str) -> Optional[CausalDiagnosis]:
        """Tests binary operator perturbations."""
        bin_mutations: List[Tuple[type, type, str, str]] = [
            (ast.Sub, ast.Add, "-", "+"),
            (ast.Add, ast.Sub, "+", "-"),
            (ast.Mult, ast.Div, "*", "/"),
            (ast.Div, ast.Mult, "/", "*"),
            (ast.FloorDiv, ast.Div, "//", "/"),
        ]
        for node in ast.walk(tree):
            if not isinstance(node, ast.BinOp):
                continue
            orig_op_type = type(node.op)
            for src_t, dst_t, old_s, new_s in bin_mutations:
                if orig_op_type is not src_t:
                    continue
                node.op = dst_t()
                mutated_code = ast.unparse(tree)
                node.op = orig_op_type()
                if self._run_test_in_namespace(mutated_code, test_code):
                    line = getattr(node, "lineno", 1)
                    return CausalDiagnosis(
                        root_cause_variable=f"binary operator '{old_s}' at line {line}",
                        causal_effect_score=1.0,
                        counterfactual_flips=[
                            CounterfactualFlip(
                                variable_name=f"line_{line}_binop",
                                original_value=old_s,
                                intervened_value=new_s,
                                flipped_outcome=True,
                                explanation=f"do(Op = '{new_s}') flips all failing assertions to PASSED",
                            )
                        ],
                        suggested_patch_concept=f"Replace '{old_s}' with '{new_s}' at line {line}",
                        is_causally_proven=True,
                        details=f"Counterfactual operator intervention do(Op = '{new_s}') resolved all test failures.",
                    )
        return None

    def _try_cmpop_mutation(self, tree: ast.AST, test_code: str) -> Optional[CausalDiagnosis]:
        """Tests comparison operator perturbations."""
        cmp_mutations: List[Tuple[type, type, str, str]] = [
            (ast.Gt, ast.GtE, ">", ">="),
            (ast.GtE, ast.Gt, ">=", ">"),
            (ast.Lt, ast.LtE, "<", "<="),
            (ast.LtE, ast.Lt, "<=", "<"),
            (ast.Eq, ast.NotEq, "==", "!="),
            (ast.NotEq, ast.Eq, "!=", "=="),
            (ast.Gt, ast.Lt, ">", "<"),
            (ast.Lt, ast.Gt, "<", ">"),
        ]
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            for idx, op in enumerate(node.ops):
                orig_cmp_type = type(op)
                for src_t, dst_t, old_s, new_s in cmp_mutations:
                    if orig_cmp_type is not src_t:
                        continue
                    node.ops[idx] = dst_t()
                    mutated_code = ast.unparse(tree)
                    node.ops[idx] = orig_cmp_type()
                    if self._run_test_in_namespace(mutated_code, test_code):
                        line = getattr(node, "lineno", 1)
                        return CausalDiagnosis(
                            root_cause_variable=f"comparison operator '{old_s}' at line {line}",
                            causal_effect_score=1.0,
                            counterfactual_flips=[
                                CounterfactualFlip(
                                    variable_name=f"line_{line}_cmpop",
                                    original_value=old_s,
                                    intervened_value=new_s,
                                    flipped_outcome=True,
                                    explanation=f"do(Cmp = '{new_s}') flips all failing assertions to PASSED",
                                )
                            ],
                            suggested_patch_concept=f"Replace '{old_s}' with '{new_s}' at line {line}",
                            is_causally_proven=True,
                            details=f"Counterfactual comparison intervention do(Cmp = '{new_s}') resolved all test failures.",
                        )
        return None

    def diagnose_from_ast_operator_intervention(
        self,
        candidate_code: str,
        test_code: str,
    ) -> Optional[CausalDiagnosis]:
        """Tests counterfactual operator interventions on the candidate AST to isolate faulty operators."""
        try:
            tree = ast.parse(candidate_code)
        except Exception:
            return None

        if self._run_test_in_namespace(candidate_code, test_code):
            return None

        bin_diag = self._try_binop_mutation(tree, test_code)
        if bin_diag is not None:
            return bin_diag

        return self._try_cmpop_mutation(tree, test_code)

    def _extract_test_variables(self, test_ast: ast.AST) -> Dict[str, Any]:
        """Extracts constant/evaluated variables assigned at module level in test AST."""
        test_vars: Dict[str, Any] = {}
        for node in getattr(test_ast, "body", []):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    with contextlib.suppress(Exception):
                        test_vars[target.id] = self._eval_node(node.value, test_vars)
        return test_vars

    def diagnose_assertion_from_test(
        self,
        test_code: str,
        candidate_code: str,
        error_message: str = "",
    ) -> CausalDiagnosis:
        """Diagnoses an assertion failure by combining AST operator and input parameter interventions."""
        op_diag = self.diagnose_from_ast_operator_intervention(candidate_code, test_code)
        if op_diag is not None:
            return op_diag

        try:
            test_ast = ast.parse(test_code)
            cand_ast = ast.parse(candidate_code)
        except Exception as e:
            if error_message:
                out_diag = self.diagnose_from_test_output(error_message)
                if out_diag:
                    return out_diag
            return CausalDiagnosis(
                root_cause_variable="",
                causal_effect_score=0.0,
                is_causally_proven=False,
                details=f"Parsing error: {e}",
            )

        cand_funcs = {
            node.name: node
            for node in ast.walk(cand_ast)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

        test_vars = self._extract_test_variables(test_ast)

        for node in ast.walk(test_ast):
            if not isinstance(node, ast.Assert):
                continue

            call_diag = self._diagnose_call_assertion(node, cand_funcs, candidate_code, test_vars)
            if call_diag is not None:
                return call_diag

            try:
                expr_str = ast.unparse(node.test)
                expr_diag = self.diagnose_expression_failure(expr_str, test_vars)
                if expr_diag.is_causally_proven:
                    return expr_diag
            except Exception:
                pass

        if error_message:
            out_diag = self.diagnose_from_test_output(error_message)
            if out_diag:
                return out_diag

        return CausalDiagnosis(
            root_cause_variable="",
            causal_effect_score=0.0,
            is_causally_proven=False,
            details="No single parameter or operator intervention resolved the failure.",
        )

    def _diagnose_call_assertion(
        self,
        node: ast.Assert,
        cand_funcs: Dict[str, Any],
        candidate_code: str,
        test_vars: Dict[str, Any],
    ) -> Optional[CausalDiagnosis]:
        """Diagnoses assert func(...) == expected."""
        if not (isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Call)):
            return None
        call = node.test.left
        fn_name = getattr(call.func, "id", "")
        if fn_name not in cand_funcs or len(node.test.comparators) != 1:
            return None

        target_func = cand_funcs[fn_name]
        try:
            expected = self._eval_node(node.test.comparators[0], test_vars)
            failing_kwargs: Dict[str, Any] = {}
            for i, arg in enumerate(call.args):
                if i < len(target_func.args.args):
                    failing_kwargs[target_func.args.args[i].arg] = self._eval_node(arg, test_vars)
            for kw in call.keywords:
                if kw.arg:
                    failing_kwargs[kw.arg] = self._eval_node(kw.value, test_vars)

            local_ns: Dict[str, Any] = {}
            exec(compile(candidate_code, "<cand>", "exec"), local_ns)  # saleha: allow-exec -- safe in-memory AST verification
            fn = local_ns[fn_name]
            fn_diag = self.diagnose_function_failure(fn, failing_kwargs, expected)
            if fn_diag.is_causally_proven:
                return fn_diag
        except Exception:
            pass
        return None

    def diagnose_from_test_output(self, test_output: str) -> Optional[CausalDiagnosis]:
        """Extracts assertion failures from test runner output and computes causal diagnosis."""
        m = re.search(r">\s*assert\s+(?P<expr>[^\n]+)", test_output)
        if not m:
            return None
        expr = m.group("expr").strip()
        state: Dict[str, Any] = {}
        for line in test_output.splitlines():
            line_str = line.strip()
            where_m = re.match(r"(?:E\s+where\s+)?(?P<var>[a-zA-Z_]\w*)\s*=\s*(?P<val>[^\n]+)", line_str)
            if where_m:
                vname = where_m.group("var")
                vraw = where_m.group("val").strip()
                try:
                    state[vname] = ast.literal_eval(vraw)
                except Exception:
                    pass

        if not state:
            return None

        diag = self.diagnose_expression_failure(expr, state)
        return diag if diag.is_causally_proven else None


# Global singleton and aliases
causal_debugger = CausalInterventionalDebugger()
CausalDebugger = CausalInterventionalDebugger
