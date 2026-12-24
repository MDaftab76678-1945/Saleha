"""`saleha tasks` -- inspect persisted background subagent tasks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import click

from saleha.cli.commands import cli


def _task_dirs(root: Path) -> List[Path]:
    if not root.is_dir():
        return []
    return sorted(root.rglob("*.json"))


def _load_tasks(root: Path) -> List[Dict[str, Any]]:
    from saleha.core.loop.background_tasks import BackgroundTask
    from saleha.core.platform.atomic_io import read_json
    tasks: List[Dict[str, Any]] = []
    for path in _task_dirs(root):
        data = read_json(path, log=None)
        if not isinstance(data, dict):
            continue
        try:
            task = BackgroundTask.from_dict(data)
        except (TypeError, ValueError):
            continue
        if not task.task_id:
            continue
        item = task.to_dict()
        item["path"] = str(path)
        tasks.append(item)
    tasks.sort(key=lambda item: item.get("created_at", 0.0))
    return tasks


@cli.group(name="tasks")
def tasks_group() -> None:
    """Inspect background subagent tasks persisted by `spawn_background`."""


@tasks_group.command("list")
@click.option("--dir", "tasks_dir", default=None, type=click.Path(file_okay=False),
              help="Override the background tasks directory")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output")
def tasks_list(tasks_dir: str | None, as_json: bool) -> None:
    """List persisted background tasks."""
    from saleha.core.platform.path_utils import get_saleha_home
    root = Path(tasks_dir) if tasks_dir else get_saleha_home() / "background"
    tasks = _load_tasks(root)
    if as_json:
        click.echo(json.dumps(tasks, ensure_ascii=True))
        return
    if not tasks:
        click.echo(f"no background tasks under {root}")
        return
    for item in tasks:
        line = f"{item['task_id']}  {item['status']:<11}  {item.get('goal', '')[:80]}"
        if item.get("error"):
            line += f"  -- {str(item['error'])[:120]}"
        click.echo(line)


@tasks_group.command("show")
@click.argument("task_id")
@click.option("--dir", "tasks_dir", default=None, type=click.Path(file_okay=False),
              help="Override the background tasks directory")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output")
def tasks_show(task_id: str, tasks_dir: str | None, as_json: bool) -> None:
    """Show one persisted background task."""
    from saleha.core.platform.path_utils import get_saleha_home
    root = Path(tasks_dir) if tasks_dir else get_saleha_home() / "background"
    matches = [item for item in _load_tasks(root) if item.get("task_id") == task_id]
    if not matches:
        click.echo(f"background task not found: {task_id}")
        raise click.exceptions.Exit(1)
    item = matches[-1]
    if as_json:
        click.echo(json.dumps(item, ensure_ascii=True))
        return
    click.echo(f"task_id: {item['task_id']}")
    click.echo(f"status: {item['status']}")
    click.echo(f"goal: {item.get('goal', '')}")
    if item.get("summary"):
        click.echo(f"summary: {item['summary']}")
    if item.get("error"):
        click.echo(f"error: {item['error']}")
    if item.get("steps"):
        click.echo(f"steps: {item['steps']}")
