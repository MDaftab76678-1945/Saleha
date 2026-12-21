"""Tests for the four local proof weapons in proven_weapons_bench (offline parts)."""

from __future__ import annotations

import pytest

from saleha.core.rsi import proven_weapons_bench as bench
from saleha.core.rsi.crystal_engine import TaskRecord


def test_integrity_bench_detects_schema_rot_and_silent_noop_writes() -> None:
    res = bench._run_integrity_bench()
    assert res["valid_schema_allowed"] == "10/10"
    assert res["stale_schema_blocked"] == "10/10"
    assert res["silent_noop_false_success_caught"] == "5/5"
    assert res["unprotected_stale_blocked"] == "0/10"
    assert res["unprotected_noop_caught"] == "0/5"


def test_rvd_real_traces_improve_plateau_gap_on_real_subprocesses() -> None:
    res = bench._run_rvd_real_traces_bench()
    assert res["rvd_promoted"] is True
    assert res["plateau_gap_before"] > 0.0
    assert res["plateau_gap_after_rvd"] <= res["plateau_gap_before"]
    assert res["new_selection_accuracy"] == pytest.approx(1.0)


def test_entropy_tax_bench_ast_z3_is_deterministic_and_zero_token(monkeypatch) -> None:
    calls: list[str] = []

    class FakeLLM:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def generate(self, prompt: str):
            calls.append(prompt)
            return "SAFE", 5, 1, 1.0

    monkeypatch.setattr(bench, "LLMClient", FakeLLM)
    res = bench._run_entropy_tax_bench("http://localhost:11434/api/generate", "fake")
    assert res["cases"] == 10
    assert res["ast_z3_accuracy"] == pytest.approx(1.0)
    assert res["ast_z3_tokens"] == 0
    # The fake LLM answers SAFE for everything, so it gets exactly the 5 safe cases.
    assert res["llm_accuracy"] == pytest.approx(0.5)
    assert res["llm_tokens"] == 60
    assert len(calls) == 10


def test_crystal_scale_bench_runs_all_twenty_tasks_in_both_modes(monkeypatch) -> None:
    monkeypatch.setattr(bench, "LLMClient", lambda *a, **k: object())

    class FakeCrystalEngine:
        def __init__(self, llm, store, k_max=3, enable_ast_lifting=False) -> None:
            self.enable_ast_lifting = enable_ast_lifting

        def solve_task(self, task, enable_crystallization=True):
            crystal = enable_crystallization
            tokens = 40 if crystal else 100
            calls = 2 if crystal else 5
            return TaskRecord(
                task_id=task.task_id,
                lang=task.lang,
                family=task.family,
                is_novel=not bool(task.params),
                tier="TIER_A_HIT" if crystal else "CEGIS_PASS",
                passed=True,
                llm_calls=calls,
                prompt_tokens=tokens // 2,
                completion_tokens=tokens - tokens // 2,
                total_tokens=tokens,
                oracle_ms=10.0,
                llm_ms=5.0,
                false_promotion=False,
                promoted_new_rule=False,
                cegis_rounds=0,
                tier_b1_fixes=0,
                b1_lemmas_learned=0,
                sby_ran=False,
                sby_passed=False,
                last_err_sig="",
            )

    monkeypatch.setattr(bench, "CrystalEngine", FakeCrystalEngine)

    res = bench._run_crystal_scale("http://localhost:11434/api/generate", "fake")
    assert res["baseline"]["tasks"] == 20
    assert res["crystal_ast"]["tasks"] == 20
    assert res["baseline"]["passed"] == 20
    assert res["crystal_ast"]["passed"] == 20
    assert res["baseline"]["total_tokens"] == 2000
    assert res["crystal_ast"]["total_tokens"] == 800
    assert res["token_reduction_pct"] == 60.0
    assert res["call_reduction_pct"] == 60.0
    assert res["baseline"]["false_promotions"] == 0
    assert res["crystal_ast"]["false_promotions"] == 0
