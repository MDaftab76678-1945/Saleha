"""
Tests for Saleha Core: Observation Folding & Smart Truncation Middleware.
"""

from __future__ import annotations

import os
import tempfile
import unittest

from saleha.core.loop.observation_folding import ObservationFolder, CulpritFrame, FoldedObservation


class TestObservationFolding(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = ObservationFolder(root_dir=self.tmp.name, max_chars=1200, save_to_disk=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_short_output_passes_through_unfolded(self) -> None:
        short_text = "PASSED (exit 0) -- 5 tests passed in 0.12s"
        obs = self.folder.fold(short_text, tool_name="run_tests", exit_code=0)

        self.assertFalse(obs.is_folded)
        self.assertEqual(obs.text, short_text)
        self.assertEqual(obs.raw_chars, len(short_text))
        self.assertEqual(obs.tokens_saved, 0)
        self.assertEqual(obs.exit_code, 0)

    def test_pytest_culprit_is_never_lost_in_large_logs(self) -> None:
        # Simulate a real pytest run with 1500 lines of dots and a failure at the end
        dots = "\n".join("." * 80 for _ in range(50))  # 4000+ chars of passing dots
        failure = """
=================================== FAILURES ===================================
_________________________ test_calculate_interest_rate _________________________

    def test_calculate_interest_rate():
>       assert calculate_interest(100, 0.05) == 5.5
E       AssertionError: assert 5.0 == 5.5

src/finance/calculator.py:42: AssertionError
=========================== short test summary info ===========================
FAILED src/finance/calculator.py::test_calculate_interest_rate
========================= 1 failed, 400 passed in 2.3s =========================
"""
        raw_output = dots + "\n" + failure
        self.assertGreater(len(raw_output), 4000)

        obs = self.folder.fold(raw_output, tool_name="run_tests", exit_code=1)

        self.assertTrue(obs.is_folded)
        self.assertLessEqual(obs.folded_chars, 1600)  # Budget bounded
        self.assertGreater(obs.tokens_saved, 500)

        # The core failure signals MUST be present
        self.assertIn("AssertionError", obs.text)
        self.assertIn("src/finance/calculator.py", obs.text)
        self.assertIn("42", obs.text)
        self.assertIn("ISOLATED CULPRITS", obs.text)
        self.assertIn("calculator.py:42", obs.text)

        # Culprits list must have extracted the culprit
        self.assertEqual(len(obs.culprits), 1)
        culprit = obs.culprits[0]
        self.assertIn("calculator.py", culprit.file_path or "")
        self.assertEqual(culprit.line_number, 42)
        self.assertEqual(culprit.error_type, "AssertionError")

    def test_deep_python_traceback_is_folded_preserving_root_exception(self) -> None:
        # Simulate 40 recursive frames
        frames = []
        for i in range(40):
            frames.append(f'  File "src/pipeline/engine.py", line {i * 10}, in step_{i}\n    step_{i+1}()')
        tb = (
            "Traceback (most recent call last):\n"
            + "\n".join(frames)
            + '\n  File "src/pipeline/math.py", line 99, in divide\n    return 1 / 0\nZeroDivisionError: division by zero'
        )

        obs = self.folder.fold(tb, tool_name="run_code", exit_code=1)

        self.assertTrue(obs.is_folded)
        self.assertIn("ZeroDivisionError: division by zero", obs.text)
        self.assertIn("math.py", obs.text)
        self.assertIn("intermediate stack frames folded", obs.text)

        # Culprit extracted
        self.assertTrue(any(c.error_type == "ZeroDivisionError" for c in obs.culprits))

    def test_full_log_is_saved_to_disk_audit_trail(self) -> None:
        large_spam = "LOG LINE ENTRY DATA " * 300
        obs = self.folder.fold(large_spam, tool_name="bash", exit_code=0)

        self.assertTrue(obs.is_folded)
        self.assertIsNotNone(obs.saved_log_path)
        self.assertTrue(os.path.isfile(obs.saved_log_path))

        with open(obs.saved_log_path, "r", encoding="utf-8") as fh:
            content = fh.read()
        self.assertEqual(content, large_spam.strip())

    def test_fold_test_output_formats_clean_header_and_verdict(self) -> None:
        raw_output = "test session starts\n" + ("." * 2000) + "\n1 passed in 0.05s"
        argv = ["pytest", "tests/unit"]
        obs = self.folder.fold_test_output(raw_output, argv=argv, exit_code=0, why="pytest discovered")

        self.assertTrue(obs.is_folded)
        self.assertTrue(obs.text.startswith("PASSED (exit 0) -- ran `pytest tests/unit` [pytest discovered]"))
        self.assertIn("folded", obs.text)


if __name__ == "__main__":
    unittest.main()
