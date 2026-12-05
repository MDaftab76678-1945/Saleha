"""
Tests for Kanerva Hyperdimensional Computing (HDC) Memory Engine.

Verifies true Vector Symbolic Architecture (VSA) algebraic properties:
- Deterministic pseudo-orthogonal bipolar encoding
- Binding self-inverse property: bind(v1, bind(v1, v2)) == v2
- Superposition bundling preserving similarity
- Permutation cyclic order shift
- HDCMemoryStore associative query and bound recall
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from saleha.core.memory.hdc_memory import (
    DIMENSION,
    HDCMemoryStore,
    cosine_similarity,
    encode_stack_trace,
    hash_string_to_vector,
    vsa_bind,
    vsa_bundle,
    vsa_permute,
)


class HDCMemoryTests(unittest.TestCase):
    def test_deterministic_bipolar_encoding(self) -> None:
        v1 = hash_string_to_vector("bug: IndexError")
        v2 = hash_string_to_vector("bug: IndexError")
        v3 = hash_string_to_vector("unrelated syntax error")

        self.assertEqual(len(v1), DIMENSION)
        self.assertEqual(v1, v2)
        # All elements must be bipolar {-1, 1}
        self.assertTrue(all(x in (-1, 1) for x in v1))

        # Distinct strings should be quasi-orthogonal
        sim = cosine_similarity(v1, v3)
        self.assertLess(abs(sim), 0.15)

    def test_vsa_binding_self_inverse(self) -> None:
        v_role = hash_string_to_vector("role: variable")
        v_filler = hash_string_to_vector("filler: user_id")

        # Binding: v_bound = v_role * v_filler
        v_bound = vsa_bind(v_role, v_filler)
        self.assertEqual(len(v_bound), DIMENSION)

        # In bipolar space, binding with role again recovers the filler:
        # role * (role * filler) == filler
        v_unbound = vsa_bind(v_role, v_bound)
        self.assertEqual(v_unbound, v_filler)

    def test_vsa_bundling_superposition(self) -> None:
        v1 = hash_string_to_vector("vector_alpha")
        v2 = hash_string_to_vector("vector_beta")
        v3 = hash_string_to_vector("vector_gamma")

        bundle = vsa_bundle([v1, v2, v3])
        self.assertEqual(len(bundle), DIMENSION)
        self.assertTrue(all(x in (-1, 1) for x in bundle))

        # Bundle must have positive correlation with each constituent
        self.assertGreater(cosine_similarity(bundle, v1), 0.20)
        self.assertGreater(cosine_similarity(bundle, v2), 0.20)
        self.assertGreater(cosine_similarity(bundle, v3), 0.20)

    def test_vsa_permutation_shift(self) -> None:
        v = hash_string_to_vector("ordered_sequence")
        v_shifted = vsa_permute(v, shift=1)
        self.assertEqual(len(v_shifted), DIMENSION)
        self.assertNotEqual(v, v_shifted)

        # Shifting by full length returns original vector
        v_cycle = vsa_permute(v, shift=DIMENSION)
        self.assertEqual(v, v_cycle)

    def test_memory_store_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "test_hdc.json"
            store = HDCMemoryStore(storage_path=store_path)

            rec = store.store_pattern(
                bug_signature="ZeroDivisionError in calculate_ratio",
                fix_pattern="guard: if denominator == 0: return 0.0",
            )
            self.assertEqual(rec["id"], 1)
            self.assertTrue(store_path.exists())

            # Query exact signature
            hits = store.query_memory("ZeroDivisionError in calculate_ratio", top_k=1)
            self.assertEqual(len(hits), 1)
            self.assertGreater(hits[0][0], 0.90)
            self.assertIn("guard: if denominator", hits[0][1]["fix_pattern"])

            # Superposition across bundle
            bundle_vec = store.build_superposed_memory()
            self.assertEqual(len(bundle_vec), DIMENSION)

    def test_sequence_and_stack_trace_encoding(self) -> None:
        trace1 = "File 'main.py', line 10\nIndexError: list index out of range"
        trace2 = "File 'main.py', line 10\nIndexError: list index out of range"
        trace3 = "File 'auth.py', line 45\nKeyError: 'token'"

        v_t1 = encode_stack_trace(trace1)
        v_t2 = encode_stack_trace(trace2)
        v_t3 = encode_stack_trace(trace3)

        self.assertEqual(len(v_t1), DIMENSION)
        self.assertEqual(v_t1, v_t2)
        # Quasi-orthogonal to unrelated trace
        self.assertLess(abs(cosine_similarity(v_t1, v_t3)), 0.20)

    def test_bind_and_recall_repair(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "test_repair_hdc.json"
            store = HDCMemoryStore(storage_path=store_path)

            trace = "ZeroDivisionError: division by zero in calculate_mean"
            fix = "if len(items) == 0: return 0.0"

            store.bind_repair(trace, fix, file_context="stats.py")

            # Recall using trace and context
            recalls = store.recall_repair(trace, file_context="stats.py", top_k=1)
            self.assertEqual(len(recalls), 1)
            sim, rec = recalls[0]
            self.assertGreater(sim, 0.90)
            self.assertEqual(rec["fix_pattern"], fix)

    def test_duplicate_record_does_not_grow_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "dedupe_hdc.json"
            store = HDCMemoryStore(storage_path=store_path)

            first = store.bind_repair("IndexError on empty list", "guard length", "a.py")
            second = store.bind_repair("IndexError on empty list", "guard length", "b.py")

            self.assertEqual(first["id"], second["id"])
            self.assertEqual(len(store.memories), 1)
            self.assertEqual(store.memories[0]["file_context"], "b.py")
            stored = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(len(stored), 1)
            self.assertNotIn("bug_vector", stored[0])

    def test_legacy_vector_file_is_compacted_on_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "legacy_hdc.json"
            legacy_payload = [
                {
                    "id": 1,
                    "bug_signature": "KeyError token",
                    "fix_pattern": "use dict.get",
                    "file_context": "auth.py",
                    "bug_vector": [1, -1, 1],
                    "bound_vector": [1, 1, -1],
                },
                {
                    "id": 2,
                    "bug_signature": "KeyError token",
                    "fix_pattern": "use dict.get",
                    "file_context": "auth.py",
                    "bug_vector": [1, -1, 1],
                    "bound_vector": [1, 1, -1],
                },
            ]
            store_path.write_text(json.dumps(legacy_payload), encoding="utf-8")

            store = HDCMemoryStore(storage_path=store_path)

            self.assertEqual(len(store.memories), 1)
            self.assertEqual(store.last_save_error, "")
            compacted = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(len(compacted), 1)
            self.assertEqual(
                sorted(compacted[0].keys()),
                ["bug_signature", "file_context", "fix_pattern", "id"],
            )

    def test_save_failure_is_reported_and_rolled_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store_path = Path(tmpdir) / "failing_hdc.json"
            store = HDCMemoryStore(storage_path=store_path)

            with patch(
                "saleha.core.memory.hdc_memory.os.replace",
                side_effect=OSError("disk full"),
            ):
                with self.assertRaises(RuntimeError):
                    store.store_pattern("TypeError in parser", "check token type")

            self.assertEqual(len(store.memories), 0)
            self.assertIn("disk full", store.last_save_error)
            self.assertFalse(store_path.exists())


if __name__ == "__main__":
    unittest.main()

