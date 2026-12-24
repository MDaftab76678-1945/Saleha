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
- `arch`: inspect, train and run the local PyTorch transformer architectures
"""

from __future__ import annotations

import json
import math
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


@neural_group.group(name="arch")
def arch_group() -> None:
    """Inspect and smoke-test frontier transformer architectures."""


@arch_group.command(name="list")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def arch_list_cmd(as_json: bool) -> None:
    """List built-in transformer presets (no PyTorch import needed)."""
    from saleha.core.training.transformer_spec import (
        PRESETS,
        config_report,
        preset_config,
    )

    reports = {name: config_report(preset_config(name)) for name in PRESETS}
    if as_json:
        click.echo(json.dumps(reports, ensure_ascii=True))
        return
    for name, info in reports.items():
        kind = info["attention_type"] + ("+moe" if info["is_moe"] else "")
        console.print(
            f"{name}: {kind} layers={info['n_layers']} d_model={info['d_model']} "
            f"heads={info['n_heads']}/{info['n_kv_heads']} "
            f"kv_bytes_per_token={info['kv_cache_bytes_per_token_fp16']}"
        )


@arch_group.command(name="inspect")
@click.option("--preset", default="gqa-nano", help="Preset name from 'neural arch list'")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def arch_inspect_cmd(preset: str, as_json: bool) -> None:
    """Build a preset on CPU and report real parameter and KV-cache counts."""
    from saleha.core.training.transformer_spec import config_report, preset_config

    try:
        config = preset_config(preset)
    except ValueError as exc:
        click.echo(str(exc), err=True)
        raise SystemExit(2) from exc
    try:
        from saleha.core.training.transformer_arch import build_model
    except ImportError as exc:
        click.echo(
            f"Missing optional dependency: {exc}. Install with: pip install -e .[training]",
            err=True,
        )
        raise SystemExit(2) from exc
    model = build_model(config)
    payload = model.describe()
    payload["preset"] = preset
    payload["config_report"] = config_report(config)
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(
        f"{preset}: parameters={payload['parameters']} "
        f"kv_bytes_per_token_fp16={payload['kv_cache_bytes_per_token_fp16']}"
    )


@arch_group.command(name="demo")
@click.option("--preset", default="gqa-nano", help="Preset name from 'neural arch list'")
@click.option("--prompt", default="1,2,3", help="Comma-separated token ids for the prompt")
@click.option("--tokens", default=4, type=int, help="Greedy tokens to generate")
@click.option("--seed", default=7, type=int, help="Torch seed for the random init")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def arch_demo_cmd(preset: str, prompt: str, tokens: int, seed: int, as_json: bool) -> None:
    """Run one cached forward pass and greedy generation on a tiny preset."""
    from saleha.core.training.transformer_spec import preset_config

    try:
        config = preset_config(preset)
    except ValueError as exc:
        click.echo(str(exc), err=True)
        raise SystemExit(2) from exc
    if tokens < 0:
        click.echo("--tokens must be >= 0", err=True)
        raise SystemExit(2)
    try:
        prompt_ids = [int(part.strip()) for part in prompt.split(",") if part.strip()]
    except ValueError as exc:
        click.echo("--prompt must be comma-separated integer token ids", err=True)
        raise SystemExit(2) from exc
    if not prompt_ids:
        click.echo("--prompt must contain at least one token id", err=True)
        raise SystemExit(2)
    if any(tok < 0 or tok >= config.vocab_size for tok in prompt_ids):
        click.echo(f"prompt token ids must be in [0, {config.vocab_size})", err=True)
        raise SystemExit(2)
    if len(prompt_ids) + tokens > config.max_seq_len:
        click.echo(
            f"prompt + tokens exceeds max_seq_len {config.max_seq_len}", err=True
        )
        raise SystemExit(2)
    try:
        import torch

        from saleha.core.training.transformer_arch import build_model
    except ImportError as exc:
        click.echo(
            f"Missing optional dependency: {exc}. Install with: pip install -e .[training]",
            err=True,
        )
        raise SystemExit(2) from exc
    torch.manual_seed(seed)
    model = build_model(config)
    model.eval()
    input_ids = torch.tensor([prompt_ids], dtype=torch.long)
    with torch.no_grad():
        prefill = model(input_ids, use_cache=True, return_attn=True)
        generated = model.generate(input_ids, max_new_tokens=tokens, temperature=0.0)
    payload = {
        "preset": preset,
        "parameters": model.num_parameters(True),
        "logits_shape": list(prefill.logits.shape),
        "attention_shape": (
            list(prefill.attentions[0].shape) if prefill.attentions else []
        ),
        "aux_loss": (
            float(prefill.aux_loss.item()) if prefill.aux_loss is not None else None
        ),
        "generated_ids": [int(tok) for tok in generated[0].tolist()],
        "generated_new": tokens,
    }
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(
        f"{preset}: logits={payload['logits_shape']} aux_loss={payload['aux_loss']} "
        f"generated={payload['generated_ids']}"
    )


@arch_group.command(name="train")
@click.option("--corpus", required=True,
              type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="UTF-8 text corpus file to learn from")
@click.option("--out", required=True, type=click.Path(dir_okay=False, path_type=Path),
              help="Checkpoint output path (weights + config)")
@click.option("--preset", default="gqa-tiny", show_default=True,
              help="Transformer preset from 'neural arch list'")
@click.option("--tokenizer", default=None,
              type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Existing tokenizer JSON; trained from corpus when omitted")
@click.option("--steps", default=20, type=int, show_default=True)
@click.option("--seq-len", default=16, type=int, show_default=True)
@click.option("--batch-size", default=4, type=int, show_default=True)
@click.option("--lr", default=1e-3, type=float, show_default=True)
@click.option("--grad-accum", default=1, type=int, show_default=True)
@click.option("--warmup-steps", default=0, type=int, show_default=True)
@click.option("--seed", default=0, type=int, show_default=True)
@click.option("--eval-file", default=None,
              type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Optional held-out UTF-8 text file for loss/perplexity")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def arch_train_cmd(
    corpus: Path,
    out: Path,
    preset: str,
    tokenizer: Path | None,
    steps: int,
    seq_len: int,
    batch_size: int,
    lr: float,
    grad_accum: int,
    warmup_steps: int,
    seed: int,
    eval_file: Path | None,
    as_json: bool,
) -> None:
    """Train a preset on a text corpus and save checkpoint + tokenizer."""
    from saleha.core.training.transformer_spec import preset_config

    try:
        config = preset_config(preset)
    except ValueError as exc:
        click.echo(str(exc), err=True)
        raise SystemExit(2) from exc
    try:
        import torch

        from saleha.core.training.transformer_arch import build_model, save_checkpoint
        from saleha.core.training.transformer_tokenizer import BPETokenizer, train_bpe
        from saleha.core.training.transformer_trainer import (
            TrainConfig,
            train_transformer,
        )
    except ImportError as exc:
        click.echo(
            f"Missing optional dependency: {exc}. Install with: pip install -e .[training]",
            err=True,
        )
        raise SystemExit(2) from exc
    try:
        corpus_text = corpus.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        click.echo(f"could not read corpus: {exc}", err=True)
        raise SystemExit(2) from exc
    if not corpus_text.strip():
        click.echo("corpus is empty", err=True)
        raise SystemExit(2)

    if tokenizer is not None:
        try:
            tok = BPETokenizer.load(tokenizer)
        except (OSError, ValueError) as exc:
            click.echo(f"could not load tokenizer: {exc}", err=True)
            raise SystemExit(2) from exc
        if tok.vocab_size != config.vocab_size:
            click.echo(
                f"tokenizer vocab_size {tok.vocab_size} does not match preset "
                f"vocab_size {config.vocab_size}",
                err=True,
            )
            raise SystemExit(2)
        tokenizer_path = tokenizer
    else:
        tok = train_bpe(corpus_text, config.vocab_size)
        tokenizer_path = out.with_suffix(".tokenizer.json")

    try:
        train_config = TrainConfig(
            steps=steps,
            batch_size=batch_size,
            seq_len=seq_len,
            lr=lr,
            warmup_steps=warmup_steps,
            grad_accum_steps=grad_accum,
            seed=seed,
        )
    except ValueError as exc:
        click.echo(str(exc), err=True)
        raise SystemExit(2) from exc
    if seq_len > config.max_seq_len:
        click.echo(
            f"seq_len {seq_len} exceeds preset max_seq_len {config.max_seq_len}",
            err=True,
        )
        raise SystemExit(2)

    token_ids = tok.encode(corpus_text, add_eos=True)
    if len(token_ids) < seq_len + 1:
        click.echo(
            f"corpus encodes to {len(token_ids)} tokens; need at least "
            f"seq_len + 1 = {seq_len + 1}",
            err=True,
        )
        raise SystemExit(2)
    eval_ids: list[int] | None = None
    if eval_file is not None:
        try:
            eval_text = eval_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            click.echo(f"could not read eval file: {exc}", err=True)
            raise SystemExit(2) from exc
        eval_ids = tok.encode(eval_text, add_eos=True)
        if len(eval_ids) < seq_len + 1:
            click.echo(
                f"eval file encodes to {len(eval_ids)} tokens; need at least "
                f"seq_len + 1 = {seq_len + 1}",
                err=True,
            )
            raise SystemExit(2)

    try:
        torch.manual_seed(seed)
        model = build_model(config)
        result = train_transformer(model, token_ids, train_config, eval_ids)
        save_checkpoint(model, out)
        tok.save(tokenizer_path)
    except (OSError, RuntimeError, ValueError) as exc:
        click.echo(f"training failed: {exc}", err=True)
        raise SystemExit(1) from exc

    payload = {
        "preset": preset,
        "checkpoint": str(out),
        "tokenizer": str(tokenizer_path),
        "steps": result.steps,
        "parameters": model.num_parameters(True),
        "tokens_seen": result.tokens_seen,
        "final_loss": result.final_loss,
        "elapsed_s": round(result.elapsed_s, 4),
        "eval": result.eval,
        "history": result.history,
    }
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(
        f"{preset}: steps={result.steps} final_loss={result.final_loss} "
        f"tokens={result.tokens_seen} checkpoint={out} tokenizer={tokenizer_path}"
    )
    if result.eval is not None:
        console.print(
            f"eval loss={result.eval['loss']:.4f} "
            f"perplexity={result.eval['perplexity']:.2f}"
        )


@arch_group.command(name="generate")
@click.option("--checkpoint", required=True,
              type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--tokenizer", required=True,
              type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--prompt", required=True, help="Text prompt to encode")
@click.option("--tokens", default=16, type=int, show_default=True)
@click.option("--temperature", default=0.0, type=float, show_default=True)
@click.option("--top-k", default=0, type=int, show_default=True)
@click.option("--top-p", default=0.0, type=float, show_default=True)
@click.option("--seed", default=0, type=int, show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def arch_generate_cmd(
    checkpoint: Path,
    tokenizer: Path,
    prompt: str,
    tokens: int,
    temperature: float,
    top_k: int,
    top_p: float,
    seed: int,
    as_json: bool,
) -> None:
    """Load a trained checkpoint and generate text with the KV cache."""
    try:
        import torch

        from saleha.core.training.transformer_arch import load_checkpoint
        from saleha.core.training.transformer_tokenizer import BPETokenizer
    except ImportError as exc:
        click.echo(
            f"Missing optional dependency: {exc}. Install with: pip install -e .[training]",
            err=True,
        )
        raise SystemExit(2) from exc
    try:
        model, config = load_checkpoint(checkpoint)
        tok = BPETokenizer.load(tokenizer)
    except (OSError, ValueError, RuntimeError) as exc:
        click.echo(f"could not load model or tokenizer: {exc}", err=True)
        raise SystemExit(2) from exc
    if tok.vocab_size != config.vocab_size:
        click.echo(
            f"tokenizer vocab_size {tok.vocab_size} does not match checkpoint "
            f"vocab_size {config.vocab_size}",
            err=True,
        )
        raise SystemExit(2)
    if tokens < 0:
        click.echo("--tokens must be >= 0", err=True)
        raise SystemExit(2)
    if not math.isfinite(temperature):
        click.echo("--temperature must be finite", err=True)
        raise SystemExit(2)
    if top_k < 0:
        click.echo("--top-k must be >= 0", err=True)
        raise SystemExit(2)
    if not 0.0 <= top_p <= 1.0:
        click.echo("--top-p must be in [0, 1]", err=True)
        raise SystemExit(2)
    prompt_ids = tok.encode(prompt, add_eos=False)
    if not prompt_ids:
        click.echo("prompt produced no tokens", err=True)
        raise SystemExit(2)
    if len(prompt_ids) + tokens > config.max_seq_len:
        click.echo(
            f"prompt tokens {len(prompt_ids)} + tokens {tokens} exceeds "
            f"max_seq_len {config.max_seq_len}",
            err=True,
        )
        raise SystemExit(2)
    generator = torch.Generator().manual_seed(seed)
    input_ids = torch.tensor([prompt_ids], dtype=torch.long)
    with torch.no_grad():
        generated = model.generate(
            input_ids,
            max_new_tokens=tokens,
            temperature=temperature,
            top_k=top_k,
            top_p=top_p,
            generator=generator,
        )
    raw_new = [int(tok_id) for tok_id in generated[0, len(prompt_ids):].tolist()]
    stopped_at_eos = tok.eos_id is not None and tok.eos_id in raw_new
    if stopped_at_eos and tok.eos_id is not None:
        new_ids = raw_new[: raw_new.index(tok.eos_id)]
    else:
        new_ids = raw_new
    text = tok.decode(new_ids)
    payload = {
        "checkpoint": str(checkpoint),
        "prompt": prompt,
        "prompt_ids": prompt_ids,
        "new_ids": new_ids,
        "all_ids": prompt_ids + new_ids,
        "text": text,
        "stopped_at_eos": stopped_at_eos,
    }
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    click.echo(f"new_ids={new_ids}")
    click.echo(f"text={json.dumps(text, ensure_ascii=True)}")
