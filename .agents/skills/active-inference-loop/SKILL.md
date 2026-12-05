---
name: active-inference-loop
description: Karl Friston's Free Energy / Active Inference loop that iteratively minimizes prediction error between desired code state and physical environment feedback.
---

# Active Inference Loop

## Overview

The `active-inference-loop` implements Karl Friston's Free Energy Principle for agentic code synthesis. Instead of open-loop generation or naive retries, it treats compiler messages, AST validations, and test execution outcomes as **sensory observations**. It continuously computes the delta between the expected state (prior) and physical observation (evidence) and selects actions that maximally reduce variational free energy (prediction error).

## Safety & Invariants

1. **Physical Sensory Feedback:** Every step executes an AST inspection or sandbox test to obtain physical evidence.
2. **Actionable Intervention:** Generates and applies surgical interventions to drive free energy down across iterations.
3. **Safe Rollback & Convergence Bound:** If prediction error does not drop to 0, the agent automatically restores the working state.
4. **No Fabricated Greens:** Exit code 0 is only returned when verified evidence matches the expected specification (`free_energy == 0.0`).

## Usage

Run an active inference cycle on a target task:

```bash
python .agents/skills/active-inference-loop/scripts/run_inference_loop.py --target saleha/core/research/math_logic.py
```
