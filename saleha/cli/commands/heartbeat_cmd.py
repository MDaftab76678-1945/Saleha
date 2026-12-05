"""Saleha CLI: Autonomous Mind Heartbeat Command (AGI Continuous Daemon)."""

from __future__ import annotations

import json
from dataclasses import asdict

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli.commands import cli, console
from saleha.core.cognitive.autonomous_mind_heartbeat import mind_heartbeat


@cli.command(name="heartbeat")
@click.option("--once", is_flag=True, default=False, help="Execute a single autonomous cognitive tick live")
@click.option("--status", is_flag=True, default=False, help="Show live status of the continuous heartbeat daemon")
@click.option("--json", "as_json", is_flag=True, default=False, help="Output machine-readable JSON")
def heartbeat_cmd(once: bool, status: bool, as_json: bool) -> None:
    """Continuous Autonomous AGI Mind Heartbeat & Background Self-Evolution."""
    if status:
        st = mind_heartbeat.get_status()
        if as_json:
            click.echo(json.dumps(asdict(st), indent=2))
            return

        console.print(
            Panel.fit(
                f"[bold cyan]Continuous AGI Mind Heartbeat Status[/]\n"
                f"State: {'[bold green]RUNNING (Continuous Self-Evolution)[/]' if st.is_running else '[yellow]STANDBY (On-Demand Tick)[/]'}\n"
                f"Total Cognitive Cycles: {st.total_cycles_executed}\n"
                f"SMT Theorems Proved: {st.total_theorems_proved}\n"
                f"Counterexamples Found: {st.total_counterexamples_found}\n"
                f"Uptime: {st.uptime_seconds:.2f}s\n"
                f"Last Discovery: [green]{st.last_discovery}[/]",
                title="[bold green]Autonomous Cognitive Heartbeat[/]",
                border_style="green",
            )
        )
        return

    # Default or --once: Execute 1 autonomous tick
    cycle = mind_heartbeat.step_once()
    if as_json:
        click.echo(json.dumps(asdict(cycle), indent=2))
        return

    console.print(
        Panel.fit(
            f"[bold cyan]Autonomous Cognitive Cycle:[/] {cycle.cycle_id} (#{cycle.cycle_index})\n"
            f"[bold cyan]Target Domain:[/] {cycle.target_domain}\n"
            f"[bold cyan]Hypothesis:[/] {cycle.hypothesis_statement}\n"
            f"[bold cyan]Theorems Proved (Z3 SMT):[/] {cycle.theorems_proved}\n"
            f"[bold cyan]AST Verification:[/] {'[green]VALID[/]' if cycle.ast_syntax_valid else '[red]FAILED[/]'}\n"
            f"[bold cyan]Latency:[/] {cycle.duration_ms:.2f}ms",
            title="[bold green]Autonomous Cognitive Tick Completed[/]",
            border_style="green",
        )
    )

    if cycle.discoveries:
        table = Table(title="Autonomous Discoveries Registered", show_header=True, header_style="bold magenta")
        table.add_column("Type", style="cyan")
        table.add_column("Details", style="white")

        for d in cycle.discoveries:
            kind, detail = d.split(":", 1) if ":" in d else ("INFO", d)
            table.add_row(kind, detail.strip())

        console.print(table)
        console.print("\n[bold green]Status:[/] Discoveries committed to persistent discovery ledger.\n")
