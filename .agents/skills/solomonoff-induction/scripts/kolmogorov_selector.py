#!/usr/bin/env python3
"""Amortized Solomonoff Induction & Kolmogorov Complexity Selector.

Evaluates and ranks candidate code implementations based on Minimum Description
Length (MDL), normalized compression distance, and AST entropy.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List


def compute_ast_entropy(code: str) -> float:
    """Computes Shannon entropy over AST node types in candidate code."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return 999.0

    node_types = [type(node).__name__ for node in ast.walk(tree)]
    if not node_types:
        return 0.0

    total = len(node_types)
    counts = Counter(node_types)
    entropy = -sum((cnt / total) * math.log2(cnt / total) for cnt in counts.values())
    return entropy


def compute_kolmogorov_score(code: str) -> Dict[str, Any]:
    """Computes an amortized Kolmogorov description length score for a code snippet."""
    try:
        tree = ast.parse(code)
        syntax_valid = True
    except SyntaxError as e:
        return {
            "syntax_valid": False,
            "error": str(e),
            "score": 9999.0,
            "compressed_bytes": 9999,
            "raw_bytes": len(code.encode("utf-8")),
            "ast_entropy": 999.0,
        }

    raw_bytes = code.encode("utf-8")
    compressed = zlib.compress(raw_bytes, level=9)
    compressed_len = len(compressed)
    ast_entropy = compute_ast_entropy(code)
    ast_node_count = sum(1 for _ in ast.walk(tree))

    # Amortized description score: compressed bytes + weighted AST complexity
    score = compressed_len + (ast_entropy * 5.0) + (ast_node_count * 0.5)

    return {
        "syntax_valid": syntax_valid,
        "raw_bytes": len(raw_bytes),
        "compressed_bytes": compressed_len,
        "compression_ratio": round(compressed_len / max(len(raw_bytes), 1), 3),
        "ast_node_count": ast_node_count,
        "ast_entropy": round(ast_entropy, 3),
        "score": round(score, 2),
    }


def rank_candidates(candidates: List[str]) -> List[Dict[str, Any]]:
    """Ranks code candidates in ascending order of algorithmic description complexity."""
    ranked = []
    for idx, cand in enumerate(candidates, start=1):
        metrics = compute_kolmogorov_score(cand)
        ranked.append({
            "candidate_id": idx,
            "code": cand,
            "metrics": metrics,
        })
    ranked.sort(key=lambda x: x["metrics"]["score"])
    return ranked


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Rank code candidates by Kolmogorov Minimum Description Length (MDL)."
    )
    parser.add_argument(
        "--candidates",
        "-c",
        nargs="+",
        required=True,
        help="List of candidate code strings to compare.",
    )
    parser.add_argument("--output", "-o", default=None, help="Output JSON path.")

    args = parser.parse_args()
    ranked = rank_candidates(args.candidates)

    out_str = json.dumps({"ranked_candidates": ranked}, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(out_str, encoding="utf-8")
        print(f"MDL ranking written to: {out_path}")
    else:
        print(out_str)

    return 0 if any(c["metrics"]["syntax_valid"] for c in ranked) else 1


if __name__ == "__main__":
    sys.exit(main())

