"""Unit tests for Verification-Driven Development (VDD) Orchestrator."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

import pytest

from saleha.core.harness.code_executor import CodeExecutor
from saleha.core.loop.vdd_orchestrator import VDDOrchestrator, VDDResult
from saleha.core.verification.blast_radius_guard import BlastRadiusGuard
from saleha.core.verification.reproducer_synthesizer import ReproducerSynthesizer


def test_locate_target_file(tmp_path: Path) -> None:
    target = tmp_path / "calculator.py"
    target.write_text("def add(a, b): return a + b\n", encoding="utf-8")

    orchestrator = VDDOrchestrator(root_dir=str(tmp_path))

    # Explicit file
    loc1 = orchestrator.locate_target_file("Fix addition", target_file="calculator.py")
    assert loc1 == "calculator.py"

    # Inferred from goal text
    loc2 = orchestrator.locate_target_file("Fix bug in calculator.py please")
    assert loc2 == "calculator.py"

    # Missing file
    loc3 = orchestrator.locate_target_file("Fix something in non_existent.py")
    assert loc3 is None


def test_vacuous_test_command_rejected(tmp_path: Path) -> None:
    target = tmp_path / "module_a.py"
    target.write_text("def ping(): return 'pong'\n", encoding="utf-8")

    orchestrator = VDDOrchestrator(root_dir=str(tmp_path))

    # A command that exits 0 immediately without fix
    res = orchestrator.run(
        goal="Fix module_a.py",
        target_file="module_a.py",
        test_command=["python", "-c", "import sys; sys.exit(0)"],
    )

    assert not res.success
    assert res.phase_reached == "RED"
    assert not res.red_verified
    assert "vacuous" in res.error.lower() or "vacuous" in res.summary.lower()


def test_vacuous_reproducer_rejected(tmp_path: Path) -> None:
    target = tmp_path / "module_b.py"
    target.write_text("def ping(): return 'pong'\n", encoding="utf-8")

    orchestrator = VDDOrchestrator(root_dir=str(tmp_path))

    # A script that already passes without changes
    vacuous_script = "assert 1 + 1 == 2\n"

    res = orchestrator.run(
        goal="Fix module_b.py",
        target_file="module_b.py",
        reproducer_code=vacuous_script,
    )

    assert not res.success
    assert res.phase_reached == "RED"
    assert not res.red_verified
    assert "reproducer" in res.summary.lower() or "vacuous" in res.summary.lower()


def test_full_vdd_lifecycle(tmp_path: Path) -> None:
    # 1. Target with defect
    target = tmp_path / "calc.py"
    target.write_text("def multiply(a, b):\n    return a + b\n", encoding="utf-8")

    # 2. Importer depending on multiply
    client = tmp_path / "client.py"
    client.write_text("from calc import multiply\ndef run():\n    return multiply(2, 3)\n", encoding="utf-8")

    events: List[Dict[str, Any]] = []

    def _event_cb(ev: Dict[str, Any]) -> None:
        events.append(ev)

    orchestrator = VDDOrchestrator(root_dir=str(tmp_path))

    # Reproducer asserting multiplication behavior (currently fails because 2 * 3 != 2 + 3)
    reproducer = (
        "import sys\n"
        "from calc import multiply\n"
        "assert multiply(2, 3) == 6, '2 * 3 must be 6'\n"
    )

    # In MCTS, provide a targeted candidate through search or synthetic mutation
    class MockMCTS:
        def search(self, **kwargs: Any) -> Any:
            class DummyResult:
                success = True
                verified_clean = True
                winner_code = "def multiply(a, b):\n    return a * b\n"
                best_code = "def multiply(a, b):\n    return a * b\n"
                passed_branches_count = 1
                total_branches_explored = 3
            return DummyResult()

    orchestrator.mcts = MockMCTS()  # type: ignore[assignment]

    res = orchestrator.run(
        goal="Fix multiplication in calc.py",
        target_file="calc.py",
        reproducer_code=reproducer,
        on_event=_event_cb,
    )

    assert res.success
    assert res.red_verified
    assert res.green_verified
    assert res.blast_radius_safe
    assert res.audit_hash != ""
    assert res.diff_result is not None
    assert "return a * b" in target.read_text(encoding="utf-8")
    assert any(ev.get("phase") == "COMPLETE" for ev in events)


def test_blast_radius_violation_reverts_patch(tmp_path: Path) -> None:
    # Target file
    target = tmp_path / "service.py"
    original_content = "def execute_task():\n    return 42\n\ndef helper_util():\n    return 'ok'\n"
    target.write_text(original_content, encoding="utf-8")

    # Downstream importer expecting helper_util
    consumer = tmp_path / "consumer.py"
    consumer.write_text("from service import helper_util\nval = helper_util()\n", encoding="utf-8")

    orchestrator = VDDOrchestrator(root_dir=str(tmp_path))

    reproducer = "from service import execute_task\nassert execute_task() == 100\n"

    # MCTS produces patch that fixes execute_task to 100, but omits helper_util (breaks consumer!)
    class BreakingMCTS:
        def search(self, **kwargs: Any) -> Any:
            class DummyResult:
                success = True
                verified_clean = True
                winner_code = "def execute_task():\n    return 100\n"
                best_code = "def execute_task():\n    return 100\n"
                passed_branches_count = 1
                total_branches_explored = 2
            return DummyResult()

    orchestrator.mcts = BreakingMCTS()  # type: ignore[assignment]

    res = orchestrator.run(
        goal="Update return value in service.py",
        target_file="service.py",
        reproducer_code=reproducer,
    )

    # Must fail in BLAST_RADIUS phase
    assert not res.success
    assert res.phase_reached == "BLAST_RADIUS"
    assert not res.blast_radius_safe

    # Target file MUST have been reverted to original content!
    assert target.read_text(encoding="utf-8") == original_content
