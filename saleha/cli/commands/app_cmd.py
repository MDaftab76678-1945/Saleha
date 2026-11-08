"""
Saleha CLI: Autonomous App Synthesizer and Live Runner.

Commands to create, verify, and instantly launch functional web applications
locally on localhost without cloud APIs, subscriptions, or external CDNs.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Optional

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli.commands import cli, console
from saleha.core.project.autonomous_app_engine import AutonomousAppEngine


@cli.group(name="app")
def app_group() -> None:
    """Autonomous self-building web application engine."""
    pass


@app_group.command(name="create")
@click.argument("prompt")
@click.option("--name", "-n", default=None, help="Custom identifier for the application")
@click.option("--port", "-p", default=0, type=int, help="Local TCP port (0 for auto-assign)")
@click.option("--no-browser", is_flag=True, help="Do not automatically open default web browser")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def app_create_cmd(prompt: str, name: Optional[str], port: int, no_browser: bool, as_json: bool) -> None:
    """
    Synthesize, verify, and launch a complete web application live on localhost.

    Example: saleha app create "Retro synth audio player with keyboard and visualizer"
    Example: saleha app create "Offline Kanban task board with local persistence"
    """
    engine = AutonomousAppEngine()

    if not as_json:
        console.print(Panel.fit(
            f"[bold cyan]🎯 Goal:[/] {prompt}\n"
            f"[bold cyan]📁 Workspace:[/] {engine.workspace_root}\n"
            f"[bold cyan]🛡️ Mode:[/] [bold green]100% Local Autonomous App Synthesis[/]",
            title="[bold green]Saleha Autonomous App Engine[/]",
            border_style="cyan",
        ))

    app = engine.create_app(
        prompt=prompt,
        app_name=name,
        port=port,
        auto_launch=not no_browser,
    )

    if as_json:
        payload = {
            "name": app.name,
            "directory": app.directory,
            "url": app.url,
            "port": app.port,
            "files": app.files_created,
            "verified": app.verified,
            "running": app.running,
            "error": app.verification_error,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    if app.verified:
        console.print(Panel(
            f"[bold green]Application Created and Verified Successfully![/]\n\n"
            f"  • App Name   : [bold cyan]{app.name}[/]\n"
            f"  • Live URL   : [bold blue underline]{app.url}[/]\n"
            f"  • Local Port : [yellow]{app.port}[/]\n"
            f"  • Location   : [dim]{app.directory}[/]\n"
            f"  • Files Built: [green]{len(app.files_created)} files[/] (index.html, style.css, app.js, server.py)\n"
            f"  • Status     : [{'green' if app.running else 'yellow'}]{'RUNNING & LIVE' if app.running else 'SAVED TO DISK'}[/]",
            title="[bold green]🚀 Live App Ready[/]",
            border_style="green",
        ))
    else:
        console.print(Panel(
            f"[bold red]App verification failed:[/] {app.verification_error}",
            title="[bold red]❌ Synthesis Error[/]",
            border_style="red",
        ))
        raise click.exceptions.Exit(1)


@app_group.command(name="list")
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON")
def app_list_cmd(as_json: bool) -> None:
    """List all synthesized applications in the workspace."""
    engine = AutonomousAppEngine()
    apps = engine.list_apps()

    if as_json:
        click.echo(json.dumps(apps, indent=2))
        return

    if not apps:
        console.print("[yellow]No synthesized apps found in apps/ directory. Create one with: saleha app create \"your idea\"[/]")
        return

    table = Table(title="Saleha Synthesized Applications", border_style="cyan")
    table.add_column("App Name", style="bold cyan")
    table.add_column("Directory", style="dim")
    table.add_column("Has Server", style="green")
    table.add_column("Created At", style="yellow")

    for a in apps:
        table.add_row(a["name"], a["path"], "YES" if a["has_server"] else "NO", a["created_at"])

    console.print(table)

