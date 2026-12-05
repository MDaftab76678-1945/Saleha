---
name: hdc-memory
description: Kanerva Hyperdimensional Computing (HDC) Vector Symbolic Architecture for O(1) associative bug-solution recall without token bloat.
---

# Hyperdimensional Computing (HDC) Memory

## Overview

The `hdc-memory` skill implements Pentti Kanerva's **Hyperdimensional Computing (HDC)** and Plate's Vector Symbolic Architectures (VSA). Instead of dumping historical conversation transcripts or raw code logs into LLM prompt contexts, it represents program states, defect signatures, and successful fixes as **10,000-dimensional bipolar hypervectors** ($\{-1, +1\}^{10000}$).

### Implemented VSA Algebraic Operations

`hyperdimensional_memory.py` implements all foundational VSA operations:

1. **Deterministic Bipolar Encoding:** Hashed into pseudo-orthogonal $\{-1, +1\}^{10000}$ bipolar vectors via SHA-256 block extraction.
2. **Binding ($\otimes$):** Self-inverse element-wise product `vsa_bind(v_bug, v_fix)`. Unbinding satisfies `v_bug * (v_bug * v_fix) == v_fix`.
3. **Bundling ($\oplus$):** Superposition via majority voting and sign thresholding `vsa_bundle([v1, v2, ...])`.
4. **Permutation ($\Pi$):** Cyclic coordinate shifts `vsa_permute(v, shift)` for sequence and positional ordering.
5. **Associative Unbinding & Recall:** Cosine similarity with cleanup memory matching.

## Safety & Invariants

1. **Zero Context Pollution:** Solution patterns are stored as mathematical hypervectors in RAM, consuming 0 LLM context tokens.
2. **Deterministic Orthogonality:** High dimensionality guarantees that unrelated code patterns remain quasi-orthogonal (cosine similarity $\approx 0$).

## Usage

Index a resolved bug pattern and query associative memory:

```bash
# 1. Store with VSA Binding
python .agents/skills/hdc-memory/scripts/hyperdimensional_memory.py --store --bug "ZeroDivisionError in math_logic.py" --fix "add guard: if denom == 0: return 0.0"

# 2. Query associative memory
python .agents/skills/hdc-memory/scripts/hyperdimensional_memory.py --query "division by zero error in math_logic"

# 3. Superpose all patterns into a single memory bundle
python .agents/skills/hdc-memory/scripts/hyperdimensional_memory.py --bundle
```
