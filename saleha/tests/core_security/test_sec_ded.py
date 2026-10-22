"""
Tests for saleha.core.security.sec_ded -- Hamming (72, 64) SEC-DED.

Proves real behaviour, not shape:
- clean roundtrip for boundary and random payloads,
- brute force: all 72 single-bit flips are corrected in flight,
- brute force: all C(72,2)=2556 double-bit flips are flagged, never
  silently returned as corrupted data,
- out-of-range and wrong-type inputs fail loudly.
"""

from __future__ import annotations

import itertools
import random

import pytest

from saleha.core.security.sec_ded import (
    CODEWORD_BITS,
    DATA_BITS,
    decode,
    encode,
)

_MAX_DATA = (1 << DATA_BITS) - 1
_BOUNDARY_PAYLOADS = (0, 1, 2, 0xDEADBEEF, 0x7FFFFFFFFFFFFFFF, _MAX_DATA)


def test_clean_roundtrip_boundary_payloads() -> None:
    for payload in _BOUNDARY_PAYLOADS:
        result = decode(encode(payload))
        assert result.corrected_data == payload
        assert result.slverr is False
        assert result.ecc_ded_irq is False
        assert result.single_bit_corrected is False


def test_clean_roundtrip_random_payloads() -> None:
    rng = random.Random(20261023)
    for _ in range(200):
        payload = rng.randrange(0, 1 << DATA_BITS)
        result = decode(encode(payload))
        assert result.corrected_data == payload
        assert result.slverr is False
        assert result.single_bit_corrected is False


def test_encode_codeword_fits_72_bits() -> None:
    for payload in _BOUNDARY_PAYLOADS:
        codeword = encode(payload)
        assert 0 <= codeword < (1 << CODEWORD_BITS)


def test_all_single_bit_flips_corrected() -> None:
    for payload in _BOUNDARY_PAYLOADS:
        codeword = encode(payload)
        for bit in range(CODEWORD_BITS):
            result = decode(codeword ^ (1 << bit))
            assert result.slverr is False, (payload, bit)
            assert result.ecc_ded_irq is False, (payload, bit)
            assert result.single_bit_corrected is True, (payload, bit)
            assert result.corrected_data == payload, (payload, bit)


def test_all_double_bit_flips_detected() -> None:
    for payload in (0, 0xDEADBEEF, _MAX_DATA):
        codeword = encode(payload)
        for bit1, bit2 in itertools.combinations(range(CODEWORD_BITS), 2):
            result = decode(codeword ^ (1 << bit1) ^ (1 << bit2))
            assert result.slverr is True, (payload, bit1, bit2)
            assert result.ecc_ded_irq is True, (payload, bit1, bit2)
            assert result.single_bit_corrected is False, (payload, bit1, bit2)
            assert result.corrected_data == 0, (payload, bit1, bit2)


def test_random_single_flip_corrected() -> None:
    rng = random.Random(42)
    for _ in range(100):
        payload = rng.randrange(0, 1 << DATA_BITS)
        bit = rng.randrange(CODEWORD_BITS)
        result = decode(encode(payload) ^ (1 << bit))
        assert result.corrected_data == payload
        assert result.single_bit_corrected is True


def test_overall_parity_bit_flip_alone_corrected() -> None:
    payload = 0x1234567890ABCDEF
    codeword = encode(payload)
    result = decode(codeword ^ (1 << (CODEWORD_BITS - 1)))
    assert result.corrected_data == payload
    assert result.single_bit_corrected is True
    assert result.slverr is False


def test_encode_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        encode(-1)
    with pytest.raises(ValueError):
        encode(1 << DATA_BITS)


def test_decode_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        decode(-1)
    with pytest.raises(ValueError):
        decode(1 << CODEWORD_BITS)


def test_rejects_non_int() -> None:
    with pytest.raises(TypeError):
        encode("not an int")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        encode(True)
    with pytest.raises(TypeError):
        decode(3.14)  # type: ignore[arg-type]
