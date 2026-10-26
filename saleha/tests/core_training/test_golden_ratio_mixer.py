"""
Tests for GoldenRatioDatasetMixer, MinHash LSH deduplication, and BilingualHygieneAuditor.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from saleha.core.training.golden_ratio_mixer import (
    BilingualHygieneAuditor,
    CuratedSFTExample,
    GoldenRatioDatasetMixer,
    MinHashLSHDeduplicator,
)


class TestGoldenRatioMixer(unittest.TestCase):
    def test_hygiene_script_leak_detection(self) -> None:
        clean_text = "Bhai, yeh code merge sort implement karta hai."
        cjk_text = "Bhai, yeh code 排序算法 implement karta hai."
        cyrillic_text = "Bhai, yeh code сортировка implement karta hai."

        self.assertFalse(BilingualHygieneAuditor.has_script_leak(clean_text))
        self.assertTrue(BilingualHygieneAuditor.has_script_leak(cjk_text))
        self.assertTrue(BilingualHygieneAuditor.has_script_leak(cyrillic_text))

    def test_hygiene_ast_code_validation(self) -> None:
        valid_code_text = (
            "Here is the function:\n"
            "```python\n"
            "def solve_dag(adj):\n"
            "    visited = set()\n"
            "    return list(visited)\n"
            "```\n"
        )
        invalid_identifier_text = (
            "Yeh raha code:\n"
            "```python\n"
            "def हल_करो(adj):\n"
            "    return []\n"
            "```\n"
        )
        syntax_error_text = (
            "Code:\n"
            "```python\n"
            "def broken_func(:\n"
            "```\n"
        )

        self.assertTrue(BilingualHygieneAuditor.validate_code_blocks_ast(valid_code_text))
        self.assertFalse(BilingualHygieneAuditor.validate_code_blocks_ast(invalid_identifier_text))
        self.assertFalse(BilingualHygieneAuditor.validate_code_blocks_ast(syntax_error_text))

    def test_language_tag_detection(self) -> None:
        en_text = "Implement binary search on a sorted array of integers."
        hinglish_text = "Bhai, binary search implement karna hai sorted array ke liye."
        hindi_devanagari = "यह फ़ंक्शन एक सॉर्टेड ऐरे में बाइनरी सर्च निष्पादित करता है।"

        self.assertEqual(BilingualHygieneAuditor.detect_language_tag(en_text), "EN")
        self.assertEqual(BilingualHygieneAuditor.detect_language_tag(hinglish_text), "HINGLISH")
        self.assertEqual(BilingualHygieneAuditor.detect_language_tag(hindi_devanagari), "HI_DEVANAGARI")

    def test_minhash_lsh_deduplication(self) -> None:
        dedup = MinHashLSHDeduplicator()

        doc1 = "def calculate_factorial(n):\n    if n <= 1:\n        return 1\n    return n * calculate_factorial(n - 1)"
        doc1_near_clone = "def calculate_factorial(n):\n    # factorial calculation\n    if n <= 1:\n        return 1\n    return n * calculate_factorial(n - 1)"
        doc2_distinct = "def binary_search(arr, target):\n    low, high = 0, len(arr) - 1\n    return -1"

        # First insert
        self.assertFalse(dedup.is_duplicate_or_insert("doc1", doc1))
        # Near clone should be detected as duplicate
        self.assertTrue(dedup.is_duplicate_or_insert("doc1_clone", doc1_near_clone, threshold=0.75))
        # Distinct code should not be duplicate
        self.assertFalse(dedup.is_duplicate_or_insert("doc2", doc2_distinct))

    def test_golden_ratio_curate_and_mix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            out_file = Path(tmp_dir) / "golden_mixed.jsonl"
            mixer = GoldenRatioDatasetMixer(total_target_samples=10)

            reasoning_pool = [
                CuratedSFTExample(
                    sample_id=f"r_{i}",
                    pool_type="REASONING_30",
                    lang_tag="EN",
                    domain="algorithms",
                    messages=[
                        {"role": "user", "content": f"Task {i}"},
                        {"role": "assistant", "content": f"<think>\nDeep step {i}\n</think>\n```python\ndef f{i}(): pass\n```"},
                    ],
                    token_estimate=120,
                    quality_score=0.9,
                )
                for i in range(5)
            ]

            bilingual_pool = [
                CuratedSFTExample(
                    sample_id=f"b_{i}",
                    pool_type="BILINGUAL_SFT_70",
                    lang_tag="HINGLISH",
                    domain="general",
                    messages=[
                        {"role": "user", "content": f"Bhai {i} kaise karein?"},
                        {"role": "assistant", "content": f"Yeh raha solution {i} bhai."},
                    ],
                    token_estimate=50,
                    quality_score=0.8,
                )
                for i in range(10)
            ]

            stats = mixer.curate_and_mix(reasoning_pool, bilingual_pool, str(out_file))

            self.assertTrue(out_file.exists())
            self.assertGreater(stats["total_exported"], 0)
            self.assertGreater(stats["reasoning_cot_count"], 0)

            # Check JSONL valid lines
            lines = [json.loads(line) for line in out_file.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(lines), stats["total_exported"])


if __name__ == "__main__":
    unittest.main()
