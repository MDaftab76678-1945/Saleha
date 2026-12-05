#!/usr/bin/env python3
"""Counterexample-Guided Inductive Synthesis (CEGIS) Engine.

Bridges inductive candidate synthesis with formal SMT verification. Synthesizes
candidate solutions and iteratively prunes the search space using concrete
counterexamples produced by Z3 until a proof of correctness is established.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

# Add repository root to sys.path
REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    import z3
    HAS_Z3 = True
except ImportError:
    HAS_Z3 = False


def verify_numeric_postcondition(
    precond_expr: str,
    postcond_expr: str,
    variable_name: str = "x",
) -> Dict[str, Any]:
    """Uses Z3 to verify if precond_expr implies postcond_expr.

    Finds a counterexample if the property does not hold.
    """
    if not HAS_Z3:
        return {
            "status": "UNAVAILABLE",
            "message": "z3-solver is not installed in the active environment.",
            "verified": False,
        }

    x = z3.Real(variable_name)
    solver = z3.Solver()

    env = {variable_name: x, "z3": z3}

    try:
        precond = eval(precond_expr, {"__builtins__": {}}, env)  # saleha: allow-exec
        postcond = eval(postcond_expr, {"__builtins__": {}}, env)  # saleha: allow-exec

        solver.add(precond)
        solver.add(z3.Not(postcond))

        check_res = solver.check()
        if check_res == z3.sat:
            model = solver.model()
            counterexample_val = str(model[x])
            return {
                "status": "COUNTEREXAMPLE_FOUND",
                "verified": False,
                "counterexample": {variable_name: counterexample_val},
                "explanation": f"Specification violated when {variable_name} = {counterexample_val}",
            }
        elif check_res == z3.unsat:
            return {
                "status": "PROVEN",
                "verified": True,
                "explanation": "Formally verified: No counterexample exists across domain space.",
            }
        else:
            return {
                "status": "UNKNOWN",
                "verified": False,
                "explanation": "SMT solver could not determine satisfiability.",
            }
    except Exception as e:
        return {
            "status": "ERROR",
            "verified": False,
            "message": f"SMT evaluation error: {e}",
        }


def cegis_synthesize_affine(
    precond_expr: str,
    postcond_template: str,
    max_rounds: int = 5,
    variable_name: str = "x",
) -> Dict[str, Any]:
    """Full Counterexample-Guided Inductive Synthesis loop.

    Synthesizes parameters (a, b) for an affine candidate f(x) = a*x + b
    such that precond(x) implies postcond(x, f(x)) across the continuous domain.
    """
    if not HAS_Z3:
        return {
            "status": "UNAVAILABLE",
            "message": "z3-solver is required for CEGIS synthesis.",
            "synthesized": False,
        }

    accumulated_counterexamples: List[float] = [0.0]
    history: List[Dict[str, Any]] = []

    # Synthesizer search space over discrete grid of rational candidates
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

        # Step 1: Synthesizer selects candidate satisfying all accumulated counterexamples
        for a, b in candidate_params:
            candidate_valid_on_ces = True
            for ce in accumulated_counterexamples:
                x_val = ce
                fx_val = a * x_val + b
                # Test candidate on counterexample
                test_env = {
                    variable_name: x_val,
                    "fx": fx_val,
                    "z3": z3,
                }
                try:
                    res = eval(postcond_template, {"__builtins__": {}}, test_env)  # saleha: allow-exec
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
            return {
                "status": "SYNTHESIS_EXHAUSTED",
                "rounds": round_idx,
                "synthesized": False,
                "message": "No candidate in sketch space satisfied all counterexamples.",
                "counterexamples": accumulated_counterexamples,
            }

        candidate_code = f"{selected_a} * {variable_name} + {selected_b}"

        # Step 2: SMT Verifier checks if candidate is globally correct
        x = z3.Real(variable_name)
        fx = selected_a * x + selected_b
        solver = z3.Solver()

        env = {variable_name: x, "fx": fx, "z3": z3}
        try:
            precond = eval(precond_expr, {"__builtins__": {}}, env)  # saleha: allow-exec
            postcond = eval(postcond_template, {"__builtins__": {}}, env)  # saleha: allow-exec

            solver.add(precond)
            solver.add(z3.Not(postcond))

            check_res = solver.check()
            if check_res == z3.unsat:
                history.append({
                    "round": round_idx,
                    "candidate": candidate_code,
                    "verifier_status": "PROVEN",
                })
                return {
                    "status": "SYNTHESIZED_AND_PROVEN",
                    "synthesized": True,
                    "solution": candidate_code,
                    "params": {"a": selected_a, "b": selected_b},
                    "rounds": round_idx,
                    "history": history,
                }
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
            return {
                "status": "ERROR",
                "synthesized": False,
                "message": f"CEGIS verification crash: {exc}",
            }

    return {
        "status": "MAX_ROUNDS_REACHED",
        "synthesized": False,
        "rounds": max_rounds,
        "counterexamples": accumulated_counterexamples,
        "history": history,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run CEGIS formal verification or inductive synthesis."
    )
    parser.add_argument(
        "--pre", default="x >= 0", help="Precondition expression (e.g. 'x >= 0')"
    )
    parser.add_argument(
        "--post", default=None, help="Postcondition expression to prove (e.g. 'x + 1 > x')"
    )
    parser.add_argument(
        "--synthesize",
        action="store_true",
        help="Run inductive synthesis loop for candidate f(x)",
    )
    parser.add_argument(
        "--post-template",
        default="fx > x",
        help="Postcondition template with 'fx' for synthesis (default: 'fx > x')",
    )
    parser.add_argument("--var", default="x", help="Variable name (default: 'x')")
    parser.add_argument("--output", "-o", default=None, help="Output JSON path")

    args = parser.parse_args()

    if args.synthesize:
        result = cegis_synthesize_affine(
            precond_expr=args.pre,
            postcond_template=args.post_template,
            variable_name=args.var,
        )
    else:
        if not args.post:
            sys.stderr.write("Error: --post is required when not running --synthesize\n")
            return 1
        result = verify_numeric_postcondition(args.pre, args.post, args.var)

    output_str = json.dumps(result, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_str, encoding="utf-8")
        print(f"CEGIS report saved to: {out_path}")
    else:
        print(output_str)

    is_success = result.get("verified") or result.get("synthesized")
    return 0 if is_success else 1


if __name__ == "__main__":
    sys.exit(main())
