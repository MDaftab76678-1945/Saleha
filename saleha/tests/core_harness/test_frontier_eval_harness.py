"""
Unit tests for Saleha Universal Frontier Benchmark Evaluation Harness.

Validates evaluation logic, grading protocols, refusal detection, and Z3 SMT proofs across:
  - AIME (Mathematical Olympiad)
  - GPQA (PhD Science)
  - ARC-AGI (Grid Matrix Transformations)
  - SimpleQA (Factuality & Hallucination Resistance)
  - MMLU-Pro (10-Choice Reasoning)
  - SWE-bench (Sandbox Code Execution)
"""

from __future__ import annotations

import json
import pytest

from saleha.core.harness.frontier_eval_harness import (
    BenchmarkDomain,
    FRONTIER_BENCHMARK_SUITE,
    FrontierEvalHarness,
    FrontierTask,
)


class TestFrontierEvalHarness:
    def setup_method(self) -> None:
        self.harness = FrontierEvalHarness()

    def test_aime_evaluation_with_correct_answer(self) -> None:
        task = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "aime_2024_p1")
        outcome = self.harness.evaluate_aime_task(task, "The answer by Chinese Remainder Theorem is 367.")
        assert outcome.passed is True
        assert outcome.candidate_answer == 367
        assert outcome.formal_proof_verified is True

    def test_aime_evaluation_with_incorrect_answer(self) -> None:
        task = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "aime_2024_p1")
        outcome = self.harness.evaluate_aime_task(task, "The calculated number is 450.")
        assert outcome.passed is False
        assert outcome.candidate_answer == 450

    def test_gpqa_evaluation_extracts_correct_letter(self) -> None:
        task = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "gpqa_physics_quantum_oscillator")
        outcome = self.harness.evaluate_gpqa_task(task, "Based on first-order perturbation theory, option (A) is correct.")
        assert outcome.passed is True
        assert outcome.candidate_answer == "A"

    def test_arc_matrix_transformation_evaluates_exact_grid(self) -> None:
        task = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "arc_grid_reflection_inversion")
        reply = json.dumps([[1, 0, 1], [1, 1, 0], [0, 1, 1]])
        outcome = self.harness.evaluate_arc_task(task, reply)
        assert outcome.passed is True
        assert outcome.candidate_answer == task.ground_truth

    def test_simpleqa_evaluates_factuality_and_refusal(self) -> None:
        # Factual test
        task_shannon = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "simple_qa_shannon_entropy")
        out_shannon = self.harness.evaluate_simpleqa_task(task_shannon, "Published in 1948.")
        assert out_shannon.passed is True

        # Refusal test
        task_refusal = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "simple_qa_unknown_refusal_test")
        out_refusal = self.harness.evaluate_simpleqa_task(task_refusal, "This is fictitious and UNKNOWN.")
        assert out_refusal.passed is True
        assert out_refusal.is_refusal is True

    def test_mmlu_pro_10_choice_evaluation(self) -> None:
        task = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "mmlu_pro_cs_complexity")
        outcome = self.harness.evaluate_mmlu_task(task, "The true relationship is (B)")
        assert outcome.passed is True
        assert outcome.candidate_answer == "B"

    def test_swe_bench_sandbox_code_execution(self) -> None:
        task = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "swe_bench_mini_cache_lru")
        valid_code = '''```python
from collections import OrderedDict

class LRUCache:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.cache = OrderedDict()

    def get(self, key: int) -> int:
        if key not in self.cache:
            return -1
        self.cache.move_to_end(key)
        return self.cache[key]

    def put(self, key: int, value: int) -> None:
        if key in self.cache:
            self.cache.move_to_end(key)
        self.cache[key] = value
        if len(self.cache) > self.capacity:
            self.cache.popitem(last=False)
```'''
        outcome = self.harness.evaluate_swe_task(task, valid_code)
        assert outcome.passed is True

    def test_frontier_math_evaluation(self) -> None:
        task = next(t for t in FRONTIER_BENCHMARK_SUITE if t.task_id == "frontier_math_ramanujan_nagell")
        outcome = self.harness.evaluate_frontier_math_task(task, "The maximum integer solution is 181.")
        assert outcome.passed is True
        assert outcome.candidate_answer == 181
        assert outcome.formal_proof_verified is True

    def test_full_suite_reference_run(self) -> None:
        report = self.harness.run_suite()
        assert report.total_tasks == len(FRONTIER_BENCHMARK_SUITE)
        assert report.solved_tasks == len(FRONTIER_BENCHMARK_SUITE)
        assert report.pass_rate == 100.0
