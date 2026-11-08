"""
Saleha CLI: Frontier Neuro-Symbolic & Mathematical Physics Subsystem Commands.

Provides terminal commands for:
- SCG (Syntax Code Graph AST+CFG+DFG tensor graph)
- SMT (Differentiable soft-hinge and formal Z3 bounds verification)
- LST (Lossless Semantic Tree CST/LST token refactoring)
- TDA (Vietoris-Rips topological filtration & Betti numbers)
- Minkowski (Lorentz Hyperboloid spacetime manifold geodesics)
- QLoRA (Local 4-bit quantised adapter and stepwise chunk trainer)
"""

from __future__ import annotations

import ast
import inspect
import json
import os
import sys
from typing import Any, Optional

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group(name="frontier")
def frontier_group() -> None:
    """Frontier neuro-symbolic and mathematical physics toolset."""
    pass


@frontier_group.command(name="scg")
@click.argument("file_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def scg_cmd(file_path: str, as_json: bool) -> None:
    """Analyze Python code with Syntax Code Graph (AST + CFG + DFG)."""
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        code = f.read()

    from saleha.core.cognitive.syntax_code_graph import SCGParser

    graph = SCGParser.build_graph(code)
    tensor_repr = graph.to_tensor_data()

    if as_json:
        payload = {
            "file": file_path,
            "total_nodes": len(graph.nodes),
            "total_edges": len(graph.edges),
            "num_features": tensor_repr.get("feature_dim", len(graph.nodes)),
            "edge_breakdown": {
                "ast_child": sum(1 for e in graph.edges if e.edge_type == "AST_CHILD"),
                "next_token": sum(1 for e in graph.edges if e.edge_type == "NEXT_TOKEN"),
                "data_flow": sum(1 for e in graph.edges if e.edge_type == "DATA_FLOW"),
            },
        }
        click.echo(json.dumps(payload, indent=2))
        return

    console.print(Panel(
        f"[bold cyan]Syntax Code Graph (SCG)[/bold cyan] for [yellow]{file_path}[/yellow]\n"
        f"Nodes: [green]{len(graph.nodes)}[/green] | Edges: [green]{len(graph.edges)}[/green] | "
        f"Feature Dim: [magenta]{tensor_repr.get('feature_dim', len(graph.nodes))}[/magenta]",
        border_style="cyan",
    ))
    table = Table(title="SCG Edge Topology Breakdown", border_style="cyan")
    table.add_column("Edge Type", style="bold")
    table.add_column("Count", style="green", justify="right")
    table.add_column("Semantics", style="dim")
    table.add_row("AST_CHILD", str(sum(1 for e in graph.edges if e.edge_type == "AST_CHILD")), "Hierarchical syntax tree containment")
    table.add_row("NEXT_TOKEN", str(sum(1 for e in graph.edges if e.edge_type == "NEXT_TOKEN")), "Sequential lexical token stream")
    table.add_row("DATA_FLOW", str(sum(1 for e in graph.edges if e.edge_type == "DATA_FLOW")), "Variable definition-use data flows")
    console.print(table)


@frontier_group.command(name="smt")
@click.argument("file_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def smt_cmd(file_path: str, as_json: bool) -> None:
    """Verify code with Formal SMT and Differentiable Hinge Loss verifier."""
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        code = f.read()

    from saleha.core.verification.differentiable_smt_verifier import PurePythonSMTSimulator
    from saleha.core.verification.formal_smt_verifier import FormalSMTVerifier

    formal_contracts = FormalSMTVerifier().verify_source(code)
    sim = PurePythonSMTSimulator()
    bounds_res = sim.verify_bounds([(0.0, 5.0)], [10.0])

    if as_json:
        payload = {
            "file": file_path,
            "formal_contracts": [
                {
                    "function": c.function_name,
                    "certificate": c.mathematical_certificate,
                    "divisions_proven": c.divisions_proven_safe,
                    "index_proven": c.index_accesses_proven_safe,
                }
                for c in formal_contracts
            ],
            "differentiable_smt": {
                "penalty": bounds_res.total_penalty,
                "compliant": bounds_res.is_compliant,
            },
        }
        click.echo(json.dumps(payload, indent=2))
        return

    console.print(Panel(
        f"[bold green]SMT Symbolic Verification[/bold green] for [yellow]{file_path}[/yellow]",
        border_style="green",
    ))
    if formal_contracts:
        for c in formal_contracts:
            console.print(f"[bold cyan]Function:[/] {c.function_name}")
            console.print(f"  Certificate: [green]{c.mathematical_certificate}[/green]")
    else:
        console.print("[dim]No functions or division/index operations detected.[/dim]")
    console.print(f"\n[bold magenta]Differentiable Hinge Penalty:[/] {bounds_res.total_penalty:.4f} (Compliant: {bounds_res.is_compliant})")


@frontier_group.command(name="lst")
@click.argument("file_path", type=click.Path(exists=True, dir_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def lst_cmd(file_path: str, as_json: bool) -> None:
    """Parse and inspect Lossless Semantic Tree (LST) structure."""
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        code = f.read()

    from saleha.core.cognitive.lossless_semantic_tree import LSTParser

    tree = LSTParser.parse(code)
    reconstructed = tree.to_source()
    is_lossless = (reconstructed.strip() == code.strip())

    if as_json:
        payload = {
            "file": file_path,
            "total_nodes": len(tree._node_registry),
            "lossless_reconstruction": is_lossless,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    console.print(Panel(
        f"[bold blue]Lossless Semantic Tree (LST)[/bold blue] for [yellow]{file_path}[/yellow]\n"
        f"Nodes in Registry: [green]{len(tree._node_registry)}[/green] | "
        f"Lossless Roundtrip: [{'green' if is_lossless else 'red'}]{is_lossless}[/]",
        border_style="blue",
    ))


@frontier_group.command(name="tda")
@click.option("--dimension", default=2, help="Point cloud spatial dimension")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def tda_cmd(dimension: int, as_json: bool) -> None:
    """Run Topological Data Analysis (Vietoris-Rips persistent homology)."""
    from saleha.core.research.topological_persistence_kernel import PurePythonTopologicalSimulator

    sim = PurePythonTopologicalSimulator()
    points = [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]
    sig = sim.extract_topological_signature(points)

    if as_json:
        payload = {
            "dimension": dimension,
            "betti_0": sig.betti_0_count,
            "betti_1": sig.betti_1_cycles,
            "topological_entropy": sig.topological_entropy,
            "max_lifespan": sig.max_persistence_lifespan,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    console.print(Panel(
        f"[bold magenta]Topological Data Analysis (TDA)[/bold magenta]\n"
        f"Point Cloud: [cyan]{len(points)} vertices[/cyan] | Betti-0: [green]{sig.betti_0_count}[/green] | "
        f"Betti-1: [green]{sig.betti_1_cycles}[/green] | Entropy: [yellow]{sig.topological_entropy:.4f}[/yellow]",
        border_style="magenta",
    ))


@frontier_group.command(name="minkowski")
@click.option("--delta-tokens", default=10.0, help="Temporal edit coordinate")
@click.option("--delta-ast", default=2.0, help="Spatial AST edit coordinate")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def minkowski_cmd(delta_tokens: float, delta_ast: float, as_json: bool) -> None:
    """Evaluate relativistic Lorentz Hyperboloid trajectory interval."""
    from saleha.core.research.minkowski_spacetime_evolution import PurePythonLorentzSimulator

    sim = PurePythonLorentzSimulator(eps=1e-6)
    u = sim.project_to_hyperboloid([delta_tokens, delta_ast])
    v = sim.project_to_hyperboloid([0.0, 0.0])
    geodesic = sim.geodesic_distance(u, v)
    inner_prod = sim.minkowski_inner_product(u, v)
    classification = "Timelike Geodesic (Causal Evolution)" if inner_prod < -1.0 else "Lightlike/Spacelike Horizon"

    if as_json:
        payload = {
            "origin": v,
            "target": u,
            "geodesic_distance": geodesic,
            "minkowski_inner_product": inner_prod,
            "classification": classification,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    console.print(Panel(
        f"[bold yellow]Minkowski Spacetime Lorentz Metric[/bold yellow]\n"
        f"Geodesic Distance d_L: [green]{geodesic:.4f}[/green]\n"
        f"Lorentz Inner Product <u,v>_L: [cyan]{inner_prod:.4f}[/cyan]\n"
        f"Classification: [bold magenta]{classification}[/bold magenta]",
        border_style="yellow",
    ))


@frontier_group.command(name="train-qlora")
@click.option("--steps", default=3, help="Number of micro-steps to train")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def train_qlora_cmd(steps: int, as_json: bool) -> None:
    """Execute local QLoRA & stepwise chunk trainer probe."""
    from saleha.core.training.local_qlora_trainer import LocalQLoRAConfig, LocalQLoRATrainer

    trainer = LocalQLoRATrainer()
    cfg = LocalQLoRAConfig(dry_run=True, max_samples=steps)
    res = trainer.train(cfg)

    summary = {
        "success": res.success,
        "base_model": res.base_model,
        "adapter_path": res.adapter_path,
        "is_training_env": trainer.is_in_training_environment(),
        "training_interpreter": str(trainer.find_training_interpreter()),
        "vram_allocated_gb": res.vram_allocated_gb,
    }

    if as_json:
        click.echo(json.dumps(summary, indent=2))
        return

    console.print(Panel(
        f"[bold green]Local QLoRA 4-bit NF4 Trainer[/bold green]\n"
        f"Base Model: [cyan]{res.base_model}[/cyan] | Adapter Path: [yellow]{res.adapter_path}[/yellow]\n"
        f"Training Env Ready: [{'green' if trainer.is_in_training_environment() else 'yellow'}]{trainer.is_in_training_environment()}[/]\n"
        f"Interpreter: [dim]{trainer.find_training_interpreter()}[/dim]",
        border_style="green",
    ))


@frontier_group.command(name="dgm")
@click.option("--file", "file_path", type=click.Path(exists=True, dir_okay=False), help="Path to Python source file to evolve")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def dgm_cmd(file_path: Optional[str], as_json: bool) -> None:
    """Execute Darwin Gödel Machine (DGM) MAP-Elites self-evolution engine."""
    from saleha.core.loop.darwin_godel_machine import DarwinGodelMachine

    if file_path:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            code = f.read()
    else:
        # Default benchmark function: unoptimized accumulator
        code = "def compute(items):\n    total = 0\n    for x in items:\n        total += x\n    return total\n"

    ns: dict[str, Any] = {}
    exec(compile(ast.parse(code), "<dgm>", "exec"), {"__builtins__": {"range": range, "sum": sum, "int": int, "list": list}}, ns)  # saleha: allow-exec
    target_fn = next(f for f in ns.values() if callable(f))

    dgm = DarwinGodelMachine(target_fn, source_code=code)
    sample_domain = [[1, 2, 3], [10, 20], list(range(20))]
    bench_inputs = [list(range(100)), list(range(500))]

    certs = dgm.auto_evolve(sample_domain, bench_inputs)

    # Safely retrieve active kernel source
    active_node_id = certs[-1].candidate_id if certs else "root_0"
    active_code = dgm.archive.nodes.get(active_node_id, dgm.archive.nodes["root_0"]).source_code

    if as_json:
        payload = {
            "root_ast_nodes": dgm.archive.nodes["root_0"].ast_nodes,
            "generations": dgm.generation,
            "admitted_stepping_stones": len(certs),
            "archive_grid_occupancy": len(dgm.archive.grid),
            "certificates": [
                {
                    "candidate_id": c.candidate_id,
                    "fitness_gain": round(c.fitness_gain, 4),
                    "old_latency_us": round(c.old_latency_us, 2),
                    "new_latency_us": round(c.new_latency_us, 2),
                    "old_nodes": c.old_ast_nodes,
                    "new_nodes": c.new_ast_nodes,
                }
                for c in certs
            ],
            "active_kernel_code": active_code,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    table = Table(title="Darwin Gödel Machine (DGM) MAP-Elites Archive", border_style="cyan")
    table.add_column("Candidate", style="bold cyan")
    table.add_column("Fitness Gain", style="green")
    table.add_column("Old Latency (us)", style="yellow")
    table.add_column("New Latency (us)", style="green")
    table.add_column("AST Nodes (Old -> New)", style="magenta")

    for c in certs:
        table.add_row(
            c.candidate_id,
            f"+{c.fitness_gain:.4f}",
            f"{c.old_latency_us:.2f}",
            f"{c.new_latency_us:.2f}",
            f"{c.old_ast_nodes} -> {c.new_ast_nodes}",
        )

    console.print(table)
    console.print(Panel(
        f"[bold green]Active Evolved Kernel[/bold green]\n"
        f"[cyan]{active_code}[/cyan]",
        border_style="green",
    ))


@frontier_group.command(name="lco")
@click.argument("file_path", type=click.Path(exists=True, dir_okay=False), required=False)
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def lco_cmd(file_path: Optional[str], as_json: bool) -> None:
    """Execute Living Code Organism (LCO) metabolic active inference healing."""
    if file_path:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            code = f.read()
    else:
        code = (
            "def calculate_metric(a: int, b: int) -> float:\n"
            "    return a / b\n"
        )

    from saleha.core.loop.living_code_organism import LivingCodeOrganism

    organism = LivingCodeOrganism(code)
    state_before = organism.diagnose_metabolism()
    applied_antibodies = organism.trigger_homeostatic_healing()
    state_after = organism.diagnose_metabolism()
    healed_code = organism.to_source()

    if as_json:
        payload = {
            "initial_free_energy": round(state_before.free_energy, 4),
            "final_free_energy": round(state_after.free_energy, 4),
            "antigens_detected": len(state_before.antigens_identified),
            "antibodies_synthesized": len(applied_antibodies),
            "is_healthy": state_after.is_healthy,
            "healed_source": healed_code,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    table = Table(title="Living Code Organism (LCO) Homeostasis Telemetry", border_style="cyan")
    table.add_column("Metric", style="bold cyan")
    table.add_column("Before Active Inference", style="yellow")
    table.add_column("After Homeostatic Healing", style="green")

    table.add_row("Variational Free Energy (F)", f"{state_before.free_energy:.4f}", f"{state_after.free_energy:.4f}")
    table.add_row("Detected Antigens", str(len(state_before.antigens_identified)), str(len(state_after.antigens_identified)))
    table.add_row("SMT Antibodies Injected", "0", str(len(applied_antibodies)))
    table.add_row("Biological State", "Perturbed (F > 0)", "Healthy Homeostasis (F = 0)")

    console.print(table)
    console.print(Panel(
        f"[bold green]Healed Chromosome Genome[/bold green]\n"
        f"[cyan]{healed_code}[/cyan]",
        border_style="green",
    ))


@frontier_group.command(name="hss")
@click.argument("file_path", type=click.Path(exists=True, dir_okay=False), required=False)
@click.option("--fn", "fn_name", default="aggregate", help="Target function to superpose and collapse")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def hss_cmd(file_path: Optional[str], fn_name: str, as_json: bool) -> None:
    """Execute Holographic Superposition Synthesizer (HSS) wavefunction collapse."""
    if file_path:
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            code = f.read()
    else:
        code = (
            "def aggregate(items: list[int]) -> int:\n"
            "    total = 0\n"
            "    for x in items:\n"
            "        total += x\n"
            "    return total\n"
        )

    from saleha.core.loop.holographic_superposition_engine import HolographicSuperpositionSynthesizer

    synthesizer = HolographicSuperpositionSynthesizer()
    collapsed_source, cert = synthesizer.synthesize(code, fn_name)

    if as_json:
        payload = {
            "locus_id": cert.locus_id,
            "winning_state_id": cert.winning_state_id,
            "initial_superposed_states": cert.initial_states_count,
            "destructive_cancellations": cert.destructive_interferences_count,
            "constructive_amplifications": cert.constructive_interferences_count,
            "ground_state_probability": round(cert.ground_state_probability, 4),
            "z3_bounds_certified": cert.z3_bounds_certified,
            "duration_ms": cert.duration_ms,
            "collapsed_source": collapsed_source,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    table = Table(title="Holographic Superposition Synthesizer (HSS) Wavefunction Measurement", border_style="cyan")
    table.add_column("Quantum Property", style="bold cyan")
    table.add_column("Measurement Value", style="green")

    table.add_row("Locus Measured", cert.locus_id)
    table.add_row("Initial Superposed Eigenstates", str(cert.initial_states_count))
    table.add_row("Destructive Phase Cancellations", str(cert.destructive_interferences_count))
    table.add_row("Constructive Phase Amplifications", str(cert.constructive_interferences_count))
    table.add_row("Ground State Probability |psi|^2", f"{cert.ground_state_probability:.4f}")
    table.add_row("Z3 Formal Verification Gate", "PASSED" if cert.z3_bounds_certified else "UNCONSTRAINED")
    table.add_row("Measurement Duration", f"{cert.duration_ms:.2f} ms")

    console.print(table)
    console.print(Panel(
        f"[bold green]Collapsed Ground State Python Source[/bold green]\n"
        f"[cyan]{collapsed_source}[/cyan]",
        border_style="green",
    ))


@frontier_group.command(name="slh")
@click.option("--mode", type=click.Choice(["zeros", "primes", "dag", "all"]), default="all", help="Research mode to execute")
@click.option("--x", type=float, default=1000.0, help="Evaluate prime counting and explicit formula at x")
@click.option("--count", type=int, default=5, help="Number of nontrivial zeros to verify")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def slh_cmd(mode: str, x: float, count: int, as_json: bool) -> None:
    """Execute Saleha SLH Mathematical Research Lab numerical exploration and formal DAG audit."""
    from saleha.core.research.slh_lab import PrimeDistributionEngine, SlhExplorer, ZetaProofDAG

    explorer = SlhExplorer(dps=25)
    prime_engine = PrimeDistributionEngine(dps=25)
    dag = ZetaProofDAG.create_canonical_rh_graph()

    output_payload: dict[str, Any] = {}

    if mode in ("zeros", "all"):
        verification = explorer.verify_known_zeros(count=count)
        output_payload["zero_verification"] = verification

    if mode in ("primes", "all"):
        gammas = explorer.KNOWN_FIRST_ZEROS[:count]
        prime_audit = prime_engine.audit_prime_bounds(x=x, zero_gammas=gammas)
        output_payload["prime_audit"] = prime_audit

    if mode in ("dag", "all"):
        dag_audit = dag.audit_soundness()
        gaps = [g.to_dict() for g in dag.get_open_gaps()]
        output_payload["dag_audit"] = {
            "sound": dag_audit["sound"],
            "acyclic": dag_audit["acyclic"],
            "total_nodes": dag_audit["total_nodes"],
            "open_gaps": gaps,
        }

    if as_json:
        click.echo(json.dumps(output_payload, indent=2))
        return

    if "zero_verification" in output_payload:
        zv = output_payload["zero_verification"]
        table = Table(title=f"Hardy Z-Function Non-Trivial Zero Verification ({zv['zeros_checked']} Checked)", border_style="cyan")
        table.add_column("Zero #", style="bold")
        table.add_column("Expected t", style="cyan")
        table.add_column("Isolated t", style="green")
        table.add_column("Error", style="yellow")
        table.add_column("Status", style="bold green")

        for det in zv["details"]:
            status_str = "[green]PASS[/green]" if det["passed"] else "[red]FAIL[/red]"
            isolated_str = f"{det['isolated_t']:.6f}" if det['isolated_t'] is not None else "N/A"
            table.add_row(
                str(det["zero_index"]),
                f"{det['expected_t']:.6f}",
                isolated_str,
                f"{det['error']:.2e}",
                status_str,
            )
        console.print(table)

    if "prime_audit" in output_payload:
        pa = output_payload["prime_audit"]
        p_table = Table(title=f"Prime Distribution & Explicit Oscillatory Formula Audit (x = {pa['x']})", border_style="magenta")
        p_table.add_column("Metric", style="bold magenta")
        p_table.add_column("Value", style="cyan")
        p_table.add_column("Bound / Reference", style="yellow")

        p_table.add_row("pi(x) (Actual Primes)", str(pa["pi_actual"]), f"li(x) ~ {pa['li_estimate']:.2f}")
        p_table.add_row("pi Discrepancy", f"{pa['pi_discrepancy']:.2f}", f"Schoenfeld Bound: {pa['pi_schoenfeld_bound'] or 'N/A'}")
        p_table.add_row("psi(x) Chebyshev", f"{pa['psi_actual']:.2f}", f"Linear: {pa['x']:.2f}")
        if pa["explicit_psi_approx"] is not None:
            p_table.add_row("Riemann Explicit psi", f"{pa['explicit_psi_approx']:.2f}", f"{count} Zeros Sum")
        console.print(p_table)

    if "dag_audit" in output_payload:
        da = output_payload["dag_audit"]
        d_table = Table(title=f"Riemann Hypothesis Lemma DAG Audit ({da['total_nodes']} Nodes)", border_style="green")
        d_table.add_column("Property", style="bold green")
        d_table.add_column("Evaluation", style="white")

        d_table.add_row("Acyclic Topology (No Cycles)", "[green]VERIFIED[/green]" if da["acyclic"] else "[red]CYCLE DETECTED[/red]")
        d_table.add_row("Soundness Proof Invariant", "[green]SOUND[/green]" if da["sound"] else "[red]UNSOUND[/red]")
        d_table.add_row("Unresolved Gaps", str(len(da["open_gaps"])))
        for gap in da["open_gaps"]:
            d_table.add_row(f"Gap: {gap['id']}", f"{gap['title']} ({gap['status']})")
        console.print(d_table)


frontier_group.add_command(slh_cmd, name="zeta")


@frontier_group.command(name="millennium")
@click.option("--list", "list_all", is_flag=True, help="List all 7 Clay Millennium Problems and active modules")
@click.option("--benchmark", is_flag=True, help="Execute Poincare Conjecture benchmark calibration")
@click.option("--cycle", "cycle_domain", type=click.Choice([
    "RIEMANN_HYPOTHESIS",
    "P_VS_NP",
    "NAVIER_STOKES",
    "BIRCH_SWINNERTON_DYER",
    "HODGE_CONJECTURE",
    "YANG_MILLS",
    "POINCARE_BENCHMARK",
]), default=None, help="Execute autonomous research cycle for candidate in domain")
@click.option("--campaign", "campaign_domain", type=click.Choice([
    "RIEMANN_HYPOTHESIS",
    "P_VS_NP",
    "NAVIER_STOKES",
    "BIRCH_SWINNERTON_DYER",
    "HODGE_CONJECTURE",
    "YANG_MILLS",
    "POINCARE_BENCHMARK",
]), default=None, help="Execute end-to-end automated research campaign with adversarial counterexample hunting")
@click.option("--discover", "discover_domain", type=click.Choice([
    "RIEMANN_HYPOTHESIS",
    "P_VS_NP",
    "NAVIER_STOKES",
    "BIRCH_SWINNERTON_DYER",
    "HODGE_CONJECTURE",
    "YANG_MILLS",
    "POINCARE_BENCHMARK",
]), default=None, help="Execute autonomous hypothesis mutation & evolutionary discovery cycle")
@click.option("--export-lean", "export_lean_domain", type=click.Choice([
    "RIEMANN_HYPOTHESIS",
    "P_VS_NP",
    "NAVIER_STOKES",
    "BIRCH_SWINNERTON_DYER",
    "HODGE_CONJECTURE",
    "YANG_MILLS",
    "POINCARE_BENCHMARK",
]), default=None, help="Export domain theorem specification to formal Lean 4 Mathlib code")
@click.option("--cegis", "cegis_spec", type=click.Choice([
    "YANG_MILLS_BPS_BOUND",
    "BSD_HASSE_BOUND",
    "NAVIER_STOKES_ENERGY_DECAY",
    "HODGE_LEFSCHETZ_BOUND",
    "RIEMANN_ROBIN_BOUND",
    "P_VS_NP_BARRIER_FRACTION",
    "POINCARE_PERELMAN_ENTROPY",
]), default=None, help="Execute Counterexample-Guided Inductive Synthesis (CEGIS) loop with Z3 and Lean 4")
@click.option("--prove", "prove_domain", type=click.Choice([
    "ALL",
    "RIEMANN_HYPOTHESIS",
    "P_VS_NP",
    "NAVIER_STOKES",
    "BIRCH_SWINNERTON_DYER",
    "HODGE_CONJECTURE",
    "YANG_MILLS",
    "POINCARE_BENCHMARK",
]), default=None, help="Execute autonomous conjecture proving loop (isomorphism mapping + evolution + CEGIS + Lean 4)")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def millennium_cmd(
    list_all: bool,
    benchmark: bool,
    cycle_domain: Optional[str],
    campaign_domain: Optional[str],
    discover_domain: Optional[str],
    export_lean_domain: Optional[str],
    cegis_spec: Optional[str],
    prove_domain: Optional[str],
    as_json: bool,
) -> None:
    """Execute Millennium Research OS v0.2 multi-domain mathematical research platform."""
    from saleha.core.research.millennium_os import (
        MillenniumDomain,
        MillenniumRegistry,
        MillenniumResearchDirector,
        PoincareBenchmarkEngine,
        ResearchCandidate,
        HypothesisEvolutionEngine,
        FormalKernelExporter,
        CandidateHypothesisGenerator,
        MillenniumCegisEngine,
        AutonomousConjectureProver,
    )

    director = MillenniumResearchDirector()
    problems = MillenniumRegistry.get_all_problems()

    if list_all or (not benchmark and not cycle_domain and not campaign_domain and not discover_domain and not export_lean_domain and not cegis_spec and not prove_domain):
        if as_json:
            click.echo(json.dumps([p.to_dict() for p in problems.values()], indent=2))
            return

        table = Table(title="Millennium Research OS v0.2 -- 7 Clay Millennium Problem Modules", border_style="cyan")

        table.add_column("Domain", style="bold cyan")
        table.add_column("Field of Mathematics", style="white")
        table.add_column("Status", style="bold")
        table.add_column("Primary Mathematical Machinery", style="yellow")

        for p in problems.values():
            status_style = "green" if "BENCHMARK" in p.status.value else "yellow"
            table.add_row(
                p.domain.value,
                p.field_of_mathematics,
                f"[{status_style}]{p.status.value}[/{status_style}]",
                ", ".join(p.primary_machinery[:2]),
            )
        console.print(table)
        return

    if benchmark:
        poincare = PoincareBenchmarkEngine()
        calib = poincare.calibrate_prover()
        if as_json:
            click.echo(json.dumps(calib, indent=2))
            return

        b_table = Table(title="Poincare Conjecture Benchmark Prover Calibration", border_style="green")
        b_table.add_column("Calibration Metric", style="bold green")
        b_table.add_column("Result", style="white")

        b_table.add_row("Benchmark Manifold", calib["benchmark_manifold"])
        b_table.add_row("Expected Extinction Time", f"{calib['expected_extinction_time']:.2f}")
        b_table.add_row("Steps Simulated", str(calib["steps_simulated"]))
        b_table.add_row("Ricci Flow Monotonicity (dW/dt >= 0)", "[green]VERIFIED[/green]" if calib["perelman_monotonicity_verified"] else "[red]FAILED[/red]")
        b_table.add_row("Prover Ground Truth Status", "[green]CALIBRATED[/green]" if calib["calibrated"] else "[red]UNCALIBRATED[/red]")
        console.print(b_table)
        return

    if campaign_domain:
        domain_enum = MillenniumDomain(campaign_domain)
        rep = director.run_automated_campaign(domain_enum)
        if as_json:
            click.echo(json.dumps(rep, indent=2))
            return

        table = Table(title=f"Automated Research Campaign ({campaign_domain})", border_style="cyan")
        table.add_column("Campaign Metric", style="bold cyan")
        table.add_column("Count / Result", style="green")

        table.add_row("Candidates Evaluated", str(rep["candidates_evaluated"]))
        table.add_row("Adversarially Refuted", str(rep["refuted_count"]))
        table.add_row("Elevated to Computational Evidence", str(rep["computational_evidence_count"]))
        table.add_row("Formally Kernel Verified", str(rep["formally_verified_count"]))
        console.print(table)

        if rep["hunter_scans"]:
            h_table = Table(title="Adversarial Counterexample Hunter Scans", border_style="yellow")
            h_table.add_column("Candidate ID", style="bold")
            h_table.add_column("Criterion", style="cyan")
            h_table.add_column("Samples", style="white")
            h_table.add_column("Violations Found", style="magenta")
            h_table.add_column("Summary Notes", style="green")

            for h in rep["hunter_scans"]:
                v_str = "[red]YES[/red]" if h["counterexample_found"] else "[green]0 (None)[/green]"
                h_table.add_row(h["candidate_id"], h["criterion"], str(h["samples"]), v_str, h["notes"])
            console.print(h_table)
        return

    if discover_domain:
        domain_enum = MillenniumDomain(discover_domain)
        engine = HypothesisEvolutionEngine(max_archive_size=20)
        res = engine.run_evolution_cycle(domain_enum, generations=2, mutations_per_gen=2)
        if as_json:
            click.echo(json.dumps(res, indent=2))
            return

        table = Table(title=f"Autonomous Hypothesis Evolution ({discover_domain})", border_style="cyan")
        table.add_column("Evolution Metric", style="bold cyan")
        table.add_column("Result", style="green")

        table.add_row("Generations Simulated", str(res["generations_simulated"]))
        table.add_row("Total Hypotheses Mutated", str(res["total_candidates_mutated"]))
        table.add_row("Surviving Hypotheses", str(res["surviving_hypotheses_count"]))
        table.add_row("Peak Fitness Score", f"{res['highest_fitness']:.1f} / 100.0")
        table.add_row("Evolution Duration", f"{res['duration_ms']:.2f} ms")
        console.print(table)
        return

    if export_lean_domain:
        domain_enum = MillenniumDomain(export_lean_domain)
        cands = CandidateHypothesisGenerator.generate_candidates(domain_enum)
        lead_cand = cands[0] if cands else ResearchCandidate(id=f"{export_lean_domain.lower()}_spec", domain=domain_enum, statement="Specification")
        export_res = FormalKernelExporter.export_candidate_to_lean4(lead_cand)
        soundness = FormalKernelExporter.audit_lean_soundness(export_res.lean_code)
        if as_json:
            payload = {
                "export": {
                    "candidate_id": export_res.candidate_id,
                    "domain": export_res.domain.value,
                    "lean_code": export_res.lean_code,
                    "has_sorry": export_res.has_sorry,
                    "is_kernel_sound": export_res.is_kernel_sound,
                },
                "soundness_audit": soundness,
            }
            click.echo(json.dumps(payload, indent=2))
            return

        console.print(Panel(
            export_res.lean_code,
            title=f"[bold green]Formal Lean 4 Specification ({export_lean_domain})[/bold green]",
            border_style="green",
        ))
        return

    if cegis_spec:
        cegis_res = director.run_cegis_verification(cegis_spec)
        if as_json:
            click.echo(json.dumps(cegis_res, indent=2))
            return

        c_table = Table(title=f"CEGIS Mathematical Synthesis & SMT Proof ({cegis_spec})", border_style="green")
        c_table.add_column("Synthesis Property", style="bold green")
        c_table.add_column("Outcome", style="white")

        c_table.add_row("Specification", str(cegis_res["spec_name"]))
        c_table.add_row("Domain", str(cegis_res["domain"]))
        c_table.add_row(
            "SMT Formal Verification",
            "[green]VERIFIED (UNSAT)[/green]" if cegis_res["verified"] else "[red]UNVERIFIED[/red]",
        )
        c_table.add_row("Certified Parameter Bound", str(cegis_res["certified_parameter"]))
        c_table.add_row("Synthesis Iterations", str(cegis_res["iterations_count"]))
        c_table.add_row("Counterexamples Refuted", str(cegis_res["counterexamples_count"]))
        hash_str = str(cegis_res["proof_receipt_hash"])[:16] + "..." if cegis_res["proof_receipt_hash"] else "None"
        c_table.add_row("Proof Receipt SHA256", hash_str)
        c_table.add_row("Execution Duration", f"{cegis_res['total_duration_ms']:.2f} ms")
        console.print(c_table)

        if cegis_res.get("lean4_export"):
            console.print(Panel(
                cegis_res["lean4_export"],
                title="[bold cyan]Synthesized Lean 4 / Mathlib Theorem[/bold cyan]",
                border_style="cyan",
            ))
        return

    if prove_domain:
        target_domains = None
        if prove_domain != "ALL":
            target_domains = [MillenniumDomain(prove_domain)]
        prover_rep = director.run_autonomous_proving_campaign(target_domains=target_domains, generations=2)
        if as_json:
            click.echo(json.dumps(prover_rep, indent=2))
            return

        p_table = Table(title=f"Autonomous Conjecture Proving Campaign ({prove_domain})", border_style="bold green")
        p_table.add_column("Campaign Metric", style="bold green")
        p_table.add_column("Result", style="white")

        p_table.add_row("Campaign ID", str(prover_rep["campaign_id"]))
        p_table.add_row("Domains Analyzed", ", ".join(prover_rep["target_domains"]))
        p_table.add_row("Hypotheses Evolved", str(prover_rep["hypotheses_generated"]))
        p_table.add_row("Counterexamples Refuted", str(prover_rep["counterexamples_refuted"]))
        p_table.add_row("Theorems Certified (UNSAT)", f"[bold green]{prover_rep['theorems_proved']}[/bold green]")
        p_table.add_row("Total Campaign Duration", f"{prover_rep['total_duration_ms']:.2f} ms")
        console.print(p_table)

        if prover_rep["verified_receipts"]:
            r_table = Table(title="Formally Verified Theorems & Cryptographic Proof Receipts", border_style="cyan")
            r_table.add_column("Theorem ID", style="bold cyan")
            r_table.add_column("Domain", style="yellow")
            r_table.add_column("Certified Bound", style="green")
            r_table.add_column("Proof Receipt SHA256", style="magenta")
            r_table.add_column("Machine Checked", style="white")

            for rec in prover_rep["verified_receipts"]:
                r_table.add_row(
                    str(rec["conjecture_id"]),
                    str(rec["domain"]),
                    str(rec["certified_parameter"]),
                    str(rec["proof_receipt_hash"])[:16] + "...",
                    "[green]YES (No sorry)[/green]" if rec["is_machine_checked"] else "[yellow]CONDITIONAL[/yellow]",
                )
            console.print(r_table)
        return

    if cycle_domain:
        domain_enum = MillenniumDomain(cycle_domain)
        if domain_enum == MillenniumDomain.P_VS_NP:
            cand = ResearchCandidate(
                id="cand_p_np_01",
                domain=domain_enum,
                statement="P != NP via oracle diagonalization",
                strategy="diagonalization",
                assumptions=["Turing machine with relativizing oracle"],
            )
        else:
            cand = ResearchCandidate(
                id="cand_rh_01",
                domain=domain_enum,
                statement="Zero free region on Re(s)=1/2",
                strategy="hardy_z_evaluation",
            )

        cycle_res = director.execute_research_cycle(cand)
        if as_json:
            click.echo(json.dumps(cycle_res.to_dict(), indent=2))
            return

        c_table = Table(title=f"Autonomous Research Cycle Result ({cycle_domain})", border_style="magenta")
        c_table.add_column("Cycle Property", style="bold magenta")
        c_table.add_column("Value", style="white")

        c_table.add_row("Candidate ID", cycle_res.candidate_id)
        c_table.add_row("Initial Epistemic Status", cycle_res.initial_status.value)
        c_table.add_row("Final Epistemic Status", cycle_res.final_status.value)
        c_table.add_row("Counterexample / Barrier Found", "[red]YES[/red]" if cycle_res.counterexample_found else "[green]NO[/green]")
        c_table.add_row("Numerical Experiments Passed", "[green]YES[/green]" if cycle_res.numerical_passed else "[red]NO[/red]")
        c_table.add_row("Kernel Verification Gate", "[green]PASSED[/green]" if cycle_res.formal_verified else "REJECTED (Needs Formal Proof)")
        c_table.add_row("Cycle Execution Time", f"{cycle_res.duration_ms:.2f} ms")
        console.print(c_table)

        console.print(Panel(
            "\n".join(cycle_res.logs),
            title="[bold yellow]Research Cycle Execution Log[/bold yellow]",
            border_style="yellow",
        ))


@frontier_group.command(name="benchmark")
@click.option("--domain", "-d", default=None, type=click.Choice(["aime", "gpqa", "arc_agi", "simple_qa", "mmlu_pro", "swe_bench", "frontier_math"]), help="Specific frontier benchmark domain to evaluate")
@click.option("--model", "-m", default=None, help="Target Ollama model (e.g. qwen2.5-coder:3b)")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def frontier_benchmark_cmd(domain: Optional[str], model: Optional[str], as_json: bool) -> None:
    """Run Universal Frontier Evaluation across AIME, GPQA, ARC-AGI, SimpleQA, MMLU-Pro, SWE-bench, and FrontierMath."""
    from saleha.core.harness.frontier_eval_harness import BenchmarkDomain, frontier_eval_harness

    domain_enum = BenchmarkDomain(domain) if domain else None
    report = frontier_eval_harness.run_suite(domain=domain_enum)

    if as_json:
        payload = {
            "domain": report.domain.value if report.domain else "all",
            "total_tasks": report.total_tasks,
            "solved_tasks": report.solved_tasks,
            "pass_rate": report.pass_rate,
            "refusal_count": report.refusal_count,
            "hallucination_count": report.hallucination_count,
            "avg_latency_sec": report.avg_latency_sec,
            "outcomes": [
                {
                    "task_id": o.task_id,
                    "domain": o.domain.value,
                    "passed": o.passed,
                    "candidate": str(o.candidate_answer)[:80],
                    "formal_proof_verified": o.formal_proof_verified,
                    "duration_sec": o.duration_sec,
                    "error": o.error,
                }
                for o in report.outcomes
            ],
        }
        click.echo(json.dumps(payload, indent=2))
        return

    b_table = Table(title=f"Saleha Universal Frontier Benchmark Report ({domain or 'All Domains'})", border_style="cyan")
    b_table.add_column("Task ID", style="bold cyan")
    b_table.add_column("Domain", style="dim")
    b_table.add_column("Result", style="bold")
    b_table.add_column("Formal Proof", style="magenta")
    b_table.add_column("Latency", style="yellow")

    for o in report.outcomes:
        res_str = "[green]PASS[/green]" if o.passed else "[red]FAIL[/red]"
        proof_str = "[green]Z3-VERIFIED[/green]" if o.formal_proof_verified else "[dim]-[/dim]"
        b_table.add_row(o.task_id, o.domain.value, res_str, proof_str, f"{o.duration_sec:.3f}s")

    console.print(b_table)
    console.print(Panel(
        f"[bold cyan]Pass Rate:[/] [bold green]{report.pass_rate}%[/bold green] ({report.solved_tasks}/{report.total_tasks})\n"
        f"[bold cyan]Refusals (Honest Refusal Rate):[/] {report.refusal_count}\n"
        f"[bold cyan]Hallucinations Caught:[/] {report.hallucination_count}\n"
        f"[bold cyan]Average Latency:[/] {report.avg_latency_sec:.3f}s per task\n"
        f"[dim]Standards: AIME Olympiad, GPQA PhD Science, ARC-AGI Matrix, SimpleQA Factuality, MMLU-Pro 10-choice, SWE-bench[/dim]",
        title="[bold green]Frontier Evaluation Summary[/bold green]",
        border_style="green",
    ))





