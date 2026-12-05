---
name: categorical-composition
description: Categorical Deep Learning lens verifier that ensures multi-agent pipeline morphisms satisfy associativity and functorial preservation.
---

# Categorical Composition & Lens Verifier

## Overview

The `categorical-composition` skill implements Gavranović, Veličković, et al.'s **Categorical Deep Learning** framework for multi-agent tool and dataflow pipelines. In this framework, stateful operations and multi-agent communications are formalized as **parametric lenses** in a monoidal category:

$$\text{Lens}(X, Y) = \begin{cases} \text{get} : X \times \Omega \to Y & \text{(Forward Read / Inference)} \\ \text{put} : X \times \Omega \times Y \to \Omega & \text{(Backward Write / State Update)} \end{cases}$$

This verifier checks:
1. **Morphism Associativity:** $(f \circ g) \circ h == f \circ (g \circ h)$ across tool chaining pipelines.
2. **Identity Preservation:** $\text{id}_X \circ f == f == f \circ \text{id}_Y$.
3. **Equivariance & Type Invariant:** Transformation between state types $X \to Y \to Z$ does not leak unhandled keys or invalidate schemas.

## Safety & Invariants

1. **Deterministic Verification:** Mathematically evaluates compositionality over pipeline steps.
2. **Blast Radius Isolation:** Detects broken morphisms before scheduling multi-agent tool dispatches.

## Usage

Verify the categorical compositionality of a multi-step pipeline:

```bash
python .agents/skills/categorical-composition/scripts/categorical_lens.py --pipeline "input_ast -> cpg_slicer -> formal_smt -> commit_gate"
```
