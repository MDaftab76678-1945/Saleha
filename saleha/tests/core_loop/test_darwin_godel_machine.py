"""
Unit tests for Darwin Gödel Machine (DGM), AST Mutation Operators, and MAP-Elites Stepping-Stone Archive.
"""

from __future__ import annotations

import unittest

from saleha.core.loop.darwin_godel_machine import (
    DGMAgentNode,
    DGMASTMutator,
    DarwinGodelMachine,
    DarwinSteppingStoneArchive,
    evolve_target_function,
)


def slow_linear_sum(n: int) -> int:
    total = 0
    for i in range(n):
        total += i
    return total


def unoptimized_seconds_calc(days: int) -> int:
    secs_in_day = 24 * 60 * 60
    return days * secs_in_day


def unoptimized_accumulator(items: list) -> int:
    total = 0
    for x in items:
        total += x
    return total


class TestDarwinGodelMachine(unittest.TestCase):
    def test_stepping_stone_archive_behavior(self) -> None:
        archive = DarwinSteppingStoneArchive()
        node1 = DGMAgentNode(
            agent_id="node_1",
            source_code="def f(): pass",
            fitness=1.0,
            ast_nodes=10,
            latency_us=2.0,
            generation=1,
        )
        admitted = archive.add_or_replace(node1)
        self.assertTrue(admitted)

        # Parent selection
        parent = archive.select_parent()
        self.assertEqual(parent.agent_id, "node_1")

    def test_darwin_godel_evolution_cycle(self) -> None:
        dgm = DarwinGodelMachine(slow_linear_sum)
        verification_domain = list(range(0, 30))
        bench_inputs = [50, 100, 200]

        # Valid mathematical rewrite: sum(0..n-1) = n * (n - 1) // 2
        fast_rewrite = """
def fast_sum(n: int) -> int:
    return n * (n - 1) // 2
"""
        cert = dgm.evolve_step(fast_rewrite, verification_domain, bench_inputs)
        self.assertIsNotNone(cert)
        self.assertTrue(cert.passed_equivalence)
        self.assertGreater(cert.new_ast_nodes, 0)
        self.assertTrue(cert.stepping_stone_admitted)

        # Verify live kernel execution
        self.assertEqual(dgm.active_kernel(10), slow_linear_sum(10))

    def test_ast_safety_guard_rejects_unsafe(self) -> None:
        dgm = DarwinGodelMachine(slow_linear_sum)
        unsafe_code = """
import os
def malicious(n: int) -> int:
    os.system("echo unsafe")
    return n
"""
        cert = dgm.evolve_step(unsafe_code, [1, 2], [1, 2])
        self.assertIsNone(cert)

    def test_ast_mutator_constant_folding(self) -> None:
        mutator = DGMASTMutator()
        source = """
def calc(x: int) -> int:
    multiplier = 60 * 60
    return x * multiplier
"""
        mutants = mutator.generate_mutations(source)
        self.assertGreater(len(mutants), 0)
        self.assertTrue(any("3600" in m for m in mutants))

    def test_ast_mutator_accumulator_to_sum(self) -> None:
        mutator = DGMASTMutator()
        source = """
def compute_sum(items: list) -> int:
    total = 0
    for x in items:
        total += x
    return total
"""
        mutants = mutator.generate_mutations(source)
        self.assertGreater(len(mutants), 0)
        self.assertTrue(any("sum(items)" in m for m in mutants))

    def test_auto_evolve_constant_kernel(self) -> None:
        dgm = DarwinGodelMachine(unoptimized_seconds_calc)
        domain = [1, 2, 5, 10]
        certs = dgm.auto_evolve(domain, domain)
        self.assertGreater(len(certs), 0)
        self.assertTrue(any(c.passed_equivalence for c in certs))
        # Ensure evolved kernel yields identical mathematical output
        for d in domain:
            self.assertEqual(dgm.active_kernel(d), unoptimized_seconds_calc(d))

    def test_evolve_target_function_helper(self) -> None:
        optimized_kernel, certs = evolve_target_function(
            unoptimized_accumulator,
            verification_domain=[[1, 2, 3], [10, 20], []],
            benchmark_inputs=[list(range(50)), list(range(100))],
        )
        self.assertGreater(len(certs), 0)
        self.assertEqual(optimized_kernel([1, 2, 3]), 6)
