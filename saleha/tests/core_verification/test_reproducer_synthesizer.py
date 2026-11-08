"""
Unit tests for Saleha Autonomous Reproducer Synthesizer.

Validates:
- Extracting python reproducer blocks
- Detecting vacuous reproducers that pass on unmodified code
- Validating failing pre-fix reproducers (exit code != 0)
- Post-fix verification asserting exit code 0
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from saleha.core.verification.reproducer_synthesizer import (
    ReproducerResult,
    ReproducerSynthesizer,
)


def test_reproducer_extraction_from_markdown() -> None:
    synth = ReproducerSynthesizer()
    md_text = (
        "Here is the reproducer:\n"
        "```python\n"
        "def test_it():\n"
        "    assert 1 == 1\n"
        "```\n"
    )
    extracted = synth.extract_reproducer_from_text(md_text)
    assert extracted == "def test_it():\n    assert 1 == 1"


def test_reproducer_rejection_of_vacuous_pass() -> None:
    # A script that already passes without reproducing any failure must be rejected
    synth = ReproducerSynthesizer()
    code = "print('all fine')\n"
    res: ReproducerResult = synth.evaluate_reproducer(code, goal="Fix bug")
    assert res.syntax_valid is True
    assert res.pre_fix_failed is False
    assert res.is_valid_reproducer is False
    assert "Vacuous reproducer" in res.summary


def test_reproducer_acceptance_of_genuine_failure() -> None:
    # A script that physically fails (AssertionError / non-zero exit) is a valid reproducer
    synth = ReproducerSynthesizer()
    code = "assert False, 'Deliberate defect reproduction'\n"
    res: ReproducerResult = synth.evaluate_reproducer(code, goal="Fix divide by zero")
    assert res.syntax_valid is True
    assert res.pre_fix_failed is True
    assert res.is_valid_reproducer is True
    assert res.pre_fix_exit_code != 0
    assert "Valid reproducer verified" in res.summary


def test_reproducer_post_fix_verification() -> None:
    synth = ReproducerSynthesizer()
    passing_code = "print('Fixed successfully')\n"
    passed, exit_code, err = synth.verify_post_fix(passing_code)
    assert passed is True
    assert exit_code == 0
    assert err == ""

    failing_code = "assert 1 == 2, 'Still broken'\n"
    passed_fail, exit_code_fail, err_fail = synth.verify_post_fix(failing_code)
    assert passed_fail is False
    assert exit_code_fail != 0
    assert "Still broken" in err_fail
