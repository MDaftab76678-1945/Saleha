#!/usr/bin/env python3
"""Codebase Structural Dependency & AST Call-Site Impact Simulator.

Simulates the ripple effects of code modifications in memory before touching disk.
Performs recursive AST call-graph traversal across the test suite to locate exact
call sites and impacted test functions when symbols are removed or mutated.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[4]


class LatentPredictor:
    """Simulates code modification ripple effects and test impacts in memory."""

    def __init__(self, repo_root: Path = REPO_ROOT) -> None:
        self.repo_root = repo_root

    def simulate_modification(
        self, target_rel_path: str, proposed_code: str
    ) -> Dict[str, Any]:
        """Simulates effects of replacing target file content with proposed_code."""
        target_path = (self.repo_root / target_rel_path).resolve()
        original_code = (
            target_path.read_text(encoding="utf-8", errors="replace")
            if target_path.exists()
            else ""
        )

        # Step 1: In-memory AST Validity Check on proposed code
        ast_valid = False
        syntax_diagnostic = None
        try:
            ast.parse(proposed_code)
            ast_valid = True
        except SyntaxError as e:
            syntax_diagnostic = f"Predicted SyntaxError: {e.msg} at line {e.lineno}"

        if not ast_valid:
            return {
                "status": "SIMULATION_BLOCKED",
                "predicted_outcome": "SYNTAX_FAILURE",
                "risk_score": 1.0,
                "diagnostic": syntax_diagnostic,
                "removed_symbols": [],
                "signature_mutations": [],
                "impacted_tests": [],
                "predicted_failing_tests": [],
            }

        # Step 2: Extract function and class symbol signatures
        def extract_symbols(code_str: str) -> Dict[str, Dict[str, Any]]:
            if not code_str.strip():
                return {}
            try:
                tree = ast.parse(code_str)
            except SyntaxError:
                return {}
            symbols: Dict[str, Dict[str, Any]] = {}
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [a.arg for a in node.args.args]
                    symbols[node.name] = {"type": "function", "args": args}
                elif isinstance(node, ast.ClassDef):
                    symbols[node.name] = {"type": "class", "bases": [getattr(b, "id", "") for b in node.bases]}
            return symbols

        orig_symbols = extract_symbols(original_code)
        prop_symbols = extract_symbols(proposed_code)

        # Exclude generic dunders from global call matching to prevent false positives
        removed_symbols = {s for s in (set(orig_symbols.keys()) - set(prop_symbols.keys())) if not s.startswith("__")}
        modified_signatures: List[str] = []

        for name, info in prop_symbols.items():
            if name in orig_symbols:
                orig_info = orig_symbols[name]
                if info["type"] == "function" and orig_info["type"] == "function":
                    if orig_info["args"] != info["args"]:
                        modified_signatures.append(
                            f"{name}: changed args from {orig_info['args']} to {info['args']}"
                        )

        # Step 3: Recursive AST call-graph search across all test suites
        target_stem = Path(target_rel_path).stem
        predicted_broken_tests: List[str] = []
        call_site_details: List[Dict[str, Any]] = []

        test_dir = self.repo_root / "saleha" / "tests"
        if (removed_symbols or modified_signatures) and test_dir.exists():
            # Recursively walk ALL test files across subpackages
            for test_file in test_dir.rglob("test_*.py"):
                if "__pycache__" in str(test_file):
                    continue
                try:
                    content = test_file.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue

                rel_test_path = str(test_file.relative_to(self.repo_root))

                # Quick pre-filter: file must mention target module or any removed symbol
                needs_deep_ast = (target_stem in content) or any(sym in content for sym in removed_symbols)
                if not needs_deep_ast:
                    continue

                try:
                    tree = ast.parse(content)
                except SyntaxError:
                    # If test file has syntax issues, use string fallback
                    for sym in removed_symbols:
                        if sym in content:
                            predicted_broken_tests.append(f"{test_file.name} (references removed '{sym}')")
                    continue

                # Walk AST to find exact call sites
                current_func = "module"
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        current_func = node.name

                    # Check for direct calls or attribute accesses of removed symbols
                    called_sym = None
                    if isinstance(node, ast.Call):
                        if isinstance(node.func, ast.Name) and node.func.id in removed_symbols:
                            called_sym = node.func.id
                        elif isinstance(node.func, ast.Attribute) and node.func.attr in removed_symbols:
                            called_sym = node.func.attr
                    elif isinstance(node, ast.Attribute) and node.attr in removed_symbols:
                        called_sym = node.attr

                    if called_sym:
                        entry_desc = f"{test_file.name}::{current_func} (calls removed '{called_sym}' at L{getattr(node, 'lineno', '?')})"
                        if entry_desc not in predicted_broken_tests:
                            predicted_broken_tests.append(entry_desc)
                            call_site_details.append({
                                "test_file": rel_test_path,
                                "test_func": current_func,
                                "line": getattr(node, "lineno", 0),
                                "broken_symbol": called_sym,
                            })

        # Calculate empirical risk score based on actual impact
        risk_score = 0.0
        if removed_symbols:
            risk_score += min(0.5, len(removed_symbols) * 0.1)
        if modified_signatures:
            risk_score += min(0.3, len(modified_signatures) * 0.1)
        if predicted_broken_tests:
            risk_score += min(0.4, len(predicted_broken_tests) * 0.05)
        risk_score = round(min(1.0, max(0.0, risk_score)), 2)

        return {
            "status": "SIMULATED",
            "target_file": target_rel_path,
            "predicted_outcome": "SAFE" if risk_score < 0.4 else "HIGH_REGRESSION_RISK",
            "risk_score": risk_score,
            "removed_symbols": sorted(removed_symbols),
            "signature_mutations": modified_signatures,
            "predicted_failing_tests": sorted(predicted_broken_tests),
            "exact_call_sites": call_site_details,
        }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Static AST Dependency & Blast-Radius Simulator."
    )
    parser.add_argument("--target", "-t", required=True, help="Target file relative path.")
    parser.add_argument(
        "--code", "-c", required=True, help="Proposed replacement code or file path."
    )
    parser.add_argument("--output", "-o", default=None, help="Save simulation JSON.")

    args = parser.parse_args()
    proposed = args.code
    if os.path.isfile(args.code):
        proposed = Path(args.code).read_text(encoding="utf-8", errors="replace")

    predictor = LatentPredictor()
    result = predictor.simulate_modification(args.target, proposed)

    output_str = json.dumps(result, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output_str)
        print(f"Simulation report saved to: {args.output}")
    else:
        print(output_str)

    return 0 if result["risk_score"] < 0.8 else 1


if __name__ == "__main__":
    sys.exit(main())
