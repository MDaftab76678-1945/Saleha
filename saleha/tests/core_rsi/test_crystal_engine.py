"""Ground-truth tests for Crystal Core v1.0 (real Python subprocess oracle + portable bundles)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from saleha.cli.commands import cli
from saleha.core.rsi.crystal_engine import (
    RuleStore,
    run_python_crystal_smoke,
    sv_counter_formal,
    sv_fifo_formal,
    sv_parity_tb,
)


def test_crystal_smoke_passes_all_six_real_oracle_checks() -> None:
    res = run_python_crystal_smoke()
    assert res["all_6_checks_passed"] is True
    assert res["tier_a_zero_tokens"] is True
    assert res["tier_b1_reused"] is True
    assert res["probe_rejected_cheat"] is True
    assert res["auto_retired_poison"] is True
    assert res["imported_rules"] == 1
    assert res["imported_lemmas"] == 1


def test_gemini_sv_fixes_and_lemma_retirement_threshold(tmp_path: Path) -> None:
    parity = sv_parity_tb({"WIDTH": 8})
    assert "32'h9E3779B1" in parity

    cnt_sv, cnt_sby = sv_counter_formal({"WIDTH": 8})
    assert "8'd0" in cnt_sv and "8'd1" in cnt_sv
    assert "read_verilog -sv -formal dut.sv" in cnt_sby

    fifo_sv, fifo_sby = sv_fifo_formal({"WIDTH": 8, "DEPTH": 16})
    assert "depth 22" in fifo_sby
    assert "rd_data == ref_rdata" in fifo_sv
    assert "read_verilog -sv -formal dut.sv" in fifo_sby

    store = RuleStore(tmp_path / "l.sqlite")
    store.promote_lemma("python", "AttributeError", '{"kind": "substr", "old": "a", "new": "b"}')
    lid = store.get_active_lemmas("python", "AttributeError")[0].lemma_id
    # One unrelated failure must NOT immediately retire the lemma.
    store.record_lemma_fail(lid)
    assert len(store.get_active_lemmas("python", "AttributeError")) == 1
    store.record_lemma_fail(lid)
    assert len(store.get_active_lemmas("python", "AttributeError")) == 1
    # Third failure (> pass_count=1) retires it cleanly.
    store.record_lemma_fail(lid)
    assert store.get_active_lemmas("python", "AttributeError") == []
    store.close()


def test_crystal_bundle_rejects_tampered_sha256(tmp_path: Path) -> None:
    src = RuleStore(tmp_path / "src.sqlite")
    src.promote("abc123", "python", "clamp", "def f(x):\n    return @@LIMIT@@\n")
    bundle = tmp_path / "b.crystal.json"
    src.export_bundle(bundle)
    src.close()

    data = json.loads(bundle.read_text(encoding="utf-8"))
    data["payload"]["rules"][0]["template"] = "def f(x):\n    return 9999\n"
    bundle.write_text(json.dumps(data), encoding="utf-8")

    dst = RuleStore(tmp_path / "dst.sqlite")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        dst.import_bundle(bundle)
    dst.close()


def test_rsi_crystal_smoke_cli_runs_live() -> None:
    res = CliRunner().invoke(cli, ["rsi", "crystal-smoke", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["smoke"]["all_6_checks_passed"] is True
