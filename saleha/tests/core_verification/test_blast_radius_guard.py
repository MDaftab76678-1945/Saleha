"""
Unit tests for Saleha Cross-File Blast-Radius & Invariant Safety Guard.

Validates:
- Resolving upstream importing dependants via AST fallback
- Clean blast-radius assessment when all interfaces hold
- Detecting broken downstream dependants when symbols are removed
- Severity rating calculation (NONE vs CRITICAL)
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from saleha.core.verification.blast_radius_guard import (
    BlastRadiusGuard,
    BlastRadiusReport,
)


def test_blast_radius_zero_dependants(tmp_path: Path) -> None:
    orphan_file = tmp_path / "orphan.py"
    orphan_file.write_text("def lone_fn(): return 42\n", encoding="utf-8")

    guard = BlastRadiusGuard(root_dir=str(tmp_path))
    report: BlastRadiusReport = guard.verify_blast_radius("orphan.py")
    assert report.safe is True
    assert report.total_dependants == 0
    assert report.severity == "NONE"


def test_blast_radius_clean_dependants(tmp_path: Path) -> None:
    # Setup: module_a exports compute(), and module_b imports compute()
    mod_a = tmp_path / "mod_a.py"
    mod_a.write_text("def compute(x): return x * 2\n", encoding="utf-8")

    mod_b = tmp_path / "mod_b.py"
    mod_b.write_text("from mod_a import compute\nres = compute(10)\n", encoding="utf-8")

    guard = BlastRadiusGuard(root_dir=str(tmp_path))
    importers = guard.find_importers("mod_a.py")
    assert "mod_b.py" in importers

    report = guard.verify_blast_radius("mod_a.py", original_symbols={"compute"})
    assert report.safe is True
    assert report.total_dependants == 1
    assert report.broken_dependants_count == 0


def test_blast_radius_detects_removed_symbol(tmp_path: Path) -> None:
    # Setup: mod_a originally had 'compute' and 'old_helper', but patch deleted 'old_helper'
    mod_a = tmp_path / "mod_a.py"
    mod_a.write_text("def compute(x): return x * 2\n", encoding="utf-8")

    mod_b = tmp_path / "mod_b.py"
    mod_b.write_text("from mod_a import old_helper\nres = old_helper(10)\n", encoding="utf-8")

    guard = BlastRadiusGuard(root_dir=str(tmp_path))
    # Original symbols had old_helper
    original_symbols = {"compute", "old_helper"}

    report = guard.verify_blast_radius("mod_a.py", original_symbols=original_symbols)
    assert report.safe is False
    assert report.broken_dependants_count == 1
    assert report.severity in ("HIGH", "CRITICAL")
    assert any("old_helper" in err for _, err in report.broken_importers)

