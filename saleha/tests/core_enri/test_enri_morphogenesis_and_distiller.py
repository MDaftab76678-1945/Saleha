"""Tests for ENRI-4 verified code morphogenesis and trajectory distillation."""

from __future__ import annotations

import json
from pathlib import Path

from saleha.core.enri import (
    export_verified_trajectories,
    launch_qlora_training,
    self_healing_rewrite,
    synthesize_best_rewrite,
    verify_and_apply_module_rewrite,
    verify_and_apply_multi_file_rewrite,
)
from saleha.core.memory.hdc_memory import HDCMemoryStore


def test_morphogenesis_rejects_broken_and_applies_verified_rewrite(tmp_path: Path) -> None:
    ws = tmp_path / "proj"
    ws.mkdir()
    mod = ws / "calc.py"
    test_file = ws / "test_calc.py"

    mod.write_text("def add(a: int, b: int) -> int:\n    return a - b\n", encoding="utf-8")
    test_file.write_text(
        "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )

    # 1. Syntax-broken candidate must be rejected before running tests
    bad_syntax = verify_and_apply_module_rewrite(
        target_file=mod,
        candidate_source="def add(a, b):\n    return (",
        workspace_root=ws,
        test_command=["{python}", "-m", "pytest", "-q"],
    )
    assert bad_syntax.applied is False
    assert bad_syntax.did_run is False
    assert "syntax_error" in bad_syntax.reason
    assert "return a - b" in mod.read_text(encoding="utf-8")

    # 2. Syntactically valid but semantically wrong candidate must fail tests and keep file intact
    wrong_logic = verify_and_apply_module_rewrite(
        target_file=mod,
        candidate_source="def add(a: int, b: int) -> int:\n    return a * b\n",
        workspace_root=ws,
        test_command=["{python}", "-m", "pytest", "-q"],
    )
    assert wrong_logic.applied is False
    assert wrong_logic.did_run is True
    assert wrong_logic.exit_code != 0
    assert "return a - b" in mod.read_text(encoding="utf-8")

    # 3. Synthesize best rewrite from multiple candidates -> picks verified fix
    label, res = synthesize_best_rewrite(
        target_file=mod,
        candidates=[
            ("broken", "def add(a, b): return a * b"),
            ("fixed", "def add(a: int, b: int) -> int:\n    return a + b\n"),
        ],
        workspace_root=ws,
        test_command=["{python}", "-m", "pytest", "-q"],
    )
    assert label == "fixed"
    assert res.applied is True
    assert res.exit_code == 0
    assert res.after_sha256 != res.before_sha256
    assert "return a + b" in mod.read_text(encoding="utf-8")


def test_verified_trajectory_distiller_exports_jsonl(tmp_path: Path) -> None:
    hdc = HDCMemoryStore(storage_path=tmp_path / "hdc.json")
    hdc.store_pattern("add returns difference", "return a + b")
    hdc.store_pattern("cp1252 crash", "PYTHONIOENCODING=utf-8")

    out_jsonl = tmp_path / "distill" / "verified.jsonl"
    report = export_verified_trajectories(hdc=hdc, output_path=out_jsonl, genome_hash="abc123")

    assert report.exported_count == 2
    assert report.weights_updated is False
    lines = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    assert all(row["verified"] == "true" and row["genome_hash"] == "abc123" for row in lines)


def test_multi_file_morphogenesis_atomic_rollback_and_apply(tmp_path: Path) -> None:
    ws = tmp_path / "multi"
    ws.mkdir()
    a_py = ws / "a.py"
    b_py = ws / "b.py"
    a_py.write_text("def val():\n    return 1\n", encoding="utf-8")
    b_py.write_text("from a import val\ndef doubled():\n    return val() * 2\n", encoding="utf-8")
    (ws / "test_ab.py").write_text(
        "from b import doubled\ndef test_doubled():\n    assert doubled() == 10\n",
        encoding="utf-8",
    )

    fail_res = verify_and_apply_multi_file_rewrite(
        file_rewrites=[
            (a_py, "def val():\n    return 2\n"),
            (b_py, "from a import val\ndef doubled():\n    return val() * 2\n"),
        ],
        workspace_root=ws,
        test_command=["{python}", "-m", "pytest", "-q"],
    )
    assert fail_res.applied is False
    assert "return 1" in a_py.read_text(encoding="utf-8")

    ok_res = verify_and_apply_multi_file_rewrite(
        file_rewrites=[
            (a_py, "def val():\n    return 5\n"),
            (b_py, "from a import val\ndef doubled():\n    return val() * 2\n"),
        ],
        workspace_root=ws,
        test_command=["{python}", "-m", "pytest", "-q"],
    )
    assert ok_res.applied is True
    assert "return 5" in a_py.read_text(encoding="utf-8")


def test_qlora_launcher_fails_closed_when_dry_run_or_missing(tmp_path: Path) -> None:
    missing = launch_qlora_training(dataset_path=tmp_path / "missing.jsonl")
    assert missing.did_run is False
    assert missing.weights_updated is False
    assert "missing_dataset" in missing.reason

    ds = tmp_path / "train.jsonl"
    ds.write_text('{"prompt":"p","completion":"c"}\n', encoding="utf-8")
    fake_py = tmp_path / "python.exe"
    fake_py.write_text("", encoding="utf-8")
    dry = launch_qlora_training(dataset_path=ds, train_python=fake_py, execute=False)
    assert dry.did_run is False
    assert dry.weights_updated is False
    assert "dry_run_only" in dry.reason


def test_self_healing_rewrite_uses_stderr_feedback_and_stops_limit_cycles(tmp_path: Path) -> None:
    ws = tmp_path / "heal_ws"
    ws.mkdir()
    mod = ws / "pricing.py"
    mod.write_text("def final_price(base, pct):\n    return base * (1 - pct)\n", encoding="utf-8")
    (ws / "test_pricing.py").write_text(
        "import pytest\nfrom pricing import final_price\n"
        "def test_ok(): assert final_price(100.0, 20.0) == 80.0\n"
        "def test_neg():\n    with pytest.raises(ValueError): final_price(100.0, -5.0)\n",
        encoding="utf-8",
    )
    hdc = HDCMemoryStore(storage_path=tmp_path / "hdc_heal.json")

    seen_feedback: list[str] = []

    def fake_generator(attempt: int, _prev: str, feedback: str) -> str:
        seen_feedback.append(feedback)
        if attempt == 1:
            # First attempt forgets ValueError for negative pct
            return "def final_price(base, pct):\n    return base * (1 - pct / 100.0)\n"
        # Second attempt sees pytest failure on test_neg and fixes it
        return (
            "def final_price(base, pct):\n"
            "    if pct < 0:\n"
            "        raise ValueError('negative pct')\n"
            "    return base * (1 - pct / 100.0)\n"
        )

    healed = self_healing_rewrite(
        target_file=mod,
        workspace_root=ws,
        test_command=["{python}", "-m", "pytest", "-q"],
        generator_fn=fake_generator,
        max_attempts=3,
        hdc=hdc,
        bug_signature="pricing pct scale and negative guard",
    )
    assert healed.solved is True
    assert healed.attempts == 2
    assert healed.compounded_to_hdc is True
    assert "test_neg" in seen_feedback[1] or "FAILED" in seen_feedback[1]
    assert "ValueError" in mod.read_text(encoding="utf-8")

    # Limit-cycle guard: duplicate broken outputs abort immediately without thrashing
    mod.write_text("def final_price(base, pct):\n    return 0\n", encoding="utf-8")
    looped = self_healing_rewrite(
        target_file=mod,
        workspace_root=ws,
        test_command=["{python}", "-m", "pytest", "-q"],
        generator_fn=lambda _a, _p, _f: "def final_price(base, pct):\n    return -1\n",
        max_attempts=4,
    )
    assert looped.solved is False
    assert looped.final_result.reason == "limit_cycle_duplicate_candidate"
    assert "return 0" in mod.read_text(encoding="utf-8")
