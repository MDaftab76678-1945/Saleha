"""Unit tests for the swarm LWW CRDT state store."""

from __future__ import annotations

import unittest

from saleha.core.swarm.crdt_state import CRDTStateStore, LWWRegister, MonotonicTimestamp


class TestMonotonicTimestamp(unittest.TestCase):
    def test_total_order_wall_clock_then_sequence(self) -> None:
        self.assertLess(
            MonotonicTimestamp(100, 9),
            MonotonicTimestamp(101, 0),
        )
        self.assertLess(
            MonotonicTimestamp(100, 1),
            MonotonicTimestamp(100, 2),
        )
        self.assertEqual(
            MonotonicTimestamp(100, 2),
            MonotonicTimestamp(100, 2),
        )

    def test_negative_fields_rejected(self) -> None:
        with self.assertRaises(ValueError):
            MonotonicTimestamp(-1, 0)
        with self.assertRaises(ValueError):
            MonotonicTimestamp(0, -1)


class TestCRDTStateStore(unittest.TestCase):
    def test_new_key_mutation_wins(self) -> None:
        store = CRDTStateStore()
        self.assertTrue(store.mutate(b"k", b"v1", MonotonicTimestamp(1, 0)))
        self.assertEqual(len(store), 1)
        reg = store.get(b"k")
        self.assertIsNotNone(reg)
        self.assertEqual(reg.value, b"v1")

    def test_stale_and_equal_timestamps_rejected(self) -> None:
        store = CRDTStateStore()
        self.assertTrue(store.mutate(b"k", b"v2", MonotonicTimestamp(5, 0)))
        self.assertFalse(store.mutate(b"k", b"v1", MonotonicTimestamp(4, 9)))
        self.assertFalse(store.mutate(b"k", b"v3", MonotonicTimestamp(5, 0)))
        self.assertEqual(store.get(b"k").value, b"v2")

    def test_newer_timestamp_wins(self) -> None:
        store = CRDTStateStore()
        store.mutate(b"k", b"old", MonotonicTimestamp(1, 0))
        self.assertTrue(store.mutate(b"k", b"new", MonotonicTimestamp(1, 1)))
        self.assertEqual(store.get(b"k").value, b"new")

    def test_capacity_rejects_new_keys_but_allows_updates(self) -> None:
        store = CRDTStateStore(max_keys=1)
        self.assertTrue(store.mutate(b"a", b"1", MonotonicTimestamp(1, 0)))
        self.assertFalse(store.mutate(b"b", b"2", MonotonicTimestamp(2, 0)))
        self.assertTrue(store.mutate(b"a", b"3", MonotonicTimestamp(3, 0)))
        self.assertEqual(len(store), 1)
        self.assertEqual(store.get(b"a").value, b"3")

    def test_zero_capacity_rejects_everything(self) -> None:
        store = CRDTStateStore(max_keys=0)
        self.assertFalse(store.mutate(b"a", b"1", MonotonicTimestamp(1, 0)))
        self.assertEqual(len(store), 0)

    def test_negative_capacity_rejected(self) -> None:
        with self.assertRaises(ValueError):
            CRDTStateStore(max_keys=-1)

    def test_merge_converges_interleaved_replicas(self) -> None:
        a = CRDTStateStore()
        b = CRDTStateStore()
        # Same key, concurrent writes: b's write is newer and must win everywhere.
        a.mutate(b"x", b"from_a", MonotonicTimestamp(10, 0))
        b.mutate(b"x", b"from_b", MonotonicTimestamp(20, 0))
        # Disjoint keys on each side.
        a.mutate(b"only_a", b"a", MonotonicTimestamp(11, 0))
        b.mutate(b"only_b", b"b", MonotonicTimestamp(21, 0))

        a.merge(b)
        b.merge(a)

        for store in (a, b):
            self.assertEqual(store.get(b"x").value, b"from_b")
            self.assertEqual(store.get(b"only_a").value, b"a")
            self.assertEqual(store.get(b"only_b").value, b"b")
        self.assertEqual(a.snapshot(), b.snapshot())

    def test_merge_is_idempotent_and_self_merge_is_noop(self) -> None:
        a = CRDTStateStore()
        b = CRDTStateStore()
        a.mutate(b"k", b"v", MonotonicTimestamp(1, 0))
        b.mutate(b"k", b"v2", MonotonicTimestamp(2, 0))
        first = a.merge(b)
        self.assertEqual(first, 1)
        self.assertEqual(a.merge(b), 0)
        self.assertEqual(a.merge(a), 0)
        self.assertEqual(a.get(b"k").value, b"v2")

    def test_merge_registers_explicit_payload(self) -> None:
        store = CRDTStateStore()
        regs = [
            LWWRegister(b"p", b"1", MonotonicTimestamp(1, 0)),
            LWWRegister(b"q", b"2", MonotonicTimestamp(2, 0)),
        ]
        self.assertEqual(store.merge_registers(regs), 2)
        self.assertEqual(store.merge_registers(regs), 0)

    def test_type_validation(self) -> None:
        store = CRDTStateStore()
        with self.assertRaises(TypeError):
            store.mutate("not-bytes", b"v", MonotonicTimestamp(1, 0))  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            store.mutate(b"k", "not-bytes", MonotonicTimestamp(1, 0))  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            store.mutate(b"k", b"v", 123)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            store.merge("not-a-store")  # type: ignore[arg-type]

    def test_contains_len_iter_snapshot(self) -> None:
        store = CRDTStateStore()
        store.mutate(b"a", b"1", MonotonicTimestamp(1, 0))
        store.mutate(b"b", b"2", MonotonicTimestamp(2, 0))
        self.assertIn(b"a", store)
        self.assertNotIn(b"zz", store)
        self.assertEqual(len(store), 2)
        self.assertEqual(sorted(store), [b"a", b"b"])
        snap = store.snapshot()
        self.assertEqual(set(snap.keys()), {b"a", b"b"})
        # snapshot is a copy: mutating the copy must not touch the store.
        snap.clear()
        self.assertEqual(len(store), 2)


if __name__ == "__main__":
    unittest.main()
