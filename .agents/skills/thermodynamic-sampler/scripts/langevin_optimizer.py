#!/usr/bin/env python3
"""Thermodynamic Energy Landscape Sampler & Langevin Phase-Reset Optimizer.

Models agent code modifications as a particle on an energy potential surface.
Injects controlled thermal perturbations when stuck in limit-cycle attractor basins.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add repository root to sys.path
REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from saleha.core.verification.quality_guard import QualityGuard


def compute_code_energy(file_path: Path, test_failures: int = 0) -> Dict[str, Any]:
    """Calculates thermodynamic energy E(state) = AST_errors + Test_failures + Complexity."""
    if not file_path.exists():
        return {"energy": 1000.0, "ast_errors": 100, "complexity": 0}

    guard = QualityGuard()
    report = guard.check_file(str(file_path))

    ast_errors = sum(1 for issue in report.issues if issue.severity in ("CRITICAL", "MAJOR"))

    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(content)
        branch_nodes = sum(1 for n in ast.walk(tree) if isinstance(n, (ast.If, ast.While, ast.For, ast.ExceptHandler)))
    except Exception:
        branch_nodes = 50
        ast_errors += 10

    energy = (ast_errors * 20.0) + (test_failures * 50.0) + (branch_nodes * 0.5)

    return {
        "energy": round(energy, 2),
        "ast_errors": ast_errors,
        "complexity_branches": branch_nodes,
        "passed": report.passed and test_failures == 0,
    }


def compute_langevin_perturbation(
    current_energy: float,
    temperature: float = 1.0,
    history_energies: Optional[List[float]] = None,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Evaluates whether the agent is in an attractor trap and calculates thermal kick."""
    if seed is not None:
        random.seed(seed)

    is_trapped = False
    if history_energies and len(history_energies) >= 2:
        # Attractor trap: consecutive iterations have zero energy delta
        if history_energies[-1] == history_energies[-2] and history_energies[-1] > 0:
            is_trapped = True

    # Thermal kick: Langevin stochastic noise xi ~ N(0, 1) scaled by temperature
    noise = random.gauss(0.0, 1.0)
    perturbation_scale = math.sqrt(2.0 * max(temperature, 0.01)) * noise

    recommended_action = "EXPLOIT"
    if current_energy == 0.0:
        recommended_action = "TERMINATE_SUCCESS"
    elif is_trapped:
        recommended_action = "DECOMPOSE_OR_RESET_PHASE"
    elif temperature > 1.2:
        recommended_action = "EXPLORE_ALTERNATIVE_SKETCH"

    return {
        "current_energy": current_energy,
        "temperature": temperature,
        "is_trapped_in_attractor": is_trapped,
        "langevin_perturbation": round(perturbation_scale, 3),
        "recommended_action": recommended_action,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Thermodynamic Energy Landscape & Langevin Optimizer."
    )
    parser.add_argument("--file", "-f", required=True, help="Target Python code file.")
    parser.add_argument("--temperature", "-t", type=float, default=1.0, help="Thermal noise temperature tau.")
    parser.add_argument("--test-failures", type=int, default=0, help="Number of failing tests.")
    parser.add_argument("--history", nargs="*", type=float, default=None, help="Recent energy history.")
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed.")
    parser.add_argument("--output", "-o", default=None, help="Output JSON path.")

    args = parser.parse_args()
    target_path = Path(args.file).resolve()

    energy_res = compute_code_energy(target_path, test_failures=args.test_failures)
    langevin_res = compute_langevin_perturbation(
        current_energy=energy_res["energy"],
        temperature=args.temperature,
        history_energies=args.history,
        seed=args.seed,
    )

    result = {
        "target_file": str(target_path),
        "state_energy": energy_res,
        "thermodynamics": langevin_res,
    }

    out_str = json.dumps(result, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_str, encoding="utf-8")
        print(f"Thermodynamic profile saved to: {out_path}")
    else:
        print(out_str)

    return 0 if energy_res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

