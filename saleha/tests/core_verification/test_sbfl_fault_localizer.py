"""Unit tests for Spectrum-Based & Reasoning-Guided Fault Localization Engine."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from saleha.core.verification.sbfl_fault_localizer import (
    SBFLFaultLocalizer,
    SuspiciousStatement,
)


@pytest.fixture
def sample_code_workspace():
    """Create a temporary workspace with sample code containing a known bug."""
    with tempfile.TemporaryDirectory() as tmpdir:
        base_path = Path(tmpdir)
        math_ops = base_path / "math_ops.py"
        math_ops.write_text(
            "def divide(a, b):\n"
            "    if b == 0:\n"
            "        raise ValueError('Cannot divide by zero')\n"
            "    return a / b\n"
            "\n"
            "def calculate_average(nums):\n"
            "    total = sum(nums)\n"
            "    length = len(nums)\n"
            "    # Bug line below: dividing by length - 1 causing division by zero when len == 1\n"
            "    return divide(total, length - 1)\n",
            encoding="utf-8",
        )
        yield base_path


def test_sbfl_empty_localizer_returns_no_candidates(sample_code_workspace: Path):
    localizer = SBFLFaultLocalizer(workspace_root=sample_code_workspace)
    assert localizer.localize_faults() == []


def test_sbfl_ochiai_and_spectrum_ranking(sample_code_workspace: Path):
    localizer = SBFLFaultLocalizer(workspace_root=sample_code_workspace)

    # Test 1 (Passing): calculate_average([10, 20]) -> executes lines 6, 7, 8, 10, 1, 2, 4
    localizer.record_test_run(
        test_id="test_two_elements",
        passed=True,
        executed_lines={"math_ops.py": {1, 2, 4, 6, 7, 8, 10}},
    )

    # Test 2 (Failing): calculate_average([5]) -> executes lines 6, 7, 8, 10, 1, 2, 3 (raises ValueError)
    localizer.record_test_run(
        test_id="test_one_element_fail",
        passed=False,
        executed_lines={"math_ops.py": {1, 2, 3, 6, 7, 8, 10}},
    )

    ranked = localizer.localize_faults(top_k=5)
    assert len(ranked) > 0

    # Line 3 (the raise statement) was executed ONLY by the failing test (ef=1, ep=0)
    # Line 4 (the normal return) was executed ONLY by the passing test (ef=0, ep=1)
    # Line 3 should have Ochiai = 1.0 (ef / sqrt((1+0) * (1+0)) = 1.0)
    line_3_candidates = [s for s in ranked if s.line_number == 3]
    assert len(line_3_candidates) == 1
    assert line_3_candidates[0].ochiai_score == 1.0
    assert line_3_candidates[0].ast_node_type == "Raise"

    # Line 4 should NOT be in the suspicious list because ef=0
    assert not any(s.line_number == 4 for s in ranked)


def test_sbfl_traceback_ingestion(sample_code_workspace: Path):
    localizer = SBFLFaultLocalizer(workspace_root=sample_code_workspace)

    mock_traceback = (
        'Traceback (most recent call last):\n'
        f'  File "{sample_code_workspace / "math_ops.py"}", line 10, in calculate_average\n'
        '    return divide(total, length - 1)\n'
        f'  File "{sample_code_workspace / "math_ops.py"}", line 3, in divide\n'
        '    raise ValueError("Cannot divide by zero")\n'
        'ValueError: Cannot divide by zero\n'
    )

    # Ingest traceback with baseline passing coverage
    localizer.ingest_traceback(
        traceback_str=mock_traceback,
        passing_coverage={"math_ops.py": {1, 2, 4, 6, 7, 8}},
        test_id="test_zero_div_crash",
    )

    ranked = localizer.localize_faults(top_k=3)
    assert len(ranked) >= 2

    # Both lines 3 and 10 from the traceback must be identified
    suspicious_lines = {s.line_number for s in ranked}
    assert 3 in suspicious_lines
    assert 10 in suspicious_lines

    # Prompt context must be compact and inform the agent
    prompt_context = localizer.format_prompt_context(top_k=2)
    assert "math_ops.py:3" in prompt_context
    assert "math_ops.py:10" in prompt_context
    assert "Spectrum-Based Fault Localization" in prompt_context
