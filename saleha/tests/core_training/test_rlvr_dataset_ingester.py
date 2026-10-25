"""
Tests for RLVRDatasetIngester.

Validates sandbox execution, reasoning/code extraction, ground-truth assertion parsing,
and verifiable ChatML export.
"""

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

from saleha.core.training.rlvr_dataset_ingester import (
    BilingualAnchorDatasetGenerator,
    RLVRDatasetIngester,
    RLVRIngestionResult,
    RLVRSample,
    compile_golden_ratio_dataset,
)



class TestRLVRDatasetIngester(unittest.TestCase):
    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.output_dir = Path(self._temp_dir.name)
        self.ingester = RLVRDatasetIngester(output_dir=str(self.output_dir))

    def tearDown(self) -> None:
        self._temp_dir.cleanup()

    def test_extract_code_and_reasoning(self) -> None:
        raw_text = (
            "<think>\nWe need to add two numbers a and b.\n</think>\n\n"
            "Here is the solution:\n"
            "```python\n"
            "def add(a: int, b: int) -> int:\n"
            "    return a + b\n"
            "```\n"
        )
        reasoning, code = self.ingester.extract_code_and_reasoning(raw_text)
        self.assertIn("We need to add two numbers", reasoning)
        self.assertEqual(code, "def add(a: int, b: int) -> int:\n    return a + b")

    def test_parse_ground_truth_formats(self) -> None:
        # List input
        list_gt = ["assert add(1, 2) == 3", "assert add(0, 0) == 0"]
        self.assertEqual(self.ingester.parse_ground_truth(list_gt), list_gt)

        # JSON-encoded string
        json_str_gt = '["assert add(2, 3) == 5"]'
        self.assertEqual(self.ingester.parse_ground_truth(json_str_gt), ["assert add(2, 3) == 5"])

        # Newline-separated string
        raw_str_gt = "assert 1 == 1\nassert 2 == 2\n"
        self.assertEqual(self.ingester.parse_ground_truth(raw_str_gt), ["assert 1 == 1", "assert 2 == 2"])

    def test_verify_sample_physical_sandbox(self) -> None:
        good_code = "def multiply(x, y):\n    return x * y"
        good_tests = ["assert multiply(3, 4) == 12", "assert multiply(0, 5) == 0"]
        passed, exec_ms, err = self.ingester.verify_sample(good_code, good_tests)
        self.assertTrue(passed)
        self.assertGreater(exec_ms, 0.0)
        self.assertEqual(err, "")

        bad_code = "def multiply(x, y):\n    return x + y"
        failed, _, err_msg = self.ingester.verify_sample(bad_code, good_tests)
        self.assertFalse(failed)
        self.assertTrue(len(err_msg) > 0)

    def test_sample_to_chatml(self) -> None:
        sample = RLVRSample(
            sample_id="test_001",
            prompt="Write a function square(n)",
            reasoning_trace="Squaring a number means n * n.",
            code_solution="def square(n):\n    return n * n",
            ground_truth_tests=["assert square(4) == 16"],
            difficulty=2,
            execution_time_ms=45.2,
            verified=True,
        )
        chatml = sample.to_chatml()
        self.assertIn("messages", chatml)
        self.assertEqual(len(chatml["messages"]), 3)
        self.assertEqual(chatml["messages"][1]["role"], "user")
        self.assertEqual(chatml["messages"][1]["content"], "Write a function square(n)")

        asst_msg = chatml["messages"][2]["content"]
        self.assertIn("<think>\nSquaring a number means n * n.\n</think>", asst_msg)
        self.assertIn("```python\ndef square(n):\n    return n * n\n```", asst_msg)
        self.assertEqual(chatml["metadata"]["id"], "test_001")
        self.assertTrue(chatml["metadata"]["verified"])

    def test_ingest_and_verify_with_mock_rows(self) -> None:
        mock_rows: List[Dict[str, Any]] = [
            {
                "id": "valid_prob_1",
                "messages": [
                    {"role": "user", "content": "Compute factorial"},
                    {
                        "role": "assistant",
                        "content": (
                            "<think>\nFactorial of n is n * (n-1)...\n</think>\n"
                            "```python\ndef fact(n):\n    return 1 if n <= 1 else n * fact(n-1)\n```"
                        ),
                    },
                ],
                "ground_truth": ["assert fact(3) == 6", "assert fact(0) == 1"],
                "difficulty": 1,
            },
            {
                "id": "failing_prob_2",
                "messages": [
                    {"role": "user", "content": "Return positive absolute value"},
                    {
                        "role": "assistant",
                        "content": (
                            "<think>\nReturn negative\n</think>\n"
                            "```python\ndef my_abs(n):\n    return -n\n```"
                        ),
                    },
                ],
                "ground_truth": ["assert my_abs(-5) == 5", "assert my_abs(5) == 5"],
                "difficulty": 1,
            },
        ]

        def mock_fetcher(offset: int, limit: int) -> List[Dict[str, Any]]:
            return mock_rows[offset : offset + limit]

        res = self.ingester.ingest_and_verify(
            limit=2,
            offset=0,
            output_filename="test_verified.jsonl",
            rows_provider=mock_fetcher,
        )

        self.assertEqual(res.total_fetched, 2)
        self.assertEqual(res.verified_passed, 1)
        self.assertEqual(res.rejected_test_failure, 1)

        # Check output file on disk
        target_file = Path(res.exported_path)
        self.assertTrue(target_file.exists())
        lines = target_file.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 1)

        saved_item = json.loads(lines[0])
        self.assertEqual(saved_item["metadata"]["id"], "valid_prob_1")
        self.assertTrue(saved_item["metadata"]["verified"])

    def test_bilingual_anchor_generator(self) -> None:
        anchors = BilingualAnchorDatasetGenerator.get_anchor_samples()
        self.assertGreater(len(anchors), 10)
        # Check first item schema
        first = anchors[0]
        self.assertIn("messages", first)
        self.assertEqual(len(first["messages"]), 3)
        self.assertEqual(first["messages"][0]["role"], "system")
        self.assertEqual(first["messages"][1]["role"], "user")
        self.assertEqual(first["messages"][2]["role"], "assistant")
        self.assertTrue(first["metadata"]["bilingual"])

        # Check that Hindi/Hinglish and English prompts are present
        user_prompts = [item["messages"][1]["content"].lower() for item in anchors]
        self.assertTrue(any("tum kaun ho" in p for p in user_prompts))
        self.assertTrue(any("reverse a linked list" in p for p in user_prompts))

        # Check that EVERY anchor sample contains <think> ... </think> reasoning tags
        for item in anchors:
            asst_content = item["messages"][2]["content"]
            self.assertIn("<think>", asst_content, f"Missing <think> in anchor: {item['messages'][1]['content']}")
            self.assertIn("</think>", asst_content, f"Missing </think> in anchor: {item['messages'][1]['content']}")


    def test_compile_golden_ratio_dataset(self) -> None:
        reasoning_file = self.output_dir / "mock_reasoning.jsonl"
        mock_samples = [
            {
                "messages": [
                    {"role": "system", "content": "System"},
                    {"role": "user", "content": f"Problem {i}"},
                    {"role": "assistant", "content": f"<think>Solve</think>\n```python\n# {i}\n```"},
                ],
                "metadata": {"id": f"reason_{i}", "verified": True},
            }
            for i in range(10)
        ]
        with open(reasoning_file, "w", encoding="utf-8") as f:
            for s in mock_samples:
                f.write(json.dumps(s) + "\n")

        out_golden = self.output_dir / "golden_dataset.jsonl"
        total_compiled = compile_golden_ratio_dataset(
            verified_reasoning_path=str(reasoning_file),
            output_path=str(out_golden),
            target_anchor_ratio=0.70,
            random_seed=42,
        )
        self.assertTrue(out_golden.exists())
        lines = out_golden.read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), total_compiled)
        # With 10 reasoning samples and 0.70 anchor ratio:
        # anchors = 10 * 0.70 / 0.30 = 23.33 -> 23 anchors
        # total >= 33
        self.assertGreaterEqual(total_compiled, 33)

        # Confirm both types exist in the output
        parsed = [json.loads(line) for line in lines]
        has_anchor = any(p.get("metadata", {}).get("type") == "conversational_anchor" for p in parsed)
        has_reasoning = any(p.get("metadata", {}).get("verified") is True for p in parsed)
        self.assertTrue(has_anchor)
        self.assertTrue(has_reasoning)

