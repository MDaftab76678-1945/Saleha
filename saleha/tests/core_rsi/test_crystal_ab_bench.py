"""Tests for the Crystal Core v1.0 A/B benchmark harness (offline, deterministic)."""

from __future__ import annotations

import json
from pathlib import Path

from saleha.core.rsi import crystal_ab_bench as bench
from saleha.core.rsi.crystal_engine import TaskRecord


def _record(
    task_id: str,
    *,
    passed: bool = True,
    tier: str = "TIER_A_HIT",
    llm_calls: int = 0,
    total_tokens: int = 0,
    tier_b1_fixes: int = 0,
    b1_lemmas_learned: int = 0,
    promoted_new_rule: bool = False,
    false_promotion: bool = False,
    oracle_ms: float = 10.0,
    llm_ms: float = 5.0,
) -> TaskRecord:
    return TaskRecord(
        task_id=task_id,
        lang="python",
        family="test",
        is_novel=False,
        tier=tier,
        passed=passed,
        llm_calls=llm_calls,
        prompt_tokens=total_tokens // 2,
        completion_tokens=total_tokens - total_tokens // 2,
        total_tokens=total_tokens,
        oracle_ms=oracle_ms,
        llm_ms=llm_ms,
        false_promotion=false_promotion,
        promoted_new_rule=promoted_new_rule,
        cegis_rounds=0,
        tier_b1_fixes=tier_b1_fixes,
        b1_lemmas_learned=b1_lemmas_learned,
        sby_ran=False,
        sby_passed=False,
        last_err_sig="",
    )


def test_build_python_stream_has_16_parametric_and_8_novel_tasks() -> None:
    tasks = bench.build_python_stream(seed=42)
    assert len(tasks) == 24
    ids = [t.task_id for t in tasks]
    assert len(set(ids)) == 24
    assert ids == [t.task_id for t in bench.build_python_stream(seed=42)]

    novel = [t for t in tasks if not t.params]
    parametric = [t for t in tasks if t.params]
    assert len(novel) == 8
    assert len(parametric) == 16
    assert all(t.task_id.startswith("novel_") for t in novel)
    assert {t.family for t in parametric} == {
        "clamp_val",
        "align_up",
        "ring_advance",
        "mask_bits",
    }
    for task in tasks:
        harness = task.make_harness(task.params)
        compile(harness, f"<{task.task_id}>", "exec")
        assert "assert " in harness


def test_summarize_records_aggregates_totals_and_windows() -> None:
    records = [
        _record("t1", tier="TIER_A_HIT", total_tokens=10, tier_b1_fixes=1, promoted_new_rule=True),
        _record("t2", tier="CEGIS_PASS", llm_calls=2, total_tokens=30, b1_lemmas_learned=1),
        _record("t3", passed=False, tier="FAIL", llm_calls=3, total_tokens=60, false_promotion=True),
        _record("t4", llm_calls=1, total_tokens=20),
        _record("t5", llm_calls=1, total_tokens=20),
        _record("t6", llm_calls=1, total_tokens=20),
        _record("t7", llm_calls=1, total_tokens=20),
    ]
    summary = bench.summarize_records(records, window=6)
    assert summary["tasks"] == 7
    assert summary["passed"] == 6
    assert summary["tier_a_hits"] == 5
    assert summary["b1_fixes"] == 1
    assert summary["b1_lemmas_learned"] == 1
    assert summary["rules_promoted"] == 1
    assert summary["false_promotions"] == 1
    assert summary["total_llm_calls"] == 9
    assert summary["total_tokens"] == 180
    assert summary["total_time_s"] == 0.1
    assert [w["window"] for w in summary["windows"]] == ["01-06", "07-07"]
    assert summary["windows"][0]["avg_tokens"] == 26.7
    assert summary["windows"][1]["n"] == 1


def test_run_ab_benchmark_computes_delta_and_writes_outputs(
    monkeypatch, tmp_path: Path
) -> None:
    warmups: list[tuple[str, str]] = []
    monkeypatch.setattr(
        bench,
        "_warmup_ollama",
        lambda endpoint, model: warmups.append((endpoint, model)),
    )
    monkeypatch.setattr(bench, "LLMClient", lambda *a, **k: object())

    class FakeCrystalEngine:
        def __init__(
            self,
            llm,
            store,
            k_max=3,
            enable_tier_b1=True,
            enable_ast_lifting=False,
        ) -> None:
            self.enable_ast_lifting = enable_ast_lifting
            self.enable_tier_b1 = enable_tier_b1

        def solve_task(self, task, enable_crystallization=True):
            if enable_crystallization:
                return _record(
                    task.task_id,
                    tier="TIER_A_HIT",
                    llm_calls=2,
                    total_tokens=40,
                    tier_b1_fixes=1 if self.enable_tier_b1 else 0,
                )
            return _record(
                task.task_id,
                tier="CEGIS_PASS",
                llm_calls=5,
                total_tokens=100,
                promoted_new_rule=True,
            )

    monkeypatch.setattr(bench, "CrystalEngine", FakeCrystalEngine)

    out_dir = tmp_path / "ab"
    results = bench.run_ab_benchmark(
        model="fake-model",
        endpoint="http://localhost:11434/api/generate",
        seed=7,
        out_dir=out_dir,
        include_ast_mode=True,
    )

    assert warmups == [("http://localhost:11434/api/generate", "fake-model")]
    assert results["baseline"]["tasks"] == 24
    assert results["baseline"]["passed"] == 24
    assert results["crystal"]["tasks"] == 24
    assert results["crystal"]["total_llm_calls"] == 48
    assert results["crystal"]["total_tokens"] == 960
    assert results["crystal_ast"]["total_llm_calls"] == 48
    assert results["delta"]["token_reduction_pct"] == 60.0
    assert results["delta"]["llm_call_reduction_pct"] == 60.0
    assert results["delta_ast"]["token_reduction_pct"] == 60.0
    assert results["delta_ast"]["llm_call_reduction_pct"] == 60.0

    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary == results
    for mode in ("baseline", "crystal", "crystal_ast"):
        lines = (out_dir / f"{mode}.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 24
        assert json.loads(lines[0])["task_id"]
