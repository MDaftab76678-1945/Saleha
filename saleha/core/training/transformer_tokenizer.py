"""Byte-level BPE tokenizer for Saleha's local transformer stack.

Torch-free and deterministic. Token id layout for a vocabulary of size N:

- ids 0..255 are the raw UTF-8 bytes, so any byte sequence encodes and decodes
  without an unknown-token fallback;
- when N >= 257, ids 256.. are learned BPE merges in training order and the
  last id (N-1) is reserved as end-of-sequence;
- N == 256 has no merges and no EOS token (the preset nano models use it).

Merges are learned greedily by pair frequency with lexicographic tie-breaking,
so training the same corpus twice produces the same tokenizer.
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

TOKENIZER_FORMAT = "saleha-bpe-v1"
MIN_VOCAB_SIZE = 256
BASE_VOCAB_SIZE = 256
EOS_RESERVE = 1


def _validate_vocab_size(vocab_size: int) -> None:
    if not isinstance(vocab_size, int) or isinstance(vocab_size, bool):
        raise ValueError("vocab_size must be an integer")
    if vocab_size < MIN_VOCAB_SIZE:
        raise ValueError(
            f"vocab_size must be at least {MIN_VOCAB_SIZE} for byte-level BPE"
        )


class BPETokenizer:
    """Deterministic byte-level BPE tokenizer."""

    def __init__(
        self,
        vocab_size: int,
        merges: Optional[Sequence[Sequence[int]]] = None,
        eos_id: Optional[int] = None,
    ) -> None:
        _validate_vocab_size(vocab_size)
        self.vocab_size = int(vocab_size)
        max_merges = max(0, self.vocab_size - BASE_VOCAB_SIZE - EOS_RESERVE)
        raw_merges = list(merges or [])
        expected_eos = self.vocab_size - 1 if self.vocab_size >= BASE_VOCAB_SIZE + EOS_RESERVE else None
        if eos_id is not None and expected_eos is not None and eos_id != expected_eos:
            raise ValueError(
                f"eos_id must be {expected_eos} for vocab_size {self.vocab_size}"
            )
        if eos_id is not None and expected_eos is None:
            raise ValueError(
                f"vocab_size {self.vocab_size} leaves no room for eos_id"
            )

        self.merges: List[Tuple[int, int]] = []
        self._token_bytes: Dict[int, bytes] = {i: bytes([i]) for i in range(BASE_VOCAB_SIZE)}
        for rank, pair in enumerate(raw_merges):
            if len(pair) != 2:
                raise ValueError(f"merge {rank} must be a pair, got {pair!r}")
            left, right = int(pair[0]), int(pair[1])
            new_id = BASE_VOCAB_SIZE + rank
            valid_ids = set(range(BASE_VOCAB_SIZE)) | {
                BASE_VOCAB_SIZE + i for i in range(rank)
            }
            if left not in valid_ids or right not in valid_ids:
                raise ValueError(
                    f"merge {rank} references an id outside the tokens built so far: "
                    f"({left}, {right})"
                )
            if rank >= max_merges:
                raise ValueError(
                    f"vocab_size {self.vocab_size} allows at most {max_merges} merges, "
                    f"got {len(raw_merges)}"
                )
            self.merges.append((left, right))
            self._token_bytes[new_id] = self._token_bytes[left] + self._token_bytes[right]
        if self.vocab_size >= BASE_VOCAB_SIZE + EOS_RESERVE:
            self.eos_id: Optional[int] = self.vocab_size - 1
        else:
            self.eos_id = None
        self._pair_rank: Dict[Tuple[int, int], int] = {
            pair: rank for rank, pair in enumerate(self.merges)
        }

    def __len__(self) -> int:
        return self.vocab_size

    @property
    def num_merges(self) -> int:
        return len(self.merges)

    def encode_bytes(self, data: bytes) -> List[int]:
        if self.vocab_size < BASE_VOCAB_SIZE:
            raise ValueError("byte-level encoding requires vocab_size >= 256")
        ids = list(data)
        while len(ids) > 1:
            best_rank: Optional[int] = None
            best_pair: Optional[Tuple[int, int]] = None
            for pos in range(len(ids) - 1):
                pair = (ids[pos], ids[pos + 1])
                rank = self._pair_rank.get(pair)
                if rank is not None and (best_rank is None or rank < best_rank):
                    best_rank = rank
                    best_pair = pair
            if best_pair is None or best_rank is None:
                break
            new_id = BASE_VOCAB_SIZE + best_rank
            merged: List[int] = []
            pos = 0
            while pos < len(ids):
                if (
                    pos + 1 < len(ids)
                    and ids[pos] == best_pair[0]
                    and ids[pos + 1] == best_pair[1]
                ):
                    merged.append(new_id)
                    pos += 2
                else:
                    merged.append(ids[pos])
                    pos += 1
            ids = merged
        return ids

    def encode(self, text: str, add_eos: bool = False) -> List[int]:
        ids = self.encode_bytes(text.encode("utf-8"))
        if add_eos and self.eos_id is not None:
            ids.append(self.eos_id)
        return ids

    def decode(self, ids: Iterable[int]) -> str:
        out = bytearray()
        for raw_id in ids:
            token_id = int(raw_id)
            if self.eos_id is not None and token_id == self.eos_id:
                continue
            chunk = self._token_bytes.get(token_id)
            if chunk is None:
                raise ValueError(
                    f"unknown token id {token_id} for vocab_size {self.vocab_size}"
                )
            out.extend(chunk)
        return bytes(out).decode("utf-8", errors="replace")

    def to_dict(self) -> Dict[str, object]:
        return {
            "format": TOKENIZER_FORMAT,
            "vocab_size": self.vocab_size,
            "eos_id": self.eos_id,
            "merges": [[left, right] for left, right in self.merges],
        }

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.to_dict(), fh, indent=2, ensure_ascii=False)
            os.replace(tmp, target)
        except OSError:
            with contextlib.suppress(OSError):
                if tmp.exists():
                    tmp.unlink()
            raise
        return target

    @classmethod
    def load(cls, path: str | Path) -> "BPETokenizer":
        source = Path(path)
        if not source.is_file():
            raise FileNotFoundError(f"tokenizer not found: {source}")
        try:
            with open(source, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"tokenizer file is not valid JSON: {source}") from exc
        if not isinstance(payload, dict):
            raise ValueError("tokenizer payload must be a JSON object")
        if payload.get("format") != TOKENIZER_FORMAT:
            raise ValueError(
                f"not a {TOKENIZER_FORMAT} tokenizer: {source}"
            )
        vocab_size = payload.get("vocab_size")
        merges = payload.get("merges")
        eos_id = payload.get("eos_id")
        if not isinstance(vocab_size, int) or isinstance(vocab_size, bool):
            raise ValueError("tokenizer payload has invalid vocab_size")
        _validate_vocab_size(vocab_size)
        if not isinstance(merges, list):
            raise ValueError("tokenizer payload has invalid merges list")
        if not isinstance(eos_id, int) or isinstance(eos_id, bool):
            raise ValueError("tokenizer payload has invalid eos_id")
        expected_eos = vocab_size - 1 if vocab_size >= BASE_VOCAB_SIZE + EOS_RESERVE else None
        if eos_id != expected_eos:
            raise ValueError(
                f"tokenizer eos_id {eos_id!r} does not match vocab_size {vocab_size}"
            )
        return cls(vocab_size=vocab_size, merges=merges, eos_id=eos_id)


def train_bpe(text: str, vocab_size: int) -> BPETokenizer:
    """Train a byte-level BPE tokenizer on ``text`` up to ``vocab_size`` ids."""
    _validate_vocab_size(vocab_size)
    data = text.encode("utf-8")
    max_merges = max(0, vocab_size - BASE_VOCAB_SIZE - EOS_RESERVE)
    sequence = list(data)
    merges: List[Tuple[int, int]] = []
    for rank in range(max_merges):
        counts: Dict[Tuple[int, int], int] = {}
        for left, right in zip(sequence, sequence[1:], strict=False):
            pair = (left, right)
            counts[pair] = counts.get(pair, 0) + 1
        best_pair: Optional[Tuple[int, int]] = None
        best_count = 1
        for pair in sorted(counts):
            count = counts[pair]
            if count > best_count:
                best_count = count
                best_pair = pair
        if best_pair is None:
            break
        new_id = BASE_VOCAB_SIZE + rank
        merged: List[int] = []
        pos = 0
        while pos < len(sequence):
            if (
                pos + 1 < len(sequence)
                and sequence[pos] == best_pair[0]
                and sequence[pos + 1] == best_pair[1]
            ):
                merged.append(new_id)
                pos += 2
            else:
                merged.append(sequence[pos])
                pos += 1
        sequence = merged
        merges.append(best_pair)
    return BPETokenizer(vocab_size=vocab_size, merges=merges)
