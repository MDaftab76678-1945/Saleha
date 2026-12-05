---
name: solomonoff-induction
description: Amortized Solomonoff Induction and Algorithmic Complexity (Kolmogorov/MDL) evaluator that ranks code candidates by minimal description length.
---

# Solomonoff Induction & Algorithmic Complexity

## Overview

The `solomonoff-induction` skill implements Ray Solomonoff's universal algorithmic probability and the Minimum Description Length (MDL) principle for code evaluation. Instead of choosing arbitrary or verbose code generation candidates, it computes an amortized Kolmogorov complexity score based on:

1. **Normalized Compression Distance (NCD):** Prefix compression ratio $\ell(C)$ using zlib/deflate entropy bounds.
2. **AST Token Entropy:** Shannon entropy across abstract syntax tree node types, penalizing superficial syntactic boilerplate.
3. **Complexity Penalty:** $P(M) \propto 2^{-\ell(M)}$ weighting to reward concise, invariant-aligned programs.

## Safety & Invariants

1. **Deterministic Metrics:** Complexity and compression scores are strictly reproducible across runs.
2. **Syntax Validation:** Rejects candidates that fail Python AST parsing before ranking.

## Usage

Rank candidate code snippets by Kolmogorov/MDL algorithmic complexity:

```bash
python .agents/skills/solomonoff-induction/scripts/kolmogorov_selector.py --candidates "def f(x): return x + 1" "def f(x):\n    res = x\n    res = res + 1\n    return res"
```
