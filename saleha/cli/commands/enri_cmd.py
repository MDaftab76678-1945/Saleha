"""`saleha enri`: Event-Native Recursive Intelligence CLI."""

from __future__ import annotations

import json
from pathlib import Path

import click
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group(name="enri")
def enri_group() -> None:
    """ENRI Core v0.1: event-native simulation, benchmarks, and multi-capability dispatch."""


@enri_group.command(name="bench")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable benchmark output.")
def enri_bench(as_json: bool) -> None:
    """Run falsifiable ENRI benchmarks (E1, E2, E5, E6/E7, E8, E9, E10)."""
    from saleha.core.enri.experiments import run_all_experiments

    results = run_all_experiments()
    if as_json:
        payload = [
            {
                "id": r.experiment_id,
                "title": r.title,
                "baseline": r.baseline_metric,
                "enri": r.enri_metric,
                "enri_outperforms": r.enri_outperforms,
                "details": r.details,
            }
            for r in results
        ]
        click.echo(json.dumps(payload, indent=2))
        return

    table = Table(title="ENRI Falsifiable Benchmarks")
    table.add_column("ID")
    table.add_column("Experiment")
    table.add_column("Baseline", justify="right")
    table.add_column("ENRI", justify="right")
    table.add_column("Outperforms")
    for r in results:
        table.add_row(
            r.experiment_id,
            r.title,
            str(r.baseline_metric),
            str(r.enri_metric),
            "[green]YES[/]" if r.enri_outperforms else "[red]NO[/]",
        )
    console.print(table)


@enri_group.command(name="dispatch")
@click.argument("goal")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable dispatch output.")
def enri_dispatch(goal: str, as_json: bool) -> None:
    """Classify and dispatch any goal through ENRI's multi-capability substrate."""
    from saleha.core.enri.cognitive_dispatcher import ENRICognitiveDispatcher

    dispatcher = ENRICognitiveDispatcher()
    outcome = dispatcher.dispatch(goal)
    payload = {
        "capability": outcome.capability,
        "resource_tier": outcome.resource_tier,
        "event_id": outcome.step_report.step.event.event_id,
        "compute_used": outcome.step_report.step.compute_used,
        "recommendations": list(outcome.recommendations),
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(
        f"[cyan]{outcome.capability}[/] | tier=[green]{outcome.resource_tier}[/] "
        f"| event={outcome.step_report.step.event.event_id}"
    )


@enri_group.command(name="status")
def enri_status() -> None:
    """Show ENRI Core v0.1 genesis genome and active capabilities."""
    from saleha.core.enri import default_enri_genome

    genome = default_enri_genome()
    console.print(f"ENRI Core v0.1 | genome={genome.version_hash}")
    console.print(f"Modules: {', '.join(genome.modules)}")
    console.print(f"Capabilities: {', '.join(genome.capabilities)}")


@enri_group.command(name="distill")
@click.option("--out", "out_path", default=".saleha/enri_distill.jsonl", help="Output JSONL path.")
@click.option("--hdc-path", default="", help="Optional HDC memory JSON path.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def enri_distill(out_path: str, hdc_path: str, as_json: bool) -> None:
    """Export physically verified HDC trajectories to LoRA-ready JSONL."""
    from saleha.core.enri import default_enri_genome, export_verified_trajectories
    from saleha.core.memory.hdc_memory import HDCMemoryStore

    hdc = HDCMemoryStore(storage_path=Path(hdc_path)) if hdc_path else HDCMemoryStore()
    report = export_verified_trajectories(
        hdc=hdc,
        output_path=Path(out_path),
        genome_hash=default_enri_genome().version_hash,
    )
    payload = {
        "output_path": str(report.output_path),
        "exported_count": report.exported_count,
        "skipped_duplicates": report.skipped_duplicates,
        "weights_updated": report.weights_updated,
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(
        f"Exported {report.exported_count} verified trajectories to {report.output_path} "
        f"(weights_updated={report.weights_updated})."
    )


@enri_group.command(name="evolve-code")
@click.argument("target_file")
@click.option("--candidate-file", required=True, help="Path to candidate Python source.")
@click.option("--workspace", default=".", help="Workspace root for isolated sandbox copy.")
@click.option("--test-cmd", default="{python} -m pytest -q", help="Verification command.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def enri_evolve_code(
    target_file: str,
    candidate_file: str,
    workspace: str,
    test_cmd: str,
    as_json: bool,
) -> None:
    """Verify a candidate Python rewrite in an isolated sandbox before applying."""
    import shlex

    from saleha.core.enri import verify_and_apply_module_rewrite

    cand_src = Path(candidate_file).read_text(encoding="utf-8")
    res = verify_and_apply_module_rewrite(
        target_file=Path(target_file),
        candidate_source=cand_src,
        workspace_root=Path(workspace),
        test_command=shlex.split(test_cmd),
    )
    payload = {
        "applied": res.applied,
        "did_run": res.did_run,
        "exit_code": res.exit_code,
        "reason": res.reason,
        "before_sha256": res.before_sha256,
        "after_sha256": res.after_sha256,
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(f"applied={res.applied} | reason={res.reason}")


@enri_group.command(name="research")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def enri_research(as_json: bool) -> None:
    """Probe and list all Saleha research engines wired into ENRI."""
    from saleha.core.enri import ENRIResearchRegistry

    results = ENRIResearchRegistry().probe_all()
    if as_json:
        click.echo(
            json.dumps(
                [
                    {
                        "key": r.key,
                        "domain": r.domain,
                        "class_name": r.class_name,
                        "loaded": r.loaded,
                        "error": r.error,
                    }
                    for r in results
                ],
                indent=2,
            )
        )
        return

    table = Table(title="ENRI Research Engine Registry")
    table.add_column("Key")
    table.add_column("Domain")
    table.add_column("Class")
    table.add_column("Loaded")
    for r in results:
        table.add_row(
            r.key,
            r.domain,
            r.class_name,
            "[green]YES[/]" if r.loaded else f"[red]NO ({r.error})[/]",
        )
    console.print(table)


@enri_group.command(name="omni")
@click.option(
    "--protein",
    default="MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
    help="Amino-acid sequence.",
)
@click.option("--ik-x", default=1.2, type=float, help="2-DOF target X.")
@click.option("--ik-y", default=0.9, type=float, help="2-DOF target Y.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def enri_omni(protein: str, ik_x: float, ik_y: float, as_json: bool) -> None:
    """Run local ENRI Omni Studio scientific & multimodal diagnostics."""
    from dataclasses import asdict

    from saleha.core.enri import SalehaOmniStudio

    studio = SalehaOmniStudio()
    prof = studio.analyze_protein_sequence(protein)
    ik = studio.solve_robotics_2dof_ik(ik_x, ik_y)
    wx = studio.estimate_weather_physics(temp_c=22.0, humidity_pct=65.0, wind_kmh=12.0)
    payload = {
        "vision_model": studio.detect_local_vision_model(),
        "protein": asdict(prof),
        "robotics_ik": asdict(ik),
        "weather_physics": asdict(wx),
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(
        f"Protein len={prof.length} MW={prof.molecular_weight_da}Da | "
        f"IK reachable={ik.reachable} err={ik.end_effector_error} | "
        f"Dewpoint={wx.dewpoint_c}C"
    )


@enri_group.command(name="discover")
@click.option("--budget", default=160.0, type=float, help="Compute budget ceiling.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def enri_discover(budget: float, as_json: bool) -> None:
    """Run Zero-LLM Procedure Discovery comparing Model A, B, and C Co-Evolution."""
    from dataclasses import asdict

    from saleha.core.enri.procedure_discovery import compare_evolution_models

    a, b, c = compare_evolution_models(budget_units=budget)
    payload = {"model_a": asdict(a), "model_b": asdict(b), "model_c": asdict(c)}
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    for m in (a, b, c):
        console.print(
            f"[bold]{m.model_name}[/]: solved={m.tasks_solved}/{m.total_tasks} "
            f"heldout={m.heldout_accuracy:.2f} safety_viol={m.safety_violations} "
            f"budget_viol={m.budget_violations} rollbacks={m.rollbacks}"
        )


@enri_group.command(name="identity")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def enri_identity(as_json: bool) -> None:
    """Run 4-timescale loop & verify Computational Identity Invariants."""
    from dataclasses import asdict

    from saleha.core.enri.timescale_identity import MultiTimescaleLoop

    loop = MultiTimescaleLoop()
    loop.process_event(
        subject="runtime",
        action="transient_glitch",
        context={"predicted": 0, "observed": 1},
    )
    loop.process_event(
        subject="runtime",
        action="recovery",
        context={"predicted": 0, "observed": 0},
    )
    rep = None
    for idx in range(3):
        rep = loop.process_event(
            subject="runtime",
            action=f"sustained_deficit_{idx}",
            context={"predicted": 0, "observed": 1},
        )
    payload = asdict(rep) if rep else {}
    if as_json:
        click.echo(json.dumps(payload, indent=2, default=str))
        return
    console.print(
        f"Timescale={payload.get('timescale_reached')} | "
        f"Accepted={payload.get('evolution_accepted')} | "
        f"BlockedViolations={payload.get('identity_violations')}"
    )


@enri_group.command(name="sleep-replay")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def enri_sleep_replay(as_json: bool) -> None:
    """Run MCCL offline sleep consolidation across cross-domain episodes."""
    from dataclasses import asdict

    from saleha.core.memory.sleep_replay import ReplayEpisode, SleepReplayConsolidator

    episodes = [
        ReplayEpisode(
            episode_id="ep_py",
            domain="python",
            model_id="qwen2.5-coder:3b",
            kind="heuristic",
            rule_or_trace="Verify patched AST in isolated tempdir before mutating workspace",
            verified_passed=True,
            confidence=0.95,
            transfers_cross_domain=True,
        ),
        ReplayEpisode(
            episode_id="ep_noise",
            domain="rust",
            model_id="qwen3.5:4b",
            kind="raw_trace",
            rule_or_trace="transient stdout stack noise",
            verified_passed=True,
            confidence=0.85,
            transfers_cross_domain=False,
        ),
    ]
    report = SleepReplayConsolidator().consolidate(episodes)
    payload = asdict(report)
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(
        f"Promoted={report.promoted_heuristics} Quarantined={report.quarantined_traces} "
        f"TransferRate={report.cross_domain_transfer_rate} "
        f"NegTransfer={report.negative_transfer_rate}"
    )
