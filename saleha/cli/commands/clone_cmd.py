"""CLI: `saleha clone` -- study a target product, diff it, build what is missing.

Separate file so this command stays self-contained. It imports `cli` to
register against the shared Click group.
"""

import json

import click
from rich.markup import escape

from saleha.cli.commands import cli, console
from saleha.core.clone.clone_pipeline import run_clone

_STAGE_MARKS = {
    "done": "[green]done[/]",
    "failed": "[red]failed[/]",
    "unavailable": "[yellow]unavailable[/]",
    "skipped": "[dim]skipped[/]",
}


@cli.command(name="clone")
@click.argument("target")
@click.option("--model", "-m", default=None,
              help="Model for the spec stage: a local Ollama name, or a cloud name "
                   "(claude-code:<model>, gemini:<model>, saleha-cloud:<model>)")
@click.option("--build", is_flag=True, help="Hand the reported gaps to the agent loop (writes files, runs tests)")
@click.option("--dir", "root_dir", default=".", type=click.Path(exists=True, file_okay=False), help="Repository root for --build")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable stage report")
def clone_cmd(target: str, model: str | None, build: bool, root_dir: str, as_json: bool) -> None:
    """Study TARGET and diff its features against Saleha's own commands.

    TARGET is a local artifact REA can analyze without executing it: a
    JavaScript bundle or Electron app directory, a Windows PE image, an
    APK, a WebAssembly module or a SQLite database.

    Stages: evidence (REA) -> spec (local model, refuses to invent a list)
    -> diff (name-token heuristic, run entirely on this machine) -> build
    (only with --build: the agent loop writes code and runs the repo's
    tests). The command exits non-zero unless every executed stage is done.

    Example: saleha clone ./vendor/cli.js
    """
    report = run_clone(target, model=model, build=build, root_dir=root_dir)
    if as_json:
        click.echo(json.dumps(report, ensure_ascii=True))
    else:
        for stage in report["stages"]:
            mark = _STAGE_MARKS.get(stage["status"], stage["status"])
            console.print(f"  {mark} [cyan]{stage['name']}[/]: {escape(str(stage['detail']))}")
        gaps = report.get("gaps") or []
        if gaps:
            console.print(f"[bold]{len(gaps)} gap(s) Saleha's commands do not cover:[/]")
            for gap in gaps[:20]:
                line = f"  - {gap['name']}"
                if gap.get("description"):
                    line += f": {escape(gap['description'][:120])}"
                console.print(line)
    if not report["success"]:
        raise click.exceptions.Exit(1)
