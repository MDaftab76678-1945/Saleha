"""Unit & Integration Test Suite for Saleha Next-Gen Hyper-Frontier Engines:
1. HypergraphIndexer (Multi-File AST Symbol Traversal)
2. DynamicLoRARouter (Sub-5ms Domain Adapter Switching)
3. SPICSFuzzEngine (Property-Based Chaos Fuzzing & Auto-Hardening)
"""

import unittest

from saleha.core.graph.hypergraph_indexer import HypergraphIndexer, HypergraphIndexStats
from saleha.core.security.spics_fuzz_engine import FuzzPropertyResult, SPICSFuzzEngine
from saleha.core.training.dynamic_lora_router import DynamicLoRARouter


class TestNextGenHyperSuite(unittest.TestCase):
    def test_hypergraph_indexer_scans_and_resolves_symbols(self):
        indexer = HypergraphIndexer()
        stats: HypergraphIndexStats = indexer.scan_directory("saleha/core")
        
        self.assertGreater(stats.total_files_scanned, 5)
        self.assertGreater(stats.total_symbols_indexed, 10)
        self.assertGreaterEqual(stats.indexing_duration_ms, 0.0)

        # Test symbol query
        ctx = indexer.get_symbol_context("SmartRouter")
        if ctx:
            self.assertEqual(ctx["symbol"], "SmartRouter")
            self.assertEqual(ctx["type"], "class")

    def test_dynamic_lora_router_domain_classification(self):
        router = DynamicLoRARouter()

        # Test Frontend routing
        res_fe = router.route_and_switch("Build a responsive React 19 navbar with Tailwind CSS")
        self.assertEqual(res_fe.detected_domain, "frontend")
        self.assertEqual(res_fe.selected_adapter, "lora_frontend_v3")
        self.assertLess(res_fe.classification_ms, 50.0)
        # No adapter file exists for any of these ids; the router classifies
        # a string and loads nothing, and must not claim otherwise.
        self.assertFalse(res_fe.adapter_loaded)

        # Test Security routing
        res_sec = router.route_and_switch("Check for SQL injection and CWE-89 vulnerabilities in JWT auth")
        self.assertEqual(res_sec.detected_domain, "security")
        self.assertEqual(res_sec.selected_adapter, "lora_security_v3")

        # Test Algorithms routing
        res_algo = router.route_and_switch("Solve traveling salesperson problem with MCTS dynamic programming")
        self.assertEqual(res_algo.detected_domain, "algorithms")
        self.assertEqual(res_algo.selected_adapter, "lora_algorithms_v3")

        # An unmatched prompt must report 0.0 confidence, not the 0.96 the
        # old code returned for every input including this fall-through.
        res_none = router.route_and_switch("xyzzy qwerty plugh")
        self.assertEqual(res_none.detected_domain, "general")
        self.assertEqual(res_none.confidence, 0.0)
        self.assertEqual(res_none.matched_keywords, [])
        # A clean single-domain hit must score higher than the fall-through.
        self.assertGreater(res_fe.confidence, res_none.confidence)

    def test_spics_fuzz_engine_executes_code_and_counts_real_crashes(self):
        fuzzer = SPICSFuzzEngine(default_trials=25)
        code = '''def solve(x):
    return {"res": x}
'''
        res: FuzzPropertyResult = fuzzer.fuzz_test_code(code, function_name="solve", num_trials=25)
        self.assertEqual(res.total_fuzz_trials, 25)
        self.assertEqual(res.passed_trials, 25)
        self.assertEqual(res.invariant_resilience_pct, 100.0)
        self.assertGreaterEqual(res.execution_time_ms, 0.0)
        self.assertIsNone(res.hardened_patch_code)
        self.assertTrue(res.is_real_execution)

        # This function crashes on several corpus payloads, so the engine must
        # report a real failure instead of inventing a hardened patch.
        crashing = '''def solve(x):
    return x + 1
'''
        crash_res = fuzzer.fuzz_test_code(crashing, function_name="solve", num_trials=10)
        self.assertGreater(crash_res.failed_trials, 0)
        self.assertLess(crash_res.invariant_resilience_pct, 100.0)
        self.assertTrue(crash_res.crashed_payloads)
        self.assertIsNone(crash_res.hardened_patch_code)

