---
name: sovereign-performance-profiling
description: Empirical latency, throughput, and VRAM profiling before and after optimization with zero guessed metrics.
---

# Sovereign Performance Profiling

## Workflow
1. Measure baseline latency, token throughput, or GPU VRAM (`nvidia-smi` / `saleha infra-status --json`) using a repeatable command.
2. Identify the actual bottleneck (cold model load, oversized prompt context, sequential I/O, or redundant scans) from observed timings.
3. Apply one targeted optimization at a time (e.g., fast-model-first routing, AST slicing, or caching).
4. Re-run the exact baseline command and report only the measured before/after numbers.
