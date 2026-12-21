"""CLI smoke tests for `saleha neural` command group."""

from __future__ import annotations

import json

import pytest
from click.testing import CliRunner

from saleha.cli.commands import cli


def test_neural_help_lists_subcommands() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["neural", "--help"])
    assert res.exit_code == 0, res.output
    for name in ("profile", "cwm-export", "fold", "verify-repair", "cex", "cartridges", "continuum"):
        assert name in res.output


def test_neural_profile_json() -> None:
    runner = CliRunner()
    res = runner.invoke(cli, ["neural", "profile", "--vram-mb", "6144", "--json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["profile"]["env"]["OLLAMA_KV_CACHE_TYPE"] == "q8_0"


def test_neural_cwm_export_writes_verified_records(tmp_path) -> None:
    runner = CliRunner()
    out = tmp_path / "cwm.jsonl"
    res = runner.invoke(cli, ["neural", "cwm-export", "--out", str(out), "--json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["records"] >= 4
    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line]
    assert len(lines) == payload["records"]
    assert all(rec["metadata"]["verified"] is True for rec in lines)


def test_neural_fold_and_verify_repair_and_cex(tmp_path) -> None:
    runner = CliRunner()
    source = tmp_path / "sample.py"
    source.write_text(
        "VALUE = 3\n\ndef target(x): return x + VALUE\n\n"
        + "\n".join(f"def helper{i}(a): return a + {i}" for i in range(30)),
        encoding="utf-8",
    )
    res = runner.invoke(cli, ["neural", "fold", str(source), "--symbol", "target", "--budget", "300", "--json"])
    assert res.exit_code == 0, res.output
    folded = json.loads(res.output)
    assert "def target(x): return x + VALUE" in folded["folded_text"]
    assert "VALUE = 3" in folded["folded_text"]

    broken = tmp_path / "broken.py"
    broken.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    repaired = tmp_path / "repaired.py"
    repaired.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    tests = tmp_path / "tests.py"
    tests.write_text("assert add(2, 3) == 5\n", encoding="utf-8")
    ok = runner.invoke(
        cli,
        ["neural", "verify-repair", "--broken", str(broken), "--repaired", str(repaired), "--tests", str(tests)],
    )
    assert ok.exit_code == 0, ok.output
    assert "VERIFIED" in ok.output
    bad = runner.invoke(
        cli,
        ["neural", "verify-repair", "--broken", str(repaired), "--repaired", str(repaired), "--tests", str(tests)],
    )
    assert bad.exit_code == 1
    assert "REJECTED" in bad.output

    cex = runner.invoke(cli, ["neural", "cex", "--error", "IndexError on json path", "--code-file", str(broken)])
    assert cex.exit_code == 0, cex.output
    examples = json.loads(cex.output)
    assert any(ex["domain"] == "nested_index_bounds" for ex in examples)


def test_neural_cartridges_selects_persisted_domain(tmp_path) -> None:
    pytest.importorskip("torch")
    import torch

    from saleha.core.platform.octopus_cartridges import OctopusCartridgeBank

    bank_file = tmp_path / "bank.bin"
    with OctopusCartridgeBank(bank_file, hot_capacity_pages=8) as bank:
        bank.register_lora_cartridge(
            cartridge_id="parser_compiler",
            domain="parser_compiler",
            lora_pairs={"0": (torch.randn(4, 16), torch.randn(16, 4))},
            alpha=8.0,
            bits=4,
        )
    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["neural", "cartridges", "fix parse ast precedence bug", "--bank", str(bank_file), "--json"],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["selected_domains"] == ["parser_compiler"]
    assert payload["cartridges"][0]["cartridge_id"] == "parser_compiler"


def test_neural_continuum_runs_measured_step() -> None:
    pytest.importorskip("torch")
    pytest.importorskip("z3")
    runner = CliRunner()
    res = runner.invoke(
        cli,
        ["neural", "continuum", "--text", "def add(a, b): return a + b", "--steps", "1", "--json"],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert "fast_prefix_hit_ratio" in payload
    assert "cross_entropy" in payload["surprise"]
    assert payload["medium_adapted"] in (True, False)
