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
    for name in ("profile", "cwm-export", "fold", "verify-repair", "cex", "cartridges", "continuum", "arch"):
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


def test_neural_arch_commands() -> None:
    runner = CliRunner()
    listed = runner.invoke(cli, ["neural", "arch", "list", "--json"])
    assert listed.exit_code == 0, listed.output
    presets = json.loads(listed.output)
    assert {"gqa-nano", "mla-nano", "moe-nano"} <= set(presets)
    assert presets["mla-nano"]["attention_type"] == "mla"
    assert presets["moe-nano"]["is_moe"] is True
    assert presets["gqa-nano"]["kv_cache_bytes_per_token_fp16"] > 0

    inspected = runner.invoke(
        cli, ["neural", "arch", "inspect", "--preset", "gqa-nano", "--json"])
    assert inspected.exit_code == 0, inspected.output
    info = json.loads(inspected.output)
    assert info["preset"] == "gqa-nano"
    assert info["parameters"] > 1000
    assert info["kv_cache_bytes_per_token_fp16"] == info["config_report"]["kv_cache_bytes_per_token_fp16"]

    pytest.importorskip("torch")
    demo = runner.invoke(
        cli, ["neural", "arch", "demo", "--preset", "mla-nano",
              "--prompt", "1,2", "--tokens", "2", "--json"])
    assert demo.exit_code == 0, demo.output
    payload = json.loads(demo.output)
    assert payload["logits_shape"] == [1, 2, 256]
    assert len(payload["generated_ids"]) == 4
    assert payload["generated_new"] == 2
    assert payload["aux_loss"] is None
    assert payload["attention_shape"] == [1, 4, 2, 2]

    moe_demo = runner.invoke(
        cli, ["neural", "arch", "demo", "--preset", "moe-nano",
              "--prompt", "1", "--tokens", "1", "--json"])
    assert moe_demo.exit_code == 0, moe_demo.output
    assert json.loads(moe_demo.output)["aux_loss"] is not None

    bad = runner.invoke(cli, ["neural", "arch", "inspect", "--preset", "nope"])
    assert bad.exit_code == 2
    bad_prompt = runner.invoke(
        cli, ["neural", "arch", "demo", "--prompt", "9999"])
    assert bad_prompt.exit_code == 2
    bad_tokens = runner.invoke(
        cli, ["neural", "arch", "demo", "--tokens", "-1"])
    assert bad_tokens.exit_code == 2


def test_neural_arch_train_and_generate(tmp_path) -> None:
    pytest.importorskip("torch")
    runner = CliRunner()
    corpus = tmp_path / "corpus.txt"
    corpus.write_text(
        "def add(a, b):\\n    return a + b\\n\\n"
        "def sub(a, b):\\n    return a - b\\n\\n"
        "class Counter:\\n    def __init__(self):\\n        self.n = 0\\n\\n"
        "    def bump(self):\\n        self.n += 1\\n        return self.n\\n",
        encoding="utf-8",
    )
    out = tmp_path / "model.pt"
    trained = runner.invoke(cli, [
        "neural", "arch", "train", "--corpus", str(corpus), "--out", str(out),
        "--steps", "2", "--seq-len", "4", "--batch-size", "2",
        "--warmup-steps", "0", "--seed", "3", "--json",
    ])
    assert trained.exit_code == 0, trained.output
    payload = json.loads(trained.output)
    assert payload["preset"] == "gqa-tiny"
    assert payload["steps"] == 2
    assert payload["tokens_seen"] == 2 * 2 * 4
    assert payload["final_loss"] is not None and payload["final_loss"] > 0
    assert len(payload["history"]) == 2
    assert out.is_file()
    tok_path = tmp_path / "model.tokenizer.json"
    assert tok_path.is_file()
    assert payload["tokenizer"] == str(tok_path)

    evaluated = runner.invoke(cli, [
        "neural", "arch", "train", "--corpus", str(corpus),
        "--out", str(tmp_path / "eval_model.pt"), "--eval-file", str(corpus),
        "--steps", "1", "--seq-len", "4", "--batch-size", "2",
        "--warmup-steps", "0", "--json",
    ])
    assert evaluated.exit_code == 0, evaluated.output
    eval_payload = json.loads(evaluated.output)
    assert eval_payload["eval"] is not None
    assert eval_payload["eval"]["step"] == 1.0
    assert eval_payload["eval"]["perplexity"] > 0

    gen_args = [
        "neural", "arch", "generate", "--checkpoint", str(out),
        "--tokenizer", str(tok_path), "--prompt", "def add",
        "--tokens", "3", "--seed", "4", "--json",
    ]
    first = runner.invoke(cli, gen_args)
    assert first.exit_code == 0, first.output
    first_payload = json.loads(first.output)
    assert first_payload["prompt_ids"]
    assert first_payload["all_ids"] == (
        first_payload["prompt_ids"] + first_payload["new_ids"])
    second = runner.invoke(cli, gen_args)
    assert second.exit_code == 0, second.output
    assert json.loads(second.output)["new_ids"] == first_payload["new_ids"]

    plain = runner.invoke(cli, [
        "neural", "arch", "generate", "--checkpoint", str(out),
        "--tokenizer", str(tok_path), "--prompt", "def", "--tokens", "1",
    ])
    assert plain.exit_code == 0, plain.output

    bad_preset = runner.invoke(cli, [
        "neural", "arch", "train", "--corpus", str(corpus),
        "--out", str(tmp_path / "x.pt"), "--preset", "nope", "--json",
    ])
    assert bad_preset.exit_code == 2
    bad_steps = runner.invoke(cli, [
        "neural", "arch", "train", "--corpus", str(corpus),
        "--out", str(tmp_path / "x.pt"), "--steps", "0",
    ])
    assert bad_steps.exit_code == 2
    bad_warmup = runner.invoke(cli, [
        "neural", "arch", "train", "--corpus", str(corpus),
        "--out", str(tmp_path / "x.pt"), "--seq-len", "4",
        "--steps", "1", "--warmup-steps", "2",
    ])
    assert bad_warmup.exit_code == 2
    bad_prompt = runner.invoke(cli, [
        "neural", "arch", "generate", "--checkpoint", str(out),
        "--tokenizer", str(tok_path), "--prompt", "", "--json",
    ])
    assert bad_prompt.exit_code == 2
    bad_tokens = runner.invoke(cli, [
        "neural", "arch", "generate", "--checkpoint", str(out),
        "--tokenizer", str(tok_path), "--prompt", "def", "--tokens", "-1",
    ])
    assert bad_tokens.exit_code == 2
    too_long = runner.invoke(cli, [
        "neural", "arch", "generate", "--checkpoint", str(out),
        "--tokenizer", str(tok_path), "--prompt", "def", "--tokens", "200",
    ])
    assert too_long.exit_code == 2
