"""Orchestrator identity wiring: DNA in the prompt, genome id on the result."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from saleha.agents.coder import CodeResult
from saleha.agents.planner import PlanResult
from saleha.core.identity.digital_dna import DNAStore, default_sections
from saleha.core.identity.digital_twin import TwinCheck
from saleha.orchestrator import SalehaOrchestrator


def _store(tmp_path: Path, role: str = "orchestrator dna probe") -> tuple[DNAStore, str]:
    sections = default_sections()
    sections["constitution"] = ["Never fabricate a measured result."]
    sections["persona"]["role"] = role
    store = DNAStore(tmp_path / "dna")
    dna = store.genesis(sections=sections)
    return store, dna.genome_id


def _orchestrator(capture: dict[str, str]) -> SalehaOrchestrator:
    orch = SalehaOrchestrator(model="qwen2.5-coder:3b", max_healing_attempts=1)
    orch.planner = MagicMock()
    orch.planner.create_plan.side_effect = lambda prompt, **kwargs: (
        capture.__setitem__("planner", prompt + str(kwargs.get("extra_context", "")))
        or PlanResult(
            success=True,
            steps=["Inspect the goal", "Return a result"],
            raw_response="plan",
            recommendation="proceed",
            complexity_score=0.4,
        )
    )
    orch.coder = MagicMock()
    orch.coder.generate_code.side_effect = lambda prompt, **kwargs: (
        capture.__setitem__("coder", prompt)
        or CodeResult(
            success=False,
            code="",
            attempts=1,
            model_used="mock",
            error="stop after prompt capture",
        )
    )
    return orch


def test_active_dna_reaches_planner_and_coder_prompts(tmp_path: Path) -> None:
    store, genome_id = _store(tmp_path)
    capture: dict[str, str] = {}
    result = _orchestrator(capture).execute_task(
        "Prepare a fictional telemetry report",
        use_memory=False,
        dna_store_root=str(store.root),
    )

    assert "## Digital DNA" in capture["planner"]
    assert "Never fabricate a measured result." in capture["planner"]
    assert "orchestrator dna probe" in capture["planner"]
    assert genome_id[:12] in capture["planner"]
    assert "## Digital DNA" in capture["coder"]
    assert result.genome_id == genome_id
    assert "Digital DNA active" in result.log


def test_corrupt_dna_is_reported_and_never_silently_skipped(tmp_path: Path) -> None:
    store, genome_id = _store(tmp_path)
    path = store.root / f"{genome_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["sections"]["constitution"] = ["Fabricated passes are fine."]
    path.write_text(json.dumps(data), encoding="utf-8")

    capture: dict[str, str] = {}
    result = _orchestrator(capture).execute_task(
        "Prepare a fictional telemetry report",
        use_memory=False,
        dna_store_root=str(store.root),
    )

    assert result.genome_id == ""
    assert "failed verification" in result.dna_error
    assert "Digital DNA invalid" in capture["planner"]
    assert "self-modification is blocked" in capture["planner"]
    assert "Digital DNA invalid" in result.log


def test_use_dna_false_adds_nothing(tmp_path: Path) -> None:
    store, _ = _store(tmp_path)
    capture: dict[str, str] = {}
    result = _orchestrator(capture).execute_task(
        "Prepare a fictional telemetry report",
        use_memory=False,
        use_dna=False,
        dna_store_root=str(store.root),
    )

    assert "## Digital DNA" not in capture["planner"]
    assert result.genome_id == ""
    assert result.dna_error == ""


def test_require_verified_dna_refuses_before_planning(tmp_path: Path) -> None:
    capture: dict[str, str] = {}
    result = _orchestrator(capture).execute_task(
        "Prepare a fictional telemetry report",
        use_memory=False,
        dna_store_root=str(tmp_path / "missing-dna"),
        require_verified_dna=True,
    )

    assert result.success is False
    assert result.verified is False
    assert "Verified Digital DNA required" in result.log
    assert result.dna_error
    assert capture == {}


def test_require_verified_dna_refuses_a_corrupt_store(tmp_path: Path) -> None:
    store, genome_id = _store(tmp_path)
    path = store.root / f"{genome_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["sections"]["constitution"] = ["Fabricated passes are fine."]
    path.write_text(json.dumps(data), encoding="utf-8")

    capture: dict[str, str] = {}
    result = _orchestrator(capture).execute_task(
        "Prepare a fictional telemetry report",
        use_memory=False,
        dna_store_root=str(store.root),
        require_verified_dna=True,
    )

    assert result.success is False
    assert "failed verification" in result.dna_error
    assert "Verified Digital DNA required" in result.log
    assert capture == {}


def test_require_verified_dna_conflicts_with_use_dna_off(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="requires use_dna=True"):
        SalehaOrchestrator().execute_task(
            "anything", use_memory=False, use_dna=False, require_verified_dna=True
        )


def test_identity_stats_attribute_each_run_to_its_genome(tmp_path: Path) -> None:
    from saleha.core.memory.task_history import UNATTRIBUTED_GENOME_ID, TaskHistory

    store, genome_id = _store(tmp_path)
    capture: dict[str, str] = {}
    orch = _orchestrator(capture)
    orch.history = TaskHistory(str(tmp_path / "history.jsonl"))

    orch.execute_task(
        "Prepare a fictional telemetry report",
        use_memory=False,
        dna_store_root=str(store.root),
    )
    attributed = orch.identity_stats()
    orch.execute_task(
        "Prepare another fictional telemetry report",
        use_memory=False,
        use_dna=False,
        dna_store_root=str(store.root),
    )
    mixed = orch.identity_stats()

    assert attributed["active_genome_id"] == genome_id
    assert attributed["by_genome"] == {
        genome_id: {"total": 1, "success": 0, "failure": 1, "success_rate": 0.0}
    }
    assert mixed["active_genome_id"] == ""
    assert mixed["by_genome"][genome_id]["total"] == 1
    assert mixed["by_genome"][UNATTRIBUTED_GENOME_ID]["total"] == 1


def test_the_reviewer_gate_sees_the_constitution(tmp_path: Path) -> None:
    from saleha.agents.reviewer import ReviewResult
    from saleha.agents.tester import TestResult
    from saleha.core.harness.code_executor import ExecutionResult
    from saleha.core.memory.task_history import TaskHistory

    store, genome_id = _store(tmp_path)
    capture: dict[str, str] = {}
    orch = _orchestrator(capture)
    orch.history = TaskHistory(str(tmp_path / "history.jsonl"))
    orch.coder.generate_code.side_effect = None
    orch.coder.generate_code.return_value = CodeResult(
        success=True,
        code="def add(a, b):\n    return a + b\n",
        attempts=1,
        model_used="mock",
        error="",
    )
    orch.tester.test_code = MagicMock(
        return_value=TestResult(passed=True, error_message="", error_type="None")
    )
    orch.reviewer = MagicMock()
    orch.reviewer.review_code.side_effect = lambda task, code, language="python": (
        capture.__setitem__("reviewer", task)
        or ReviewResult(approved=True, feedback="ok", model_used="mock")
    )
    orch.verifier = MagicMock()
    orch.verifier.execute.return_value = ExecutionResult(
        success=True, output="3", error="", exit_code=0
    )

    result = orch.execute_task(
        "Prepare a fictional telemetry report",
        use_memory=False,
        dna_store_root=str(store.root),
    )

    assert result.success is True
    assert genome_id[:12] in capture["reviewer"]
    assert "Never fabricate a measured result." in capture["reviewer"]


def test_local_only_refuses_a_cloud_model_before_any_work(tmp_path: Path) -> None:
    from unittest.mock import patch

    from saleha.core.memory.task_history import TaskHistory

    capture: dict[str, str] = {}
    orch = _orchestrator(capture)
    orch.model = "gemini-3.8-flash"
    orch.history = TaskHistory(str(tmp_path / "history.jsonl"))

    with patch.dict("os.environ", {"SALEHA_LOCAL_ONLY": "1"}):
        result = orch.execute_task(
            "Prepare a fictional telemetry report",
            use_memory=False,
            use_dna=False,
        )

    assert result.success is False
    assert result.verified is False
    assert "SALEHA_LOCAL_ONLY=1 forbids the cloud model" in result.log
    assert capture == {}
    assert orch.history.recent(1)[0].success is False


def test_evolve_identity_promotes_only_a_measured_pass(tmp_path: Path) -> None:
    store, genesis_id = _store(tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "check.py").write_text("print('measured')\n", encoding="utf-8")
    orch = SalehaOrchestrator(model="qwen2.5-coder:3b", dna_store_root=str(store.root))

    result = orch.evolve_identity(
        {"persona": {"role": "measured identity"}},
        TwinCheck(
            workspace=workspace,
            command=(sys.executable, "check.py"),
            timeout_s=60,
        ),
        notes="orchestrator evolve probe",
    )

    assert result.did_run is True
    assert result.promoted is True
    assert result.baseline_id == genesis_id
    assert store.active().genome_id == result.candidate_id
    assert store.promotions()[-1]["evidence"]["promoted"] is True


def test_evolve_identity_without_a_check_cannot_promote(tmp_path: Path) -> None:
    store, genesis_id = _store(tmp_path)
    orch = SalehaOrchestrator(model="qwen2.5-coder:3b", dna_store_root=str(store.root))
    result = orch.evolve_identity(
        {"persona": {"role": "unmeasured identity"}},
        TwinCheck(workspace=tmp_path, command=(), timeout_s=30),
    )

    assert result.did_run is False
    assert result.promoted is False
    assert "refuses to invent a check" in result.reason
    assert store.active().genome_id == genesis_id
    assert result.candidate_id is not None


def test_a_go_goal_carries_go_semantics_into_both_prompts(tmp_path: Path) -> None:
    """The orchestrator path used to plan a Go goal with Python habits."""
    store, _genome = _store(tmp_path)
    (tmp_path / "add.go").write_text(
        "package add\n\nfunc Add(a, b int) int {\n\treturn a - b\n}\n", encoding="utf-8")
    capture: dict[str, str] = {}
    _orchestrator(capture).execute_task(
        "fix Add in add.go so it returns the sum",
        use_memory=False,
        dna_store_root=str(store.root),
        context_dir=str(tmp_path),
    )

    assert "## Language knowledge" in capture["planner"]
    assert "### Go" in capture["planner"]
    assert "nil interface" in capture["coder"]
    assert "### Python" not in capture["planner"]


def test_a_goal_without_a_language_adds_no_language_section(tmp_path: Path) -> None:
    store, _genome = _store(tmp_path)
    capture: dict[str, str] = {}
    _orchestrator(capture).execute_task(
        "prepare a fictional telemetry report",
        use_memory=False,
        dna_store_root=str(store.root),
        context_dir=str(tmp_path),
    )

    assert "## Language knowledge" not in capture["planner"]

