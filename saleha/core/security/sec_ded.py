"""
Saleha Core: Hamming (72, 64) SEC-DED Error Correction.

Systematic block code used by the STT-MRAM controller in the research
notebook "UNIMAX-ABSOLUTE Multi-Language Containment Subsystem Workspace":
64 data bits, 7 Hamming parity bits at the power-of-two positions 1..64 of a
71-bit frame, and one overall parity bit at position 72. Any single-bit flip
is corrected in flight (SEC); any double-bit flip raises an error flag
(DED -- SLVERR + interrupt) instead of returning corrupted data.

Ported from the notebook's Rust reference model (``hamming72_64_encode`` /
``hamming72_64_decode``). The notebook's *SystemVerilog* "SEC-DED" block is
NOT this code -- it XOR-folds data bits into 8 parity bits with no
position-to-syndrome mapping, so its syndrome cannot identify the errored
bit. This module implements the genuine positioned-parity construction, and
the test suite pins it by brute force: every one of the 72 single-bit flips
must be corrected, and every one of the 2556 double-bit flips must be
detected, for fixed payloads.

All arithmetic is pure CPython ints (no numpy): local-first, no native build.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

CODEWORD_BITS: Final = 72
DATA_BITS: Final = 64
_PARITY_POSITIONS: Final = (1, 2, 4, 8, 16, 32, 64)
_FRAME_BITS: Final = 71
_OVERALL_PARITY_SHIFT: Final = CODEWORD_BITS - 1


@dataclass(frozen=True)
class SecDedResult:
    """Outcome of decoding one 72-bit codeword."""

    corrected_data: int
    slverr: bool
    ecc_ded_irq: bool
    single_bit_corrected: bool


def encode(data: int) -> int:
    """Encode 64 data bits into a 72-bit SEC-DED codeword."""
    if isinstance(data, bool) or not isinstance(data, int):
        raise TypeError(f"data must be an int, got {type(data).__name__}")
    if data < 0 or data >= (1 << DATA_BITS):
        raise ValueError(f"data must fit in {DATA_BITS} bits, got {data}")

    codeword = 0
    d_idx = 0
    for pos in range(1, _FRAME_BITS + 1):
        if pos & (pos - 1):
            if (data >> d_idx) & 1:
                codeword |= 1 << (pos - 1)
            d_idx += 1

    for p_pos in _PARITY_POSITIONS:
        parity = 0
        for k in range(1, _FRAME_BITS + 1):
            if k & p_pos:
                parity ^= (codeword >> (k - 1)) & 1
        codeword |= parity << (p_pos - 1)

    overall_parity = codeword.bit_count() & 1
    codeword |= overall_parity << _OVERALL_PARITY_SHIFT
    return codeword


def decode(codeword: int) -> SecDedResult:
    """Decode a 72-bit codeword: correct 1-bit errors, flag 2-bit errors."""
    if isinstance(codeword, bool) or not isinstance(codeword, int):
        raise TypeError(f"codeword must be an int, got {type(codeword).__name__}")
    if codeword < 0 or codeword >= (1 << CODEWORD_BITS):
        raise ValueError(
            f"codeword must fit in {CODEWORD_BITS} bits, got {codeword}"
        )

    syndrome = 0
    for p_pos in _PARITY_POSITIONS:
        parity = 0
        for k in range(1, _FRAME_BITS + 1):
            if k & p_pos:
                parity ^= (codeword >> (k - 1)) & 1
        if parity:
            syndrome |= p_pos

    overall_parity_err = (codeword.bit_count() & 1) != 0

    fixed = codeword
    slverr = False
    ecc_ded_irq = False
    single_bit_corrected = False

    if syndrome == 0 and not overall_parity_err:
        pass
    elif overall_parity_err:
        if 1 <= syndrome <= _FRAME_BITS:
            fixed ^= 1 << (syndrome - 1)
        single_bit_corrected = True
    else:
        slverr = True
        ecc_ded_irq = True

    data = 0
    d_idx = 0
    for pos in range(1, _FRAME_BITS + 1):
        if pos & (pos - 1):
            if (fixed >> (pos - 1)) & 1:
                data |= 1 << d_idx
            d_idx += 1

    return SecDedResult(
        corrected_data=0 if slverr else data,
        slverr=slverr,
        ecc_ded_irq=ecc_ded_irq,
        single_bit_corrected=single_bit_corrected,
    )
