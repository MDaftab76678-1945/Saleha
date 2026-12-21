"""CLI: `saleha neural` -- local KV-memory, training and repair-verification tools.

Thin command wrappers over the local neural engines added in the training /
cognitive / platform packages so they are reachable from the real CLI surface:
- `profile`: Ollama FlashAttention + KV quantization profile (kv_flash_engine)
- `cwm-export`: verified CWM execution-trace SFT JSONL (cwm_trace_sft)
- `fold`: AST dependency-preserving scope folding (holo_fold_trainer)
- `verify-repair`: discriminating subprocess repair check (self_healing_forge)
- `cex`: Z3-solved probe inputs for a bug signature (self_healing_forge)
- `cartridges`: prompt-to-domain selection and persisted cartridge list (octopus_cartridges)
- `continuum`: one measured fast/medium step of the 3-clock memory (saleha_x + continuum_memory)
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import click

from saleha.cli.commands import cli, console


@cli.group(name="neural")
def neural_group() -> None:
    """Local neural training, KV-memory and repair-verification commands."""


@neural_group.command(name="profile")
@click.option("--vram-mb", type=int, default=None, help="Override detected VRAM in MiB")
@click.option("--model-size-gb", type=float, default=8.1, help="Model size in GiB for the planner")
@click.option("--apply", is_flag=True, help="Set the Ollama env vars in this process")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def profile_cmd(vram_mb: int | None, model_size_gb: float, apply: bool, as_json: bool) -> None:
    """Show the recommended Ollama FlashAttention + KV-cache profile."""
    from saleha.core.platform.kv_flash_engine import (
        apply_ollama_flash_env,
        recommend_ollama_flash_profile,
    )

    profile = recommend_ollama_flash_profile(vram_mb=vram_mb, model_size_gb=model_size_gb)
    applied = apply_ollama_flash_env(profile) if apply else {}
    payload = {"profile": profile, "applied": applied}
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(f"VRAM: {profile['vram_total_mb']} MiB")
    for key, value in profile["env"].items():
        console.print(f"{key}={value}")


@neural_group.command(name="cwm-export")
@click.option("--out", "out_path", type=click.Path(dir_okay=False), required=True, help="JSONL output path")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def cwm_export_cmd(out_path: str, as_json: bool) -> None:
    """Execute and export verified CWM execution-trace SFT records as JSONL."""
    from saleha.core.training.cwm_trace_sft import build_cwm_sft_records

    records = build_cwm_sft_records()
    if not records:
        click.echo("No verified records produced; nothing written.", err=True)
        raise SystemExit(1)
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "\n".join(json.dumps(rec, ensure_ascii=True) for rec in records) + "\n",
        encoding="utf-8",
    )
    payload = {"out": str(target), "records": len(records)}
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
    else:
        console.print(f"Wrote {len(records)} verified records to {target}")


@neural_group.command(name="fold")
@click.argument("source_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--symbol", default=None, help="Target symbol to keep in full")
@click.option("--budget", default=1600, type=int, help="Character budget for folded output")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def fold_cmd(source_file: str, symbol: str | None, budget: int, as_json: bool) -> None:
    """Fold a Python source file's AST while keeping the target symbol intact."""
    from saleha.core.training.holo_fold_trainer import ASTScopeFolder

    source = Path(source_file).read_text(encoding="utf-8")
    result = ASTScopeFolder.fold_source(source, target_symbol=symbol, char_budget=max(64, budget))
    if as_json:
        click.echo(
            json.dumps(
                {
                    "original_chars": result.original_chars,
                    "folded_chars": result.folded_chars,
                    "compression_ratio": result.compression_ratio,
                    "kept_full_symbols": list(result.kept_full_symbols),
                    "folded_symbols": list(result.folded_symbols),
                    "hdc_fingerprint": result.hdc_fingerprint,
                    "folded_text": result.folded_text,
                },
                ensure_ascii=True,
            )
        )
        return
    click.echo(result.folded_text)


@neural_group.command(name="verify-repair")
@click.option("--broken", "broken_file", type=click.Path(exists=True, dir_okay=False), required=True)
@click.option("--repaired", "repaired_file", type=click.Path(exists=True, dir_okay=False), required=True)
@click.option("--tests", "tests_file", type=click.Path(exists=True, dir_okay=False), required=True)
@click.option("--timeout", default=10.0, type=float, help="Per-subprocess timeout in seconds")
def verify_repair_cmd(broken_file: str, repaired_file: str, tests_file: str, timeout: float) -> None:
    """Verify that a repair passes tests while the broken code fails them."""
    from saleha.core.training.self_healing_forge import verify_repair_in_subprocess

    broken = Path(broken_file).read_text(encoding="utf-8")
    repaired = Path(repaired_file).read_text(encoding="utf-8")
    tests = Path(tests_file).read_text(encoding="utf-8")
    ok, err = verify_repair_in_subprocess(broken, repaired, tests, timeout_sec=timeout)
    if ok:
        click.echo("VERIFIED: broken fails and repaired passes")
        return
    click.echo(f"REJECTED: {err}")
    raise SystemExit(1)


@neural_group.command(name="cex")
@click.option("--error", "error_msg", default="", help="Failure message text")
@click.option("--code-file", type=click.Path(exists=True, dir_okay=False), default=None)
def cex_cmd(error_msg: str, code_file: str | None) -> None:
    """Derive Z3-solved probe inputs for a recognized bug signature."""
    from saleha.core.training.self_healing_forge import synthesize_z3_counterexamples

    code = Path(code_file).read_text(encoding="utf-8") if code_file else ""
    examples = synthesize_z3_counterexamples(error_msg, code)
    click.echo(
        json.dumps(
            [
                {
                    "domain": ex.domain,
                    "description": ex.description,
                    "inputs": ex.inputs,
                    "expected_property": ex.expected_property,
                }
                for ex in examples
            ],
            ensure_ascii=True,
        )
    )


@neural_group.command(name="cartridges")
@click.argument("prompt", default="")
@click.option("--bank", "bank_path", type=click.Path(dir_okay=False), default=None, help="Cartridge bank file")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def cartridges_cmd(prompt: str, bank_path: str | None, as_json: bool) -> None:
    """Select matching domain cartridges and optionally list a persisted bank."""
    from saleha.core.platform.octopus_cartridges import (
        OctopusCartridgeBank,
        select_cartridges_for_prompt,
    )

    listed: list[dict] = []
    available: list[str] | None = None
    if bank_path:
        with OctopusCartridgeBank(bank_path) as bank:
            listed = bank.list_cartridges()
        available = [str(item.get("domain", "")) for item in listed if item.get("domain")]
    selected = select_cartridges_for_prompt(prompt, available_ids=available)
    payload = {"selected_domains": selected, "cartridges": listed}
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(f"Selected domains: {', '.join(selected) if selected else '(none)'}")
    for item in listed:
        console.print(f"{item['cartridge_id']} [{item['domain']}] pages={item['pages']} bytes={item['total_bytes']}")


@neural_group.command(name="continuum")
@click.option("--text", default="def add(a, b): return a + b", help="Context text to measure")
@click.option("--steps", default=2, type=int, help="Medium-clock TTT adaptation steps")
@click.option("--surprise-threshold", default=2.0, type=float, help="Cross-entropy threshold to adapt")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def continuum_cmd(text: str, steps: int, surprise_threshold: float, as_json: bool) -> None:
    """Run one fast/medium step of the 3-clock continuum memory on a small model."""
    raw = text.encode("utf-8", errors="ignore")
    if len(raw) < 4:
        click.echo("Text is too short for a continuum step (need at least 4 bytes).", err=True)
        raise SystemExit(2)
    try:
        import torch

        from saleha.core.cognitive.continuum_memory import ThreeClockContinuumMemory
        from saleha.core.cognitive.saleha_x import SalehaXConfig, SalehaXModel
    except ImportError as exc:
        click.echo(f"Missing optional dependency: {exc}. Install with: pip install -e .[training]", err=True)
        raise SystemExit(2) from exc

    torch.manual_seed(7)
    cfg = SalehaXConfig(
        d_model=32, n_heads=2, n_lanes=2, latent_kv_dim=8,
        engram_table_size=256, max_loops=2,
    )
    model = SalehaXModel(cfg)
    tmp_dir = tempfile.mkdtemp(prefix="saleha-neural-")
    try:
        memory = ThreeClockContinuumMemory(
            model, ssd_bank_path=Path(tmp_dir) / "slow_mem.bin", surprise_threshold=surprise_threshold
        )
        byte_ids = torch.tensor([[b % 256 for b in raw[:96]]], dtype=torch.long)
        report = memory.step_fast_and_medium(text, byte_ids, ttt_steps=max(1, steps))
        payload = {
            "fast_prefix_hit_ratio": report["fast_prefix_hit_ratio"],
            "surprise": {
                "cross_entropy": report["surprise"].cross_entropy,
                "entropy_bits": report["surprise"].entropy_bits,
                "should_memorize": report["surprise"].should_memorize,
            },
            "medium_adapted": report["medium_adapted"],
            "adapt_report": report["adapt_report"],
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(
        f"prefix_hit={payload['fast_prefix_hit_ratio']} "
        f"surprise_ce={payload['surprise']['cross_entropy']} "
        f"medium_adapted={payload['medium_adapted']}"
    )
