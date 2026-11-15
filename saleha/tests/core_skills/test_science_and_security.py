"""Tests for saleha.core.skills.domains.science_and_security."""
from __future__ import annotations

import unittest

from saleha.core.skills.domains.science_and_security import (
    entropy_of,
    gc_content,
    gc_enrichment_window,
    reverse_complement,
    secret_scanner,
    translate_sequence,
)


class ScienceAndSecurityTests(unittest.TestCase):
    def test_gc_content_standard(self) -> None:
        res = gc_content({"sequence": "ATGC"})
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["length"], 4)
        self.assertEqual(res["gc_percent"], 50.0)
        self.assertEqual(res["gc_count"], 2)

    def test_gc_content_ambiguous(self) -> None:
        res = gc_content({"sequence": "ATN"})
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["ambiguous_bases"], 1)
        self.assertEqual(res["gc_fraction"], 0.0)

    def test_translate_sequence(self) -> None:
        # ATG -> M (Methionine), TTT -> F (Phenylalanine)
        res = translate_sequence({"sequence": "ATGTTT"})
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["protein"], "MF")

    def test_reverse_complement(self) -> None:
        res = reverse_complement({"sequence": "ATGC"})
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["reverse_complement"], "GCAT")

    def test_gc_enrichment_window(self) -> None:
        res = gc_enrichment_window({"sequence": "ATGCGCGCATATGCGCGCAT", "window": 10})
        self.assertEqual(res["status"], "ok")
        self.assertIn("windows", res)
        self.assertGreater(len(res["windows"]), 0)

    def test_secret_scanner_aws_key(self) -> None:
        text = "export AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"
        res = secret_scanner({"text": text})
        self.assertEqual(res["status"], "ok")
        self.assertGreaterEqual(res["total_matches"], 1)
        kinds = [m["kind"] for m in res["findings"]]
        self.assertIn("aws_access_key_id", kinds)

    def test_entropy_of(self) -> None:
        entropy_low = entropy_of("AAAAAAAAAA")
        self.assertEqual(entropy_low, 0.0)
        entropy_high = entropy_of("a1B2c3D4e5F6g7H8")
        self.assertGreater(entropy_high, 3.5)


if __name__ == "__main__":
    unittest.main()
