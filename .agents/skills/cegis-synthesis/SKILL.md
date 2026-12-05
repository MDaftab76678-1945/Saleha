---
name: cegis-synthesis
description: Counterexample-Guided Inductive Synthesis (CEGIS) engine that verifies code candidates against formal mathematical specifications using Z3 SMT solving.
---

# Counterexample-Guided Inductive Synthesis (CEGIS)

## Overview

The `cegis-synthesis` engine bridges inductive candidate synthesis with formal SMT verification. Synthesizes candidate functions and iteratively prunes the search space using concrete counterexamples produced by Z3 until a proof of correctness is established.

### Supported Capabilities

1. **Formal SMT Verification (`--pre`, `--post`):** Checks whether precondition implies postcondition over continuous/real domains. Returns exact counterexample models (`sat`) or mathematical proof of correctness (`unsat`).
2. **Inductive Synthesis Loop (`--synthesize`):** Proposes candidate parameterizations, checks them against accumulated counterexamples, and verifies universality via Z3 until the formal contract is proven.

## Safety & Invariants

1. **Deterministic Guarantees:** Verification relies on first-order logic and SMT constraints, not stochastic heuristics.
2. **No Mocked Passes:** A candidate is only accepted (`verified: True` or `synthesized: True`) if Z3 reports `unsat` (no counterexample exists) across the domain space.

## Usage

Run a formal verification check:

```bash
# 1. One-shot verification
python .agents/skills/cegis-synthesis/scripts/cegis_engine.py --pre "x >= 0" --post "x + 1 > x" --var x

# 2. Inductive synthesis loop
python .agents/skills/cegis-synthesis/scripts/cegis_engine.py --synthesize --pre "x >= 0" --post-template "fx > x" --var x
```
