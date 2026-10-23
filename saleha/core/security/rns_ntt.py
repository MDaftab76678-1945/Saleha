"""
Saleha Core: Montgomery Arithmetic + Negacyclic NTT Polynomial Multiply.

The core compute kernel behind Ring-LWE lattice cryptography (CRYSTALS-Kyber,
CRYSTALS-Dilithium): fast multiplication in Z_q[X]/(X^N + 1) via the
Number-Theoretic Transform, with operands carried in the Montgomery domain so
every butterfly product pays one reduction instead of a full division.

Adapted from the bare-metal Rust ``RnsPolynomial`` / ``forward_ntt_channel``
in the research notebook "Cryptographic Acceleration, RNS-NTT & Bare-Metal
CRDT". Two deliberate differences from that listing:

- The notebook's ``montgomery_reduce(high, low, ...)`` never reads ``high`` --
  a dead parameter that silently computes the wrong quotient for any input
  whose value exceeds 64 bits. This module implements the standard reduction
  (CIOS-style, textbook formula) and the test suite pins it against naive
  ``a * b // R`` arithmetic.
- Only single-modulus NTT is implemented. The notebook's RNS channel split
  (CRT recombination across coprime 64-bit moduli) is a parallelisation layer
  on top of this kernel and is not included; callers needing a 256-bit modulus
  must compose channels themselves.

All arithmetic is pure CPython ints (no numpy): local-first, no native build.
The prime ``q`` and transform length ``N`` are caller-chosen; ``NTTPlan``
validates N | (q - 1) / 2 requirements at construction and fails loudly.

Status: reference kernel, no in-repo caller (checked 2026-10-23, see the
D3 entry in NOTEBOOK_IMPORT.md). Nothing here was wired in for appearances:
``pqc_guard`` is honest symmetric SHA3 with no lattice math, and
``merkle_provenance`` is a pure SHA-256 chain, so neither has a
Z_q[X]/(X^N + 1) multiply to perform. A future consumer must arrive with
that real computation, not the other way round.
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

_R = 1 << 64
_WORD_MASK = _R - 1


def _split64(value: int) -> Tuple[int, int]:
    """Split a non-negative int into (low, high) 64-bit words."""
    return value & _WORD_MASK, value >> 64


def _inverse_mod(a: int, m: int) -> int:
    """Modular inverse of a mod m. Raises ValueError if it does not exist."""
    if m <= 0:
        raise ValueError("modulus must be positive")
    a %= m
    if a == 0:
        raise ValueError("0 has no modular inverse")
    # Extended Euclidean algorithm; pow(a, -1, m) is 3.8+ but kept explicit
    # for clarity of the failure path.
    g, x, _y = _egcd(a, m)
    if g != 1:
        raise ValueError(f"{a} is not invertible modulo {m}")
    return x % m


def _egcd(a: int, b: int) -> Tuple[int, int, int]:
    """Extended gcd: returns (g, x, y) with a*x + b*y == g == gcd(a, b)."""
    old_r, r = a, b
    old_s, s = 1, 0
    old_t, t = 0, 1
    while r != 0:
        quotient = old_r // r
        old_r, r = r, old_r - quotient * r
        old_s, s = s, old_s - quotient * s
        old_t, t = t, old_t - quotient * t
    return old_r, old_s, old_t


def _is_power_of_two(n: int) -> bool:
    return n >= 2 and (n & (n - 1)) == 0


def _prime_factors(n: int) -> List[int]:
    """Distinct prime factors of n (trial division; n here is q-1, small)."""
    factors: List[int] = []
    d = 2
    while d * d <= n:
        if n % d == 0:
            factors.append(d)
            while n % d == 0:
                n //= d
        d += 1 if d == 2 else 2
    if n > 1:
        factors.append(n)
    return factors


def _is_primitive_root(g: int, q: int) -> bool:
    """True if g generates the multiplicative group modulo prime q."""
    return all(pow(g, (q - 1) // p_factor, q) != 1
               for p_factor in _prime_factors(q - 1))


def _find_primitive_root(q: int) -> int:
    """Smallest primitive root modulo prime q."""
    for g in range(2, q):
        if _is_primitive_root(g, q):
            return g
    raise ValueError(f"no primitive root found; is {q} prime?")


class Montgomery:
    """Montgomery arithmetic context for modulus q, radix R = 2^64."""

    __slots__ = ("q", "q_inv", "r2")

    def __init__(self, q: int) -> None:
        if q <= 2 or q >= _R:
            raise ValueError(f"modulus must satisfy 2 < q < 2^64, got {q}")
        # q_inv such that q * q_inv == -1 (mod R); standard choice is -q^{-1}.
        self.q = q
        self.q_inv = (-_inverse_mod(q, _R)) & _WORD_MASK
        self.r2 = (_R * _R) % q

    def reduce(self, high: int, low: int) -> int:
        """Montgomery reduction of ``high * R + low`` -> value * R^{-1} mod q."""
        if high < 0 or low < 0:
            raise ValueError("words must be non-negative")
        m = (low * self.q_inv) & _WORD_MASK
        u = (high * _R + low + m * self.q) // _R
        return u % self.q

    def mul(self, a: int, b: int) -> int:
        """Montgomery product: (a * b * R^{-1}) mod q for a, b in [0, q)."""
        if not (0 <= a < self.q and 0 <= b < self.q):
            raise ValueError(f"operands must be in [0, {self.q})")
        low, high = _split64(a * b)
        return self.reduce(high, low)

    def to_montgomery(self, a: int) -> int:
        """Convert a normal-domain residue into the Montgomery domain."""
        return self.mul(a % self.q, self.r2)

    def from_montgomery(self, a: int) -> int:
        """Convert a Montgomery-domain residue back to the normal domain."""
        return self.reduce(0, a)


class NTTPlan:
    """Precomputed twisted negacyclic NTT over Z_q[X]/(X^N + 1).

    Coefficients flow through the transform in the Montgomery domain; the
    twist by powers of psi (a primitive 2N-th root of unity) turns the cyclic
    length-N NTT into a negacyclic transform modulo X^N + 1, which is the
    ring Ring-LWE schemes operate in.
    """

    __slots__ = ("q", "n", "mont", "_omega_mont",
                 "_omega_inv_mont", "_n_inv_mont", "_twist", "_untwist")

    def __init__(self, q: int, n: int) -> None:
        if not _is_power_of_two(n):
            raise ValueError(f"transform length N must be a power of two >= 2, got {n}")
        if (q - 1) % (2 * n) != 0:
            raise ValueError(
                f"q must satisfy 2N | (q - 1) for N={n}; got q={q} with "
                f"(q-1) mod 2N = {(q - 1) % (2 * n)}"
            )
        self.q = q
        self.n = n
        self.mont = Montgomery(q)

        root = _find_primitive_root(q)
        # psi: primitive 2N-th root; omega = psi^2 is a primitive N-th root.
        psi = pow(root, (q - 1) // (2 * n), q)
        omega = (psi * psi) % q
        psi_inv = _inverse_mod(psi, q)
        omega_inv = _inverse_mod(omega, q)
        n_inv = _inverse_mod(n, q)

        self._omega_mont = self.mont.to_montgomery(omega)
        self._omega_inv_mont = self.mont.to_montgomery(omega_inv)
        self._n_inv_mont = self.mont.to_montgomery(n_inv)
        # Twist factors psi^i and psi^{-i}, normal domain, length N.
        self._twist: List[int] = [1] * n
        self._untwist: List[int] = [1] * n
        acc_psi = 1
        acc_psi_inv = 1
        for i in range(n):
            self._twist[i] = acc_psi
            self._untwist[i] = acc_psi_inv
            acc_psi = (acc_psi * psi) % q
            acc_psi_inv = (acc_psi_inv * psi_inv) % q

    @staticmethod
    def _bit_reverse_permutation(values: List[int]) -> List[int]:
        n = len(values)
        bits = n.bit_length() - 1
        out = [0] * n
        for i, value in enumerate(values):
            rev = 0
            x = i
            for _ in range(bits):
                rev = (rev << 1) | (x & 1)
                x >>= 1
            out[rev] = value
        return out

    def _ct_dit(self, coeffs_mont: List[int]) -> List[int]:
        """Cooley-Tukey DIT NTT; input bit-reversed, output natural order."""
        n = self.n
        q = self.q
        mont = self.mont
        a = self._bit_reverse_permutation(list(coeffs_mont))
        length = 2
        while length <= n:
            step = n // length
            # w_len = omega^{step} in Montgomery domain (recomputed per stage).
            omega_normal = self.from_mont(self._omega_mont)
            w_len_normal = pow(omega_normal, step, q)
            w_len = mont.to_montgomery(w_len_normal)
            for block_start in range(0, n, length):
                w = mont.to_montgomery(1)
                half = length // 2
                for j in range(half):
                    left = a[block_start + j]
                    right = mont.mul(a[block_start + j + half], w)
                    a[block_start + j] = (left + right) % q
                    a[block_start + j + half] = (left - right) % q
                    w = mont.mul(w, w_len)
            length *= 2
        return a

    def _gs_int(self, coeffs_mont: List[int]) -> List[int]:
        """Gentleman-Sande DIF inverse NTT (no bit-reverse; paired with CT)."""
        n = self.n
        q = self.q
        mont = self.mont
        a = list(coeffs_mont)
        length = n
        while length >= 2:
            step = n // length
            omega_inv_normal = self.from_mont(self._omega_inv_mont)
            w_len_normal = pow(omega_inv_normal, step, q)
            w_len = mont.to_montgomery(w_len_normal)
            half = length // 2
            for block_start in range(0, n, length):
                w = mont.to_montgomery(1)
                for j in range(half):
                    top = a[block_start + j]
                    bottom = a[block_start + j + half]
                    a[block_start + j] = (top + bottom) % q
                    diff = mont.mul((top - bottom) % q, w)
                    a[block_start + j + half] = diff
                    w = mont.mul(w, w_len)
            length //= 2
        # Scale by N^{-1} (Montgomery multiply), then undo CT's bit-reverse.
        a = [mont.mul(value, self._n_inv_mont) for value in a]
        return self._bit_reverse_permutation(a)

    def from_mont(self, value: int) -> int:
        """Normal-domain residue from Montgomery domain (public helper)."""
        return self.mont.from_montgomery(value)

    def to_mont(self, value: int) -> int:
        """Montgomery-domain residue from a normal-domain value."""
        return self.mont.to_montgomery(value % self.q)

    def forward(self, coeffs: Sequence[int]) -> List[int]:
        """Twisted negacyclic forward NTT; returns Montgomery-domain values."""
        n = self.n
        q = self.q
        if len(coeffs) != n:
            raise ValueError(f"expected {n} coefficients, got {len(coeffs)}")
        twisted = [(int(c) % q) * self._twist[i] % q for i, c in enumerate(coeffs)]
        mont_coeffs = [self.mont.to_montgomery(c) for c in twisted]
        return self._ct_dit(mont_coeffs)

    def inverse(self, coeffs_mont: Sequence[int]) -> List[int]:
        """Twisted negacyclic inverse NTT; input Montgomery domain, output normal."""
        n = self.n
        q = self.q
        if len(coeffs_mont) != n:
            raise ValueError(f"expected {n} coefficients, got {len(coeffs_mont)}")
        untwisted_mont = self._gs_int(list(coeffs_mont))
        normal = [self.mont.from_montgomery(c) for c in untwisted_mont]
        return [normal[i] * self._untwist[i] % q for i in range(n)]

    def multiply(self, a: Sequence[int], b: Sequence[int]) -> List[int]:
        """Product a*b in Z_q[X]/(X^N + 1) (negacyclic convolution)."""
        n = self.n
        if len(a) != n or len(b) != n:
            raise ValueError(f"both operands must have exactly {n} coefficients")
        a_hat = self.forward(a)
        b_hat = self.forward(b)
        pointwise = [self.mont.mul(x, y) for x, y in zip(a_hat, b_hat, strict=True)]
        return self.inverse(pointwise)

    @staticmethod
    def schoolbook_negacyclic(
        a: Sequence[int], b: Sequence[int], q: int
    ) -> List[int]:
        """Reference O(N^2) product in Z_q[X]/(X^N + 1); tests pin NTT to this."""
        n = len(a)
        if len(b) != n:
            raise ValueError("operands must have equal length")
        out = [0] * n
        for i, a_i in enumerate(a):
            for j, b_j in enumerate(b):
                if a_i == 0 or b_j == 0:
                    continue
                k = i + j
                product = (a_i % q) * (b_j % q)
                if k < n:
                    out[k] = (out[k] + product) % q
                else:
                    # X^N == -1 in the ring, so folds back negated.
                    out[k - n] = (out[k - n] - product) % q
        return out
