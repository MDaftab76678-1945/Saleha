"""Unit tests for Montgomery arithmetic and the negacyclic NTT kernel."""

from __future__ import annotations

import random
import unittest

from saleha.core.security.rns_ntt import NTTPlan, Montgomery, _inverse_mod

# q = 7681 is NTT-friendly: q - 1 = 7680 = 2^8 * 30, so 2N | (q - 1) holds
# for every power-of-two N up to 256.
_Q = 7681
_R = 1 << 64


class TestMontgomery(unittest.TestCase):
    def setUp(self) -> None:
        self.mont = Montgomery(_Q)

    def test_roundtrip_to_and_from(self) -> None:
        for a in range(_Q):
            self.assertEqual(self.mont.from_montgomery(self.mont.to_montgomery(a)), a)

    def test_mul_matches_naive_product(self) -> None:
        rng = random.Random(1234)
        for _ in range(500):
            a = rng.randrange(_Q)
            b = rng.randrange(_Q)
            got = self.mont.from_montgomery(self.mont.mul(
                self.mont.to_montgomery(a), self.mont.to_montgomery(b)
            ))
            self.assertEqual(got, (a * b) % _Q)

    def test_reduce_uses_both_words(self) -> None:
        """Pin the fix for the notebook's dead-``high``-parameter bug.

        ``reduce(high, low)`` must equal ``(high * R + low) * R^{-1} mod q``.
        With high != 0 the notebook's Rust code silently dropped ``high`` and
        returned the wrong residue; this test fails if that regresses.
        """
        r_inv = _inverse_mod(_R, _Q)
        rng = random.Random(99)
        for _ in range(200):
            a = rng.randrange(_Q)
            b = rng.randrange(_Q)
            product = a * b
            low = product & (_R - 1)
            high = product >> 64
            got = self.mont.reduce(high, low)
            expected = (product * r_inv) % _Q
            self.assertEqual(got, expected)

    def test_rejects_out_of_range_modulus(self) -> None:
        with self.assertRaises(ValueError):
            Montgomery(2)
        with self.assertRaises(ValueError):
            Montgomery(_R)

    def test_mul_rejects_operands_out_of_range(self) -> None:
        with self.assertRaises(ValueError):
            self.mont.mul(_Q, 1)
        with self.assertRaises(ValueError):
            self.mont.mul(1, -1)


class TestNTTPlanConstruction(unittest.TestCase):
    def test_valid_plan_constructs(self) -> None:
        plan = NTTPlan(_Q, 16)
        self.assertEqual(plan.q, _Q)
        self.assertEqual(plan.n, 16)

    def test_rejects_non_power_of_two_length(self) -> None:
        with self.assertRaises(ValueError):
            NTTPlan(_Q, 12)

    def test_rejects_length_not_dividing_q_minus_one(self) -> None:
        # 2 * 512 = 1024 does not divide 7680.
        with self.assertRaises(ValueError):
            NTTPlan(_Q, 512)


class TestNTTRoundTrip(unittest.TestCase):
    def test_inverse_undoes_forward(self) -> None:
        plan = NTTPlan(_Q, 16)
        rng = random.Random(7)
        for _ in range(50):
            coeffs = [rng.randrange(_Q) for _ in range(16)]
            recovered = plan.inverse(plan.forward(coeffs))
            self.assertEqual(recovered, coeffs)


class TestNegacyclicMultiply(unittest.TestCase):
    def _check_against_schoolbook(self, n: int, seed: int) -> None:
        plan = NTTPlan(_Q, n)
        rng = random.Random(seed)
        for _ in range(30):
            a = [rng.randrange(_Q) for _ in range(n)]
            b = [rng.randrange(_Q) for _ in range(n)]
            got = plan.multiply(a, b)
            want = NTTPlan.schoolbook_negacyclic(a, b, _Q)
            self.assertEqual(got, want, f"n={n} seed={seed} a={a} b={b}")

    def test_matches_schoolbook_n8(self) -> None:
        self._check_against_schoolbook(8, seed=1)

    def test_matches_schoolbook_n16(self) -> None:
        self._check_against_schoolbook(16, seed=2)

    def test_known_small_product(self) -> None:
        # (1 + X) * (1 + X) = 1 + 2X + X^2 in Z_q[X]/(X^N + 1), N >= 4.
        n = 8
        plan = NTTPlan(_Q, n)
        a = [1, 1] + [0] * (n - 2)
        got = plan.multiply(a, a)
        expected = [1, 2, 1] + [0] * (n - 3)
        self.assertEqual(got, expected)

    def test_negacyclic_fold_at_boundary(self) -> None:
        # X^{N-1} * X = X^N == -1, so the product lands at index 0 as q - 1.
        n = 8
        plan = NTTPlan(_Q, n)
        a = [0] * (n - 1) + [1]
        b = [0, 1] + [0] * (n - 2)
        got = plan.multiply(a, b)
        expected = [(_Q - 1)] + [0] * (n - 1)
        self.assertEqual(got, expected)

    def test_zero_operand_gives_zero(self) -> None:
        plan = NTTPlan(_Q, 8)
        a = [3, 1, 4, 1, 5, 9, 2, 6]
        zeros = [0] * 8
        self.assertEqual(plan.multiply(a, zeros), [0] * 8)
        self.assertEqual(plan.multiply(zeros, a), [0] * 8)

    def test_operand_length_validated(self) -> None:
        plan = NTTPlan(_Q, 8)
        with self.assertRaises(ValueError):
            plan.multiply([1, 2, 3], [1, 2, 3])
        with self.assertRaises(ValueError):
            plan.forward([1, 2])
        with self.assertRaises(ValueError):
            plan.inverse([1, 2])


if __name__ == "__main__":
    unittest.main()
