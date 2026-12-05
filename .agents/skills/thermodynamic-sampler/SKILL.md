---
name: thermodynamic-sampler
description: Non-equilibrium thermodynamic energy landscape sampler and Langevin optimizer for escaping local attractor states and limit-cycles in agent code repair.
---

# Thermodynamic Sampler & Langevin Optimizer

## Overview

The `thermodynamic-sampler` applies non-equilibrium statistical mechanics and Langevin dynamics to autonomous agent loops. When an agent enters an "attractor state" (repeating identical failing edits or zero-variance compiler errors across iterations), this engine computes the physical energy of the code state:

$$\mathcal{E}(\text{state}) = w_{\text{ast}} \cdot N_{\text{ast\_errors}} + w_{\text{test}} \cdot N_{\text{failing\_tests}} + w_{\text{complexity}} \cdot \text{CyclomaticComplexity}$$

And uses Langevin diffusion with temperature annealing $\tau$:

$$\Delta \theta = -\nabla \mathcal{E}(\theta) \cdot \delta t + \sqrt{2 \tau \delta t} \cdot \xi$$

Where $\xi \sim \mathcal{N}(0, 1)$ injects controlled thermal exploration noise to dislodge the agent from local minima traps.

## Safety & Invariants

1. **Energy Boundedness:** An intervention is accepted only if Metropolis-Hastings criterion $\alpha = \min\left(1, e^{-\frac{\Delta \mathcal{E}}{\tau}}\right)$ succeeds or reduces energy.
2. **Determinism via Seed:** Optional random seed guarantees fully reproducible runs.

## Usage

Evaluate energy and compute thermal perturbation:

```bash
python .agents/skills/thermodynamic-sampler/scripts/langevin_optimizer.py --file saleha/core/research/math_logic.py --temperature 1.5
```
