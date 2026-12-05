"""Auto-extracted from the former monolithic saleha/cli/commands.py.

Imports `cli` to register commands against the same Click group, and `_cmds`
(the package module itself) so any reference to a lazily-imported name (see
_LAZY_IMPORT_MAP in __init__.py) or a shared helper resolves through the
original module -- this keeps mock.patch("saleha.cli.commands.X") working
for tests that patch those names, and preserves the PEP 562 lazy-loading
behavior for whatever this file's commands use.
"""
import os
from typing import Optional

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.command(name='jarvis')
@click.pass_context
def jarvis_cmd(ctx) -> None:
    """Alias for 'saleha voice' assistant mode."""
    # `voice_cmd` moved to voice_vision.py when the monolithic commands.py was
    # split, and this forward was left pointing at a name that no longer
    # exists here -- so every `saleha jarvis` invocation raised NameError.
    # Imported inside the callback to keep the module-import order unchanged.
    from saleha.cli.commands.voice_vision import voice_cmd
    ctx.forward(voice_cmd)

@cli.command(name='cognitive')
@click.argument('path', required=True)
def cognitive_cmd(path: str) -> None:
    """
    4D Cognitive State & Ethics Analysis (Temporal, Spatial, Ethical, Reasoning).
    
    Example: saleha cognitive saleha/core/security_scanner.py
    """
    from saleha.core.cognitive.cognitive_engine import CognitiveEngine
    if not os.path.exists(path):
        console.print(f"[bold red][FAIL] Error: Path '{path}' not found.[/bold red]")
        return
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        code = f.read()
    engine = CognitiveEngine()
    rep = engine.evaluate_code(code, filename=os.path.basename(path))
    console.print(Panel(f'[bold magenta] 4D Cognitive State Report: {path}[/bold magenta]\n[bold green]{rep.summary}[/bold green]', border_style='magenta'))
    table = Table(title='Cognitive Dimensions Breakdown', border_style='magenta')
    table.add_column('Dimension', style='bold')
    table.add_column('Score', style='cyan')
    table.add_column('Rating', style='yellow')
    table.add_column('Key Observation', style='white')
    for d in [rep.temporal, rep.spatial, rep.ethical, rep.reasoning]:
        obs = d.observations[0] if d.observations else 'Optimal'
        table.add_row(d.dimension, f'{d.score}/100', d.rating, obs[:60])
    console.print(table)

@cli.command(name='ledger')
def ledger_cmd() -> None:
    """
    Inspect the Double-Entry Token Economics & ROI Ledger.
    
    Example: saleha ledger
    """
    from saleha.core.telemetry.token_ledger import token_ledger
    summary = token_ledger.get_summary()
    console.print(Panel('[bold green] Saleha Double-Entry Token & Compute ROI Ledger[/bold green]', border_style='green'))
    table = Table(border_style='green')
    table.add_column('Metric', style='bold white')
    table.add_column('Value', style='bold cyan')
    table.add_row('Total Transactions', str(summary['total_transactions']))
    table.add_row('Total Tokens Consumed', f"{summary['total_tokens_consumed']:,}")
    table.add_row('Total Tokens Saved (Memory Credits)', f"{summary['total_tokens_saved']:,}")
    table.add_row('Estimated API Spend', f"${summary['estimated_spend_usd']}")
    table.add_row('Estimated Value Saved', f"${summary['estimated_savings_usd']}")
    table.add_row('Net Token ROI', f"{summary['token_roi_percent']}%")
    console.print(table)

@cli.command(name='optimize-prompts')
@click.option('--role', default='CoderAgent', help='Agent role to optimize')
def optimize_prompts_cmd(role: str) -> None:
    """
    Auto-Curriculum & Prompt Self-Optimizer (DSPy/OPRO style).
    
    Example: saleha optimize-prompts --role CoderAgent
    """
    from saleha.core.training.prompt_optimizer import prompt_optimizer, recent_real_errors
    console.print(Panel(f'[bold magenta] Saleha Auto-Curriculum Prompt Optimizer: {role}[/bold magenta]', border_style='magenta'))
    # This used to pass a hardcoded failure list -- literally
    # ['IndexError in test suite'] -- so it "self-optimized" against an error
    # that had never happened, while real failures sat unused in TaskHistory.
    errors = recent_real_errors()
    if not errors:
        console.print('[yellow]No recorded failures to learn from yet.[/] '
                      'Run some tasks first; this optimizer only learns from '
                      'real errors, and inventing one would teach it nothing.')
        return
    rec = prompt_optimizer.optimize_prompt(role, 'You are a senior AI software engineer.', errors)
    console.print(f'[dim]Learned from {rec.errors_seen} real failure(s) in task history.[/dim]')
    console.print(f'[bold green]Optimized Prompt Iteration #{rec.iteration}:[/bold green]\n{rec.optimized_prompt}')
    if rec.unmatched_errors:
        console.print(f'[yellow]{len(rec.unmatched_errors)} failure(s) had no matching rule '
                      f'and were NOT learned from:[/]')
        for err in rec.unmatched_errors[:5]:
            console.print(f' [dim]- {err[:100]}[/dim]')

@cli.command(name='design-model')
@click.argument('name', default='SalehaTransformer')
@click.option('--d-model', 'd_model', default=512, show_default=True, help='Hidden dimension')
@click.option('--layers', 'n_layers', default=6, show_default=True, help='Number of transformer blocks')
@click.option('--heads', 'n_heads', default=8, show_default=True, help='Number of attention heads')
@click.option('--vocab', 'vocab_size', default=32000, show_default=True, help='Vocabulary size')
@click.option('--seq-len', 'max_seq_len', default=2048, show_default=True, help='Max sequence length')
@click.option('--show-code', is_flag=True, help='Also print the generated PyTorch module')
def design_model_cmd(name: str, d_model: int, n_layers: int, n_heads: int,
                     vocab_size: int, max_seq_len: int, show_code: bool) -> None:
    """
    Synthesize a PyTorch Transformer architecture and report its real
    parameter count, FP16 size, per-token FLOPs and inference VRAM.

    The metrics are computed from the dimensions you pass, not templated:
      saleha design-model Small --d-model 256 --layers 4
      saleha design-model Large --d-model 4096 --layers 32 --heads 32
    """
    from saleha.core.research.neural_designer import (
        InvalidArchitectureError,
        NeuralArchitectureSpec,
        neural_designer,
    )
    spec = NeuralArchitectureSpec(
        model_name=name,
        d_model=d_model,
        n_heads=n_heads,
        n_layers=n_layers,
        vocab_size=vocab_size,
        max_seq_len=max_seq_len,
    )
    # The divisibility check used to live here alone, so anything else calling
    # the designer got no validation at all -- and zero/negative dimensions
    # were unchecked even here (d_model=-512 reported -24,381,440 parameters).
    # The engine validates now; report whatever it rejects.
    try:
        rep = neural_designer.design_transformer(spec)
    except InvalidArchitectureError as exc:
        console.print(f'[red]{exc}[/red]')
        raise SystemExit(1) from None
    body = (
        f'{rep.summary}\n'
        f'Parameters      : {rep.total_parameters:,}\n'
        f'Size (FP16)     : {rep.param_size_mb} MB\n'
        f'FLOPs / token   : {rep.estimated_flops_per_token:,}\n'
        f'VRAM (inference): {rep.estimated_vram_fp16_mb} MB'
    )
    console.print(Panel(f'[bold cyan]Neural Architecture Designer: {name}[/bold cyan]\n{body}', border_style='cyan'))
    if show_code:
        console.print(Panel(rep.pytorch_code, title='[bold cyan]Generated PyTorch module[/]', border_style='cyan'))

@cli.command(name='generate-app')
@click.argument('name', default='SalehaApp')
@click.option('--desc', default='Dynamic HTMX Application', help='App description')
@click.option('--out', default='apps/generated_app', help='Output directory')
def generate_app_cmd(name: str, desc: str, out: str) -> None:
    """
    Synthesize Zero-JS HTMX + Python dynamic web application.
    
    Example: saleha generate-app MyDashboard
    """
    from saleha.core.project.htmx_generator import htmx_generator
    pkg = htmx_generator.generate_app(app_name=name, description=desc)
    htmx_generator.write_to_disk(out, pkg)
    console.print(f"[bold green][OK] HTMX App '{name}' generated in '{out}'![/bold green]")

@cli.command(name='quantum-sim')
@click.option('--gates', default='H,X,H', help='Comma-separated quantum gates (e.g. H,X,H)')
def quantum_sim_cmd(gates: str) -> None:
    """
    Simulate a single-qubit circuit: apply gates to |0>, measure under the
    Born rule, report the outcome distribution and entropy.

    Supports H, X, Y, Z, S, T, I. Two-qubit gates (CNOT, CZ, SWAP) cannot run
    on one qubit and are reported as not applied rather than skipped.

    Example: saleha quantum-sim --gates H,X,H
    """
    from saleha.core.research.quantum_compiler import quantum_compiler
    gate_list = [g.strip() for g in gates.split(',') if g.strip()]
    res = quantum_compiler.simulate_circuit(gate_list)
    colour = 'magenta' if res.all_gates_applied else 'yellow'
    console.print(Panel(f'[bold {colour}]Single-qubit circuit simulation[/bold {colour}]\n{res.summary}',
                        border_style=colour))
    for r in res.rejected_gates:
        console.print(f' [yellow]not applied:[/] {r}')

@cli.command(name='search-code')
@click.argument('query', required=True)
@click.option('--path', default='saleha', help='Path to search (default: saleha)')
def search_code_cmd(query: str, path: str) -> None:
    """
    Sub-millisecond Zero-Latency Local Code Search.
    
    Example: saleha search-code "solve_issue"
    """
    from saleha.core.rag.fast_search import fast_search_engine
    fast_search_engine.index_directory(path)
    matches = fast_search_engine.search(query, limit=10)
    console.print(Panel(f"[bold cyan] Fast Code Search for '{query}' ({len(matches)} matches)[/bold cyan]", border_style='cyan'))
    for m in matches:
        console.print(f'- [bold white]{m.file_path}:{m.line_number}[/bold white] ([italic yellow]{m.symbol_type}[/italic yellow]): `{m.snippet}`')

@cli.command(name='causal-eval')
@click.option('--target', default='latency_ms', help='Target outcome metric (e.g. latency_ms, defect_rate, throughput_rps)')
def causal_eval_cmd(target: str) -> None:
    """
    Query a small structural causal model of software-engineering variables.

    The graph is hand-written (six variables, hand-assigned edge weights) and
    is NOT derived from your codebase. This evaluates that fixed graph.

    Example: saleha causal-eval --target latency_ms
    """
    from saleha.core.cognitive.causal_world_model import causal_world_model
    rep = causal_world_model.simulate_l2_intervention({'use_async_io': True, 'has_memory_cache': True}, target)
    console.print(Panel(f'[bold cyan]Causal model ({rep.inquiry_level})[/bold cyan]\n{rep.reasoning}',
                        border_style='cyan'))
    console.print(f' [dim]association-only answer: {rep.association_outcome} | '
                  f'differs after graph surgery: {rep.differs_from_association}[/]')
    console.print(' [dim]- The graph is hand-written, not learned from this '
                  'codebase; edge weights are judgement calls.[/]')

@cli.command(name='explain-code')
@click.argument('path', required=True)
def explain_code_cmd(path: str) -> None:
    """
    Explain the structure of a Python file: error handling, type contracts,
    control flow, resource management, and per-function complexity.

    This is an AST-based structural analysis of the source. It does not
    inspect any model's internals -- no activations, no saliency.

    Example: saleha explain-code saleha/core/security_scanner.py
    """
    from saleha.core.research.mech_interp import code_structure_engine
    if not os.path.exists(path):
        console.print(f"[bold red][FAIL] Error: Path '{path}' not found.[/bold red]")
        return
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        code = f.read()
    rep = code_structure_engine.explain_code(code, filename=os.path.basename(path))

    if not rep.parsed:
        console.print(Panel(
            f'[bold yellow][WARN] Could not parse {path}[/bold yellow]\n{rep.summary}',
            border_style='yellow'))
        return

    console.print(Panel(f'[bold cyan] Code structure: {path}[/bold cyan]\n{rep.summary}',
                        border_style='cyan'))

    if rep.functions:
        table = Table(title='Functions by branching complexity', show_lines=False)
        table.add_column('Function', style='cyan')
        table.add_column('Line', justify='right')
        table.add_column('Cx', justify='right')
        table.add_column('Args', justify='right')
        table.add_column('Doc', justify='center')
        table.add_column('Typed', justify='center')
        for fn in sorted(rep.functions, key=lambda f: f.complexity, reverse=True)[:15]:
            # Cyclomatic complexity over 10 is the usual "worth a look" line.
            style = 'red' if fn.complexity > 10 else ''
            table.add_row(
                f'{"async " if fn.is_async else ""}{fn.qualname}',
                str(fn.line_number), str(fn.complexity), str(fn.arg_count),
                '[OK]' if fn.has_docstring else '·',
                '[OK]' if fn.is_annotated else '·',
                style=style)
        console.print(table)

    bare = [a for a in rep.attributions if 'Bare `except:`' in a.rationale]
    if bare:
        console.print(f'[yellow][WARN] {len(bare)} bare except clause(s): '
                      f'lines {", ".join(str(a.line_number) for a in bare[:10])}[/]')


@cli.group(name='planetary')
def planetary_group() -> None:
    """Planetary-Scale & Astrodynamics Intelligence Engine."""
    pass


@planetary_group.command(name='orbit')
@click.option('--body', default='earth', help='Planetary body (earth, mars, moon, jupiter, sun)')
@click.option('--alt', default=400.0, type=float, help='Orbital altitude in km')
@click.option('--ecc', default=0.0, type=float, help='Orbital eccentricity (0.0 to 1.0)')
def planetary_orbit_cmd(body: str, alt: float, ecc: float) -> None:
    """
    Compute Keplerian orbital mechanics and trajectory stability.

    Example: saleha planetary orbit --body earth --alt 408
    """
    from saleha.core.research.planetary_engine import planetary_engine

    try:
        orbit = planetary_engine.compute_keplerian_orbit(body_name=body, altitude_km=alt, eccentricity=ecc)
    except Exception as exc:
        console.print(f"[bold red]Orbit calculation error:[/] {exc}")
        return

    table = Table(title=f"Keplerian Orbit Solution: {orbit.body}", border_style="cyan")
    table.add_column("Parameter", style="bold")
    table.add_column("Value", style="cyan")
    table.add_row("Altitude", f"{orbit.altitude_km:,.1f} km")
    table.add_row("Semi-Major Axis", f"{orbit.semi_major_axis_km:,.2f} km")
    table.add_row("Eccentricity", f"{orbit.eccentricity:.4f}")
    table.add_row("Orbital Period", f"{orbit.period_minutes:,.2f} min ({orbit.period_minutes / 60.0:.2f} hrs)")
    table.add_row("Orbital Velocity", f"{orbit.velocity_km_s:,.3f} km/s ({orbit.velocity_km_s * 3600:,.1f} km/h)")
    table.add_row("Escape Velocity", f"{orbit.escape_velocity_km_s:,.3f} km/s")
    table.add_row("Perigee Altitude", f"{orbit.perigee_altitude_km:,.1f} km")
    table.add_row("Apogee Altitude", f"{orbit.apogee_altitude_km:,.1f} km")
    table.add_row("Stability Status", "[green]STABLE CLOSED ORBIT[/]" if orbit.is_stable else "[red]DECAYING / UNSTABLE[/]")

    console.print(table)
    if orbit.notes:
        for note in orbit.notes:
            console.print(f"[yellow]Notice:[/] {note}")


@planetary_group.command(name='route')
@click.option('--body', default='earth', help='Planetary body')
@click.option('--lat1', type=float, required=True, help='Origin latitude in degrees')
@click.option('--lon1', type=float, required=True, help='Origin longitude in degrees')
@click.option('--lat2', type=float, required=True, help='Destination latitude in degrees')
@click.option('--lon2', type=float, required=True, help='Destination longitude in degrees')
def planetary_route_cmd(body: str, lat1: float, lon1: float, lat2: float, lon2: float) -> None:
    """
    Compute great-circle geodesic navigation path between two coordinates.

    Example: saleha planetary route --lat1 51.5074 --lon1 -0.1278 --lat2 40.7128 --lon2 -74.0060
    """
    from saleha.core.research.planetary_engine import planetary_engine

    try:
        route = planetary_engine.compute_great_circle_route(lat1, lon1, lat2, lon2, body_name=body)
    except Exception as exc:
        console.print(f"[bold red]Geodesic routing error:[/] {exc}")
        return

    table = Table(title=f"Geodesic Great-Circle Route: {route.body}", border_style="magenta")
    table.add_column("Property", style="bold")
    table.add_column("Value", style="cyan")
    table.add_row("Origin", f"({lat1:.4f}, {lon1:.4f})")
    table.add_row("Destination", f"({lat2:.4f}, {lon2:.4f})")
    table.add_row("Surface Distance", f"{route.surface_distance_km:,.2f} km")
    table.add_row("Initial Bearing", f"{route.initial_bearing_deg:.2f} deg")

    console.print(table)


@planetary_group.command(name='body')
@click.argument('name', default='all', required=False)
def planetary_body_cmd(name: str) -> None:
    """
    Inspect planetary constants and physical parameters.

    Example: saleha planetary body earth
    """
    from saleha.core.research.planetary_engine import PLANETARY_BODIES, planetary_engine

    if name.lower() == 'all':
        table = Table(title="Planetary Body Catalog", border_style="blue")
        table.add_column("Body", style="bold")
        table.add_column("Radius (km)", justify="right")
        table.add_column("Mass (kg)", justify="right")
        table.add_column("Mu (m3/s2)", justify="right")
        table.add_column("Rotation (hrs)", justify="right")
        for b in PLANETARY_BODIES.values():
            table.add_row(
                b.name,
                f"{b.radius_km:,.1f}",
                f"{b.mass_kg:.3e}",
                f"{b.mu_m3_s2:.3e}",
                f"{b.sidereal_rotation_hours:,.2f}",
            )
        console.print(table)
    else:
        try:
            b = planetary_engine.get_body(name)
        except Exception as exc:
            console.print(f"[bold red]Unknown body:[/] {exc}")
            return
        table = Table(title=f"Planetary Characteristics: {b.name}", border_style="blue")
        table.add_column("Property", style="bold")
        table.add_column("Value", style="cyan")
        table.add_row("Radius", f"{b.radius_km:,.1f} km")
        table.add_row("Mass", f"{b.mass_kg:.4e} kg")
        table.add_row("Standard Gravitational Parameter", f"{b.mu_m3_s2:.4e} m^3/s^2")
        table.add_row("Sidereal Rotation Period", f"{b.sidereal_rotation_hours:,.2f} hours")
        console.print(table)


@cli.command(name='deep-research')
@click.argument('topic')
@click.option('--external/--no-external', default=True, help='Include external NotebookLM and web research')
@click.option('--output', '-o', help='Optional path to save Markdown dossier')
def deep_research_cmd(topic: str, external: bool, output: Optional[str]) -> None:
    """
    Autonomous Deep Research & Scientific Grounding Dossier.

    Example: saleha deep-research "State space models and active inference"
    """
    from saleha.core.research.deep_research_engine import deep_research_engine

    console.print(Panel(f"[bold cyan]Saleha Autonomous Deep Research: {topic}[/bold cyan]", border_style="cyan"))
    report = deep_research_engine.conduct_deep_research(topic, include_external=external)
    table = Table(title="Deep Research Summary", border_style="cyan")
    table.add_column("Metric", style="bold")
    table.add_column("Value", style="cyan")
    table.add_row("Duration", f"{report.duration_seconds}s")
    table.add_row("Hypotheses Decomposed", str(len(report.hypotheses)))
    table.add_row("Grounded AST Definitions", str(report.verified_claim_count))
    table.add_row("External Grounded Sources", str(len(report.external_evidence)))
    table.add_row("Ungrounded Claims", str(report.ungrounded_evidence_count))
    console.print(table)
    if output:
        with open(output, "w", encoding="utf-8") as f:
            f.write(report.synthesis_markdown)
        console.print(f"[bold green]Report saved to: {output}[/bold green]")
    else:
        preview = report.synthesis_markdown[:1200] + ("\n..." if len(report.synthesis_markdown) > 1200 else "")
        console.print(Panel(preview, title="Synthesis Dossier Preview", border_style="cyan"))


@cli.command(name='active-infer')
@click.argument('file_path')
@click.option('--test-cmd', help='Optional test command to evaluate physical execution')
def active_infer_cmd(file_path: str, test_cmd: Optional[str]) -> None:
    """
    Karl Friston's Active Inference Free Energy Minimization Loop.

    Example: saleha active-infer path/to/module.py --test-cmd "pytest tests/"
    """
    from pathlib import Path

    from saleha.core.cognitive.active_inference_controller import ActiveInferenceController

    p = Path(file_path)
    if not p.exists():
        console.print(f"[bold red]File not found: {file_path}[/bold red]")
        return
    controller = ActiveInferenceController()
    console.print(Panel(f"[bold magenta]Active Inference Controller: {file_path}[/bold magenta]", border_style="magenta"))
    res = controller.run_cycle(p, test_command=test_cmd)
    table = Table(title="Active Inference Cycle Result", border_style="magenta")
    table.add_column("Property", style="bold")
    table.add_column("Value", style="cyan")
    table.add_row("Status", str(res.get("status")))
    table.add_row("Converged", str(res.get("converged")))
    table.add_row("Iterations", str(res.get("iterations", len(res.get("history", [])))))
    table.add_row("Initial Free Energy", f"{res.get('initial_free_energy', 0.0):.2f}")
    table.add_row("Final Free Energy", f"{res.get('final_free_energy', 0.0):.2f}")
    console.print(table)

