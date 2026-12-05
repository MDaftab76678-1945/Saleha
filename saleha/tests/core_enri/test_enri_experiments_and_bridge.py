"""Tests for ENRI substrate bridge (HDC, Sheaf, Causal) and E1-E10 experiments."""

from __future__ import annotations

from pathlib import Path

from saleha.core.enri import (
    ENRISubstrateBridge,
    ErrorClass,
    run_all_experiments,
)


def test_substrate_bridge_causal_hdc_and_sheaf(tmp_path: Path) -> None:
    hdc_file = tmp_path / "hdc_test.json"
    bridge = ENRISubstrateBridge(hdc_path=hdc_file)

    # First event stores a pattern in isolated HDC store and adds a topology edge.
    rep1 = bridge.process_diagnostic_event(
        subject="planner",
        action="failure_observed",
        obj="executor",
        context={
            "relation": "dispatches",
            "weight": 0.9,
            "predicted": "ok",
            "observed": "fail",
            "boolean_expr": "retries < max_retries",
            "failing_state": {"retries": 5, "max_retries": 3},
            "custom_lattices": {"max_retries": [6], "retries": [5]},
            "bug_signature": "timeout retries exceeded max_retries",
            "fix_pattern": "increase max_retries or backoff",
        },
        node_beliefs={"planner": [1.0, 0.0], "executor": [0.0, 1.0]},
    )

    assert rep1.step.error_class == ErrorClass.CAUSAL_ERROR
    assert rep1.causal_diagnosis is not None
    assert rep1.causal_diagnosis.is_causally_proven is True
    assert rep1.sheaf_dirichlet_energy > 0.0
    assert len(rep1.sheaf_obstructions) == 1

    # Second event with same bug signature recalls from HDC memory.
    rep2 = bridge.process_diagnostic_event(
        subject="planner",
        action="failure_observed",
        obj="executor",
        context={
            "relation": "dispatches",
            "weight": 0.9,
            "bug_signature": "timeout retries exceeded max_retries",
        },
        node_beliefs={"planner": [1.0, 0.0], "executor": [1.0, 0.0]},
    )
    assert rep2.hdc_recall is not None
    assert rep2.hdc_recall["fix_pattern"] == "increase max_retries or backoff"
    assert rep2.sheaf_dirichlet_energy == 0.0
    assert rep2.sheaf_obstructions == ()


def test_falsifiable_experiments_all_measured() -> None:
    results = run_all_experiments()
    ids = {r.experiment_id for r in results}
    assert ids == {
        "E1", "E2", "E3", "E4", "E5", "E6/E7",
        "E8", "E9", "E10", "E11", "E12", "E13", "E14",
    }
    for res in results:
        assert res.enri_outperforms is True, f"{res.experiment_id} failed to outperform: {res}"


def test_model_family_hdc_isolation_and_lazy_imports() -> None:
    import subprocess
    import sys

    from saleha.core.enri import ENRISubstrateBridge, isolated_hdc_path

    p1 = isolated_hdc_path("qwen2.5-coder:3b")
    p2 = isolated_hdc_path("qwen3.5:4b")
    assert p1 != p2
    assert "qwen2.5-coder_3b" in p1.name
    assert ENRISubstrateBridge(model_family="qwen2.5-coder:3b").hdc.storage_path == p1

    # Verify PEP 562 lazy import: importing saleha.core.enri does not eagerly import experiments
    code = (
        "import sys, saleha.core.enri; "
        "assert 'saleha.core.enri.experiments' not in sys.modules; "
        "from saleha.core.enri import ENRISimulator; "
        "assert 'saleha.core.enri.enri_simulator' in sys.modules"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
