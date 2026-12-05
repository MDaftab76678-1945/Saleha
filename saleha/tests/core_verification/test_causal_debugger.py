"""Unit tests for Pearl's Causal Interventional Debugger Engine."""

from __future__ import annotations

from saleha.core.verification.causal_debugger import (
    CausalInterventionalDebugger,
)


def test_baseline_already_passing_returns_no_fault() -> None:
    debugger = CausalInterventionalDebugger()
    res = debugger.diagnose_expression_failure(
        boolean_expr="x + y == 10",
        failing_state={"x": 4, "y": 6},
    )
    assert not res.is_causally_proven
    assert res.root_cause_variable == ""


def test_causal_isolation_of_single_variable() -> None:
    debugger = CausalInterventionalDebugger()
    # Expression: user is active and has positive credits
    # State: user is active (True), but credits is -1 (failing)
    expr = "is_active and credits > 0"
    failing_state = {"is_active": True, "credits": -1}

    res = debugger.diagnose_expression_failure(
        boolean_expr=expr,
        failing_state=failing_state,
    )

    assert res.is_causally_proven
    assert res.root_cause_variable == "credits"
    assert res.causal_effect_score > 0.0
    assert any(f.variable_name == "credits" and f.intervened_value > 0 for f in res.counterfactual_flips)


def test_causal_isolation_off_by_one_boundary() -> None:
    debugger = CausalInterventionalDebugger()
    # Function should check if index is valid for a list of 5 elements
    expr = "index < max_len"
    failing_state = {"index": 5, "max_len": 5}

    res = debugger.diagnose_expression_failure(
        boolean_expr=expr,
        failing_state=failing_state,
    )

    assert res.is_causally_proven
    # Intervening on index (e.g. index - 1 -> 4) or max_len (max_len + 1 -> 6) flips outcome
    assert res.root_cause_variable in ("index", "max_len")
    assert len(res.counterfactual_flips) > 0


def test_causal_diagnosis_on_function_parameters() -> None:
    debugger = CausalInterventionalDebugger()

    def calculate_discount(price: float, is_vip: bool) -> float:
        if is_vip:
            return price * 0.8
        return price

    # Call with failing parameters (price=100, is_vip=False -> returns 100, but expected 80.0)
    res = debugger.diagnose_function_failure(
        func=calculate_discount,
        failing_kwargs={"price": 100.0, "is_vip": False},
        expected_output=80.0,
    )

    assert res.is_causally_proven
    assert res.root_cause_variable == "is_vip"
    assert any(f.variable_name == "is_vip" and f.intervened_value is True for f in res.counterfactual_flips)


def test_diagnose_operator_intervention_binop() -> None:
    debugger = CausalInterventionalDebugger()
    candidate = "def compute(a, b):\n    return a - b\n"
    test_code = "assert compute(10, 4) == 14\nassert compute(5, 5) == 10\n"

    res = debugger.diagnose_assertion_from_test(test_code, candidate)
    assert res.is_causally_proven
    assert "binary operator '-'" in res.root_cause_variable
    assert res.causal_effect_score == 1.0
    assert "Replace '-' with '+'" in res.suggested_patch_concept


def test_diagnose_operator_intervention_cmpop() -> None:
    debugger = CausalInterventionalDebugger()
    candidate = "def is_eligible(age):\n    return age > 18\n"
    test_code = "assert is_eligible(18) is True\nassert is_eligible(25) is True\n"

    res = debugger.diagnose_assertion_from_test(test_code, candidate)
    assert res.is_causally_proven
    assert "comparison operator '>'" in res.root_cause_variable
    assert res.causal_effect_score == 1.0
    assert "Replace '>' with '>='" in res.suggested_patch_concept


def test_diagnose_assertion_from_test_call() -> None:
    debugger = CausalInterventionalDebugger()
    candidate = "def check_bound(x, y):\n    if x > 100:\n        return False\n    return y > 0\n"
    test_code = "x = 150\ny = 1\nassert check_bound(x, y) == True\n"

    res = debugger.diagnose_assertion_from_test(test_code, candidate)
    assert res.is_causally_proven
    assert res.root_cause_variable in ("x", "comparison operator '>' at line 2")
    assert res.causal_effect_score > 0.0


def test_diagnose_from_test_output() -> None:
    debugger = CausalInterventionalDebugger()
    test_output = """
    def test_sample():
>       assert index < max_len
E       where index = 5
E       where max_len = 5
"""
    res = debugger.diagnose_from_test_output(test_output)
    assert res is not None
    assert res.is_causally_proven
    assert res.root_cause_variable in ("index", "max_len")

