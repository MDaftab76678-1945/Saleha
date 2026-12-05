"""CLI: `saleha align` -- Frontier Post-Training Alignment & PRM Compute Scaling.

Provides commands to:
1. Verify code against physical hardware & SMT contracts (RLHVR).
2. Audit constitutional AI rubrics (RLAIF).
3. Decompose code into steps and score via Process Reward Model (PRM).
4. Generate contrastive dialogue pairs (RLCD).
5. Compile and export Direct Preference Optimization (DPO) datasets.
6. Check preference store stats.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import click
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group("align")
def align_group() -> None:
    """Post-Training Alignment, RLHVR, PRM & DPO Engine."""


@align_group.command("status")
def align_status_cmd() -> None:
    """Displays physical alignment store metrics and contrastive dataset stats."""
    from saleha.core.alignment.preference_store import RLHFStore

    store = RLHFStore()
    summary = store.get_summary()

    table = Table(title="Saleha Frontier Alignment Preference Store", safe_box=True)
    table.add_column("Metric", style="cyan bold")
    table.add_column("Value", justify="right", style="bold")

    table.add_row("Total Human Feedback", str(summary["total_feedback_entries"]))
    table.add_row("Positive (Thumbs Up)", f"[green]{summary['positive_feedback_count']}[/green]")
    table.add_row("Negative (Thumbs Down)", f"[red]{summary['negative_feedback_count']}[/red]")
    table.add_row("Avg Human Rating", f"{summary['average_human_rating']:+.3f}")
    table.add_row("Stored Contrastive Pairs", str(summary["total_contrastive_pairs"]))
    table.add_row("Database Path", summary["db_path"])

    console.print(table)


@align_group.command("rlhvr")
@click.argument("code_file", type=click.Path(exists=True))
@click.option("--test", "test_file", type=click.Path(exists=True), default=None, help="Optional test file to execute in sandbox.")
def align_rlhvr_cmd(code_file: str, test_file: Optional[str]) -> None:
    """Evaluates code physically against Win32 Job Object sandbox, AST, and Z3 SMT contracts."""
    from saleha.core.alignment.verifiable_rewards import RLHVRVerifier

    code = Path(code_file).read_text(encoding="utf-8")
    test_code = Path(test_file).read_text(encoding="utf-8") if test_file else None

    verifier = RLHVRVerifier()
    console.print(f"[bold cyan]Evaluating physical verifiable reward for:[/] {code_file}")
    sig = verifier.verify_code(code, test_code=test_code)

    table = Table(title="RLHVR Physical Reward Verification", safe_box=True)
    table.add_column("Check / Metric", style="cyan bold")
    table.add_column("Result", justify="right")

    hw_color = "green" if sig.hardware_reward > 0 else "red"
    table.add_row("Hardware Reward (RLHVR)", f"[{hw_color}]{sig.hardware_reward:+.3f}[/]")
    table.add_row("AI Rubric Reward (RLAIF)", f"{sig.ai_feedback_reward:.3f}")
    table.add_row("Composite Alignment Score", f"[{hw_color}]{sig.composite_score:+.3f}[/]")
    table.add_row("Sandbox Tests Passed", "[green]YES[/green]" if sig.passed_tests else "[red]NO[/red]")
    table.add_row("AST Syntax Valid", "[green]YES[/green]" if sig.ast_valid else "[red]NO[/red]")
    table.add_row("SMT Formal Contract", "[green]VERIFIED[/green]" if sig.smt_verified else "[yellow]UNVERIFIED[/yellow]")
    table.add_row("Security Clean", "[green]YES[/green]" if sig.security_clean else "[red]VIOLATION[/red]")
    table.add_row("Execution Time", f"{sig.execution_time_ms:.2f} ms")
    table.add_row("Memory Limit Hit", "[red]YES[/red]" if sig.memory_limit_hit else "[green]NO[/green]")

    console.print(table)


@align_group.command("rlaif")
@click.argument("code_file", type=click.Path(exists=True))
def align_rlaif_cmd(code_file: str) -> None:
    """Audits constitutional code rubrics: security, typing, complexity, and defensive structure."""
    from saleha.core.alignment.verifiable_rewards import RLAIFAuditor

    code = Path(code_file).read_text(encoding="utf-8")
    auditor = RLAIFAuditor()
    rubric = auditor.audit_code(code)

    table = Table(title="RLAIF Constitutional AI Rubrics", safe_box=True)
    table.add_column("Constitutional Dimension", style="cyan bold")
    table.add_column("Score (0.0 to 1.0)", justify="right", style="bold")

    table.add_row("Security Posture", f"{rubric['security_score']:.2f}")
    table.add_row("Type Coverage", f"{rubric['type_coverage']:.2f}")
    table.add_row("Cyclomatic Simplicity", f"{rubric['complexity_score']:.2f}")
    table.add_row("Defensive Guarding", f"{rubric['defensive_score']:.2f}")
    table.add_row("Composite AI Rubric", f"[green]{rubric['composite_score']:.3f}[/green]")

    console.print(table)


@align_group.command("prm")
@click.argument("code_file", type=click.Path(exists=True))
def align_prm_cmd(code_file: str) -> None:
    """Decomposes code into logical steps and scores each with the Process Reward Model."""
    from saleha.core.alignment.prm_mcts_engine import ProcessRewardModel

    code = Path(code_file).read_text(encoding="utf-8")
    prm = ProcessRewardModel()
    steps = prm.decompose_code_to_steps(code)

    table = Table(title=f"Process Reward Model Step Breakdown: {code_file}", safe_box=True)
    table.add_column("Step", justify="center", style="cyan bold")
    table.add_column("Type", style="bold")
    table.add_column("PRM Score", justify="right")
    table.add_column("Status", justify="center")
    table.add_column("Diagnostics", style="dim")

    for s in steps:
        score_color = "green" if s.prm_score >= 0.7 else "yellow" if s.prm_score >= 0.4 else "red"
        status_text = "[green]VALID[/green]" if s.is_valid else "[red]PRUNED[/red]"
        diag_text = "; ".join(s.diagnostics) if s.diagnostics else "None"
        table.add_row(
            str(s.step_index),
            s.step_type,
            f"[{score_color}]{s.prm_score:.3f}[/]",
            status_text,
            diag_text,
        )

    console.print(table)


@align_group.command("rlcd")
@click.argument("code_file", type=click.Path(exists=True))
@click.option("--prompt", required=True, help="Task description prompt.")
@click.option("--test", "test_file", type=click.Path(exists=True), default=None, help="Optional verification test.")
def align_rlcd_cmd(code_file: str, prompt: str, test_file: Optional[str]) -> None:
    """Generates and verifies contrastive critique-revision pairs from code."""
    from saleha.core.alignment.contrastive_rlcd import RLCDGenerator
    from saleha.core.alignment.preference_store import RLHFStore

    code = Path(code_file).read_text(encoding="utf-8")
    test_code = Path(test_file).read_text(encoding="utf-8") if test_file else None

    generator = RLCDGenerator()
    pairs = generator.generate_contrastive_perturbations(clean_code=code, prompt=prompt, test_code=test_code)

    if not pairs:
        console.print("[yellow]No valid contrastive pairs with measurable margin could be synthesized.[/yellow]")
        return

    store = RLHFStore()
    table = Table(title="Synthesized Contrastive Dialogue Pairs (RLCD)", safe_box=True)
    table.add_column("Pair ID", style="cyan bold")
    table.add_column("Chosen Reward", justify="right")
    table.add_column("Rejected Reward", justify="right")
    table.add_column("Margin Delta", justify="right", style="green bold")
    table.add_column("Critique", style="dim")

    for p in pairs:
        # Persist to store
        store.record_pair(
            prompt=p.prompt,
            chosen=p.chosen,
            rejected=p.rejected,
            margin_score=p.margin_score,
            source="rlcd_cli",
        )
        table.add_row(
            p.pair_id,
            f"{p.chosen_reward:+.3f}",
            f"{p.rejected_reward:+.3f}",
            f"{p.margin_score:+.3f}",
            p.critique[:60] + "...",
        )

    console.print(table)
    console.print(f"[bold green]Saved {len(pairs)} verified contrastive pairs to preference store.[/bold green]")


@align_group.command("dpo-export")
@click.argument("output_path", type=click.Path())
@click.option("--min-margin", default=0.15, type=float, help="Minimum reward margin threshold.")
@click.option("--limit", default=1000, type=int, help="Maximum number of pairs to export.")
def align_dpo_export_cmd(output_path: str, min_margin: float, limit: int) -> None:
    """Exports curated preference pairs to JSONL format for Hugging Face TRL DPOTrainer."""
    from saleha.core.alignment.preference_store import DPOBatchExporter

    exporter = DPOBatchExporter()
    count = exporter.export_to_jsonl(output_path, min_margin=min_margin, limit=limit)
    console.print(f"[bold green]Successfully exported {count} DPO pairs (min margin >= {min_margin}) to:[/] {output_path}")


@align_group.command("rlvr-ingest")
@click.option("--limit", default=10, type=int, help="Number of instances to fetch and verify.")
@click.option("--offset", default=0, type=int, help="Starting row offset in dataset.")
@click.option("--output", default="saleha_4b_rlvr.jsonl", help="Output JSONL filename.")
@click.option("--dataset", default="allenai/rlvr-code-data-python-r1-format-filtered", help="HuggingFace dataset repository.")
def align_rlvr_ingest_cmd(limit: int, offset: int, output: str, dataset: str) -> None:
    """Ingests RLVR samples from Hugging Face and verifies each in an isolated sandbox."""
    from saleha.core.training.rlvr_dataset_ingester import RLVRDatasetIngester

    console.print(f"[cyan]Connecting to Hugging Face dataset:[/] [bold]{dataset}[/bold]")
    console.print(f"[cyan]Fetching and sandboxing up to [bold]{limit}[/bold] samples...[/cyan]")

    ingester = RLVRDatasetIngester(dataset_name=dataset)

    def on_progress(current: int, total: int, passed: bool, sample_id: str) -> None:
        status = "[green]VERIFIED PASS[/green]" if passed else "[red]REJECTED[/red]"
        console.print(f"[{current}/{total}] {sample_id[:16]} -> {status}")

    res = ingester.ingest_and_verify(
        limit=limit,
        offset=offset,
        output_filename=output,
        progress_callback=on_progress,
    )

    table = Table(title="RLVR Ingestion & Verification Summary", safe_box=True)
    table.add_column("Metric", style="cyan bold")
    table.add_column("Value", justify="right", style="bold")

    table.add_row("Total Fetched", str(res.total_fetched))
    table.add_row("Verified Passed (Exit 0)", f"[green]{res.verified_passed}[/green]")
    table.add_row("Rejected (Failed Tests)", f"[red]{res.rejected_test_failure}[/red]")
    table.add_row("Rejected (Timeouts)", f"[yellow]{res.rejected_timeout}[/yellow]")
    table.add_row("Rejected (Syntax/Schema)", str(res.rejected_syntax))
    table.add_row("Duration (sec)", f"{res.duration_sec:.2f}s")
    table.add_row("Exported JSONL", res.exported_path)

    console.print(table)


@align_group.command("balance-dataset")
@click.option(
    "--reasoning",
    default=str(Path.home() / ".saleha" / "training" / "saleha_4b_rlvr.jsonl"),
    help="Path to verified reasoning dataset JSONL.",
)
@click.option(
    "--output",
    default=str(Path.home() / ".saleha" / "training" / "saleha_golden_ratio.jsonl"),
    help="Path to save balanced golden ratio dataset JSONL.",
)
@click.option("--target-samples", default=500, type=int, help="Target total samples to curate (default 500).")
def align_balance_dataset_cmd(reasoning: str, output: str, target_samples: int) -> None:
    """Compiles a 70/30 balanced dataset with MinHash LSH deduplication and AST script hygiene."""
    import json

    from saleha.core.training.golden_ratio_mixer import (
        BilingualHygieneAuditor,
        CuratedSFTExample,
        GoldenRatioDatasetMixer,
    )
    from saleha.core.training.rlvr_dataset_ingester import BilingualAnchorDatasetGenerator

    console.print(f"[cyan]Compiling balanced Golden Ratio dataset (target: [bold]{target_samples}[/bold])...[/cyan]")
    console.print(f"Source verified reasoning: [bold]{reasoning}[/bold]")

    reasoning_pool = []
    if os.path.exists(reasoning):
        with open(reasoning, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f):
                line_str = line.strip()
                if line_str:
                    try:
                        row = json.loads(line_str)
                        msgs = row.get("messages", [])
                        if msgs:
                            tok_est = sum(len(m.get("content", "").split()) for m in msgs)
                            reasoning_pool.append(
                                CuratedSFTExample(
                                    sample_id=f"reasoning_{idx}",
                                    pool_type="REASONING_30",
                                    lang_tag="EN",
                                    domain="algorithms",
                                    messages=msgs,
                                    token_estimate=int(tok_est * 1.35),
                                    quality_score=1.0,
                                )
                            )
                    except Exception:
                        pass

    bilingual_pool = []
    anchors = BilingualAnchorDatasetGenerator.get_anchor_samples()
    for idx, a in enumerate(anchors):
        msgs = a.get("messages", [])
        content_all = " ".join(m.get("content", "") for m in msgs)
        lang = BilingualHygieneAuditor.detect_language_tag(content_all)
        tok_est = sum(len(m.get("content", "").split()) for m in msgs)
        bilingual_pool.append(
            CuratedSFTExample(
                sample_id=f"anchor_{idx}",
                pool_type="BILINGUAL_SFT_70",
                lang_tag=lang,
                domain="general",
                messages=msgs,
                token_estimate=int(tok_est * 1.35),
                quality_score=1.0,
            )
        )

    mixer = GoldenRatioDatasetMixer(total_target_samples=target_samples)
    stats = mixer.curate_and_mix(reasoning_pool, bilingual_pool, output)

    table = Table(title="Golden Ratio Dataset Curation Summary", safe_box=True)
    table.add_column("Category", style="cyan bold")
    table.add_column("Count", justify="right", style="bold")
    table.add_row("Total Exported", str(stats["total_exported"]))
    table.add_row("Reasoning CoT (30%)", str(stats["reasoning_cot_count"]))
    table.add_row("Bilingual EN (35%)", str(stats["sft_en_count"]))
    table.add_row("Bilingual Hinglish (20%)", str(stats["sft_hinglish_count"]))
    table.add_row("Bilingual Devanagari (15%)", str(stats["sft_devanagari_count"]))
    console.print(table)
    console.print(f"[bold green]Successfully compiled {stats['total_exported']} balanced samples to:[/] [bold]{output}[/bold]")


@align_group.command("cluster-manifest")
@click.option("--model", default="qwen2.5-coder:14b", help="Base model (e.g. qwen2.5-coder:14b, deepseek-r1:14b, qwen2.5-coder:32b)")
@click.option("--gpus", default=4, type=int, help="Number of GPUs in cloud node")
@click.option("--gpu-type", default="H100", help="GPU hardware type (H100, A100, L40S, RTX4090)")
@click.option("--backend", default="deepspeed_zero3", help="Distributed backend: deepspeed_zero3 or fsdp2")
@click.option("--output-dir", default=str(Path.home() / ".saleha" / "cluster_package"), help="Output directory for manifests")
@click.option("--dataset", default="saleha_golden_ratio.jsonl", help="Dataset filename on node")
@click.option("--name", default="saleha-frontier-14b", help="Output model name")
def align_cluster_manifest_cmd(
    model: str,
    gpus: int,
    gpu_type: str,
    backend: str,
    output_dir: str,
    dataset: str,
    name: str,
) -> None:
    """Generates production DeepSpeed ZeRO-3 / FSDP2 multi-GPU cloud cluster manifests."""
    from saleha.core.training.cluster_trainer import ClusterConfig, ClusterTrainer

    console.print(f"[cyan]Generating Multi-GPU Cloud Cluster Manifests for [bold]{model}[/bold]...[/cyan]")
    console.print(f"GPUs: [bold]{gpus}x {gpu_type}[/bold] | Backend: [bold]{backend}[/bold]")

    cfg = ClusterConfig(
        base_model=model,
        num_gpus=gpus,
        gpu_type=gpu_type,
        distributed_backend=backend,
        dataset_path=dataset,
        output_model_name=name,
    )
    trainer = ClusterTrainer(cfg)
    pkg = trainer.generate_cluster_package(output_dir)

    table = Table(title="Generated Cloud Cluster Manifest Package", safe_box=True)
    table.add_column("Asset", style="cyan bold")
    table.add_column("Location on Disk", style="bold")

    table.add_row("DeepSpeed ZeRO-3 Config", pkg["deepspeed_config"])
    table.add_row("Accelerate Config", pkg["accelerate_config"])
    table.add_row("Node Setup Script", pkg["setup_script"])
    table.add_row("Launch Training Script", pkg["launch_script"])
    table.add_row("Cluster Manifest", pkg["manifest"])

    console.print(table)
    console.print(f"\n[bold green]Ready for cloud node execution! Copy {output_dir} to your remote GPU instance.[/bold green]")



