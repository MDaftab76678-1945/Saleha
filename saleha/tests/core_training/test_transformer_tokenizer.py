"""Tests for the byte-level BPE tokenizer (torch-free)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saleha.core.training.transformer_tokenizer import (
    TOKENIZER_FORMAT,
    BPETokenizer,
    train_bpe,
)


def test_train_bpe_roundtrip_and_compression() -> None:
    text = "the quick brown fox jumps over the lazy dog. " * 30
    tok = train_bpe(text, 300)
    assert tok.vocab_size == 300
    assert tok.eos_id == 299
    assert tok.num_merges > 0
    encoded = tok.encode(text)
    assert len(encoded) < len(text.encode("utf-8"))
    assert tok.decode(encoded) == text
    with_eos = tok.encode(text, add_eos=True)
    assert with_eos[-1] == tok.eos_id
    assert tok.decode(with_eos) == text


def test_vocab_256_is_raw_bytes_without_eos() -> None:
    tok = train_bpe("abcdef", 256)
    assert tok.eos_id is None
    assert tok.merges == []
    assert tok.encode("abc") == [97, 98, 99]
    assert tok.encode("abc", add_eos=True) == [97, 98, 99]
    assert tok.decode([97, 98, 99]) == "abc"


def test_training_is_deterministic() -> None:
    text = "abab cdcd efef abab ghgh cdcd " * 5
    first = train_bpe(text, 280)
    second = train_bpe(text, 280)
    assert first.merges == second.merges
    assert first.encode(text) == second.encode(text)


def test_unicode_roundtrip_through_bytes() -> None:
    text = "namaste duniya, yeh saleha hai. Hindi: यह एक परीक्षण है."
    tok = train_bpe(text, 300)
    assert tok.decode(tok.encode(text)) == text


def test_small_corpus_stops_training_early_but_stays_valid() -> None:
    tok = train_bpe("aaaa", 400)
    assert tok.vocab_size == 400
    assert tok.eos_id == 399
    assert tok.num_merges < 400 - 256 - 1
    assert tok.decode(tok.encode("aaaa")) == "aaaa"


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    text = "local model checkpoint tokenizer test " * 10
    tok = train_bpe(text, 300)
    path = tok.save(tmp_path / "nested" / "tok.json")
    assert path.is_file()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["format"] == TOKENIZER_FORMAT
    assert payload["vocab_size"] == 300
    loaded = BPETokenizer.load(path)
    assert loaded.merges == tok.merges
    assert loaded.eos_id == tok.eos_id
    assert loaded.encode(text) == tok.encode(text)
    assert loaded.decode(loaded.encode(text)) == text


def test_load_rejects_invalid_tokenizers(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        BPETokenizer.load(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        BPETokenizer.load(bad_json)

    wrong_format = tmp_path / "format.json"
    wrong_format.write_text(json.dumps({"format": "other"}), encoding="utf-8")
    with pytest.raises(ValueError, match="saleha-bpe-v1"):
        BPETokenizer.load(wrong_format)

    base = {"format": TOKENIZER_FORMAT, "vocab_size": 300, "eos_id": 299, "merges": []}

    cases = [
        ({**base, "vocab_size": 100}, "at least 256"),
        ({**base, "vocab_size": True}, "invalid vocab_size"),
        ({**base, "eos_id": None}, "eos_id"),
        ({**base, "eos_id": 298}, "eos_id"),
        ({**base, "merges": [[0]]}, "pair"),
        ({**base, "merges": [[0, 300]]}, "outside"),
        ({**base, "merges": [[0, 1]] * 44}, "at most"),
        ({**base, "merges": "nope"}, "merges"),
    ]
    for index, (payload, match) in enumerate(cases):
        path = tmp_path / f"case_{index}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(ValueError, match=match):
            BPETokenizer.load(path)


def test_decode_rejects_unknown_ids_and_skips_eos() -> None:
    tok = train_bpe("hello hello hello", 300)
    with pytest.raises(ValueError, match="unknown token id"):
        tok.decode([350])
    with pytest.raises(ValueError, match="unknown token id"):
        tok.decode([-1])
    assert tok.decode([]) == ""
    assert tok.encode("") == []
    assert tok.encode("", add_eos=True) == [tok.eos_id]
    assert tok.decode([tok.eos_id]) == ""


def test_invalid_vocab_and_merge_shapes() -> None:
    with pytest.raises(ValueError, match="at least 256"):
        train_bpe("abc", 255)
    with pytest.raises(ValueError, match="allows at most 0 merges"):
        BPETokenizer(256, merges=[[0, 1]])
    with pytest.raises(ValueError, match="allows at most 1 merges"):
        BPETokenizer(258, merges=[[0, 1], [1, 2]])
    with pytest.raises(ValueError, match="eos_id"):
        BPETokenizer(258, merges=[[0, 1]], eos_id=100)
    with pytest.raises(ValueError, match="eos_id"):
        BPETokenizer(256, eos_id=255)
    with pytest.raises(ValueError, match="pair"):
        BPETokenizer(258, merges=[[0]])
