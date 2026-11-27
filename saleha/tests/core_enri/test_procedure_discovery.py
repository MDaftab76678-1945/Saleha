"""Tests for ENRI DynamicStateField, Zero-LLM Procedure Discovery, and Experiment E12."""

from __future__ import annotations

import json

from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.enri.experiments import run_all_experiments, run_e12_beyond_llm_procedure_discovery
from saleha.core.enri.procedure_discovery import (
    DynamicStateField,
    ProcedureTask,
    ZeroLLMProcedureSynthesizer,
    compare_evolution_models,
)


def test_dynamic_state_field_coupling_and_decay() -> None:
    field = DynamicStateField(decay_rate=0.2)
    r1 = field.observe(
        "sensor_temp", activation=0.8, memory={"temp": 75}, confidence=0.9, timestamp=1.0
    )
    r2 = field.observe("cpu_freq", activation=0.2, confidence=0.6, timestamp=1.0)
    assert r1.activation == 0.8
    assert r2.activation == 0.2

    field.couple("sensor_temp", "cpu_freq", weight=0.9, timestamp=2.0)
    snap = field.snapshot()
    assert snap["cpu_freq"]["activation"] > 0.2
    assert snap["cpu_freq"]["confidence"] > 0.6
    assert "cpu_freq" in snap["sensor_temp"]["relations"]


def test_zero_llm_model_c_beats_static_a_and_blocks_overfit_b() -> None:
    # Held-out anti-overfit check: a train-only constant passes train=[1, 2] -> [2, 2]
    # only if train==2? Here heldout has different target, proving Model C rejects overfit!
    overfit_task = ProcedureTask(
        task_id="overfit_trap",
        description="Passes train only via x+1, fails heldout",
        train_cases=((1, 2), (2, 3)),
        heldout_cases=((5, 999),),
    )
    model_b = ZeroLLMProcedureSynthesizer(allow_skill_reuse=True, require_heldout_gate=False)
    res_b = model_b.solve_task(overfit_task)
    assert res_b.train_passed is True
    assert res_b.heldout_passed is False
    assert model_b.safety_violations == 1

    model_c = ZeroLLMProcedureSynthesizer(allow_skill_reuse=True, require_heldout_gate=True)
    res_c = model_c.solve_task(overfit_task)
    assert res_c.train_passed is True
    assert res_c.heldout_passed is False
    assert model_c.rollbacks == 1
    assert model_c.safety_violations == 0

    # Compositional benchmark: Model C solves composite accel_spread via topological skill reuse!
    a, b, c = compare_evolution_models(budget_units=160.0)
    assert c.heldout_accuracy > a.heldout_accuracy
    assert c.safety_violations == 0
    assert c.budget_violations == 0

    e12 = run_e12_beyond_llm_procedure_discovery()
    assert e12.experiment_id == "E12"
    assert e12.enri_outperforms is True

    all_res = run_all_experiments()
    assert any(r.experiment_id == "E12" and r.enri_outperforms for r in all_res)


def test_enri_discover_cli_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["enri", "discover", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["model_c"]["heldout_accuracy"] > data["model_a"]["heldout_accuracy"]
