"""Unit tests for Cross-File Dynamic Program Slicing Engine (RepoReason Slicer)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from saleha.core.cognitive.repo_dynamic_slicer import RepoDynamicSlicer, RepoSliceResult


class TestRepoDynamicSlicer(unittest.TestCase):
    def test_cross_file_slicing_resolves_imports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)

            # Create helper module with multiple functions
            helper_file = root / "helpers.py"
            helper_file.write_text("""
def unused_helper_one():
    return "ignore me"

def compute_tax(amount: float) -> float:
    \"\"\"Calculates sales tax.\"\"\"
    return amount * 0.08

def unused_helper_two():
    return "ignore me too"
""", encoding="utf-8")

            # Create entry module that imports compute_tax
            service_file = root / "service.py"
            service_file.write_text("""
from helpers import compute_tax

def unused_service_fn():
    pass

def process_checkout(total: float) -> float:
    tax = compute_tax(total)
    return total + tax
""", encoding="utf-8")

            slicer = RepoDynamicSlicer(root_dir=root)
            res: RepoSliceResult = slicer.slice_repository(
                entry_file="service.py",
                target_symbol_or_line="process_checkout",
            )

            # Assertions
            self.assertEqual(res.dfi_width, 2)  # service.py + helpers.py
            self.assertIn("service.py", res.files_spanned)
            self.assertIn("helpers.py", res.files_spanned)

            # Unified slice must contain the imported definition and the target function
            self.assertIn("def compute_tax(amount: float) -> float:", res.unified_sliced_code)
            self.assertIn("def process_checkout(total: float) -> float:", res.unified_sliced_code)

            # Unified slice MUST NOT contain the unused helper functions (resolving Aggregation Deficit)
            self.assertNotIn("unused_helper_one", res.unified_sliced_code)
            self.assertNotIn("unused_helper_two", res.unified_sliced_code)
            self.assertNotIn("unused_service_fn", res.unified_sliced_code)

            self.assertGreater(res.compression_ratio, 0.0)
            self.assertGreater(res.tokens_estimated, 0)

    def test_slice_repository_missing_file_raises_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            slicer = RepoDynamicSlicer(root_dir=Path(tmp_dir))
            with self.assertRaises(FileNotFoundError):
                slicer.slice_repository("nonexistent.py")
