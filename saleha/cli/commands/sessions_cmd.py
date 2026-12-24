"""`saleha sessions` -- named session management (session store v2)."""

from __future__ import annotations

from dataclasses import asdict

import click

from saleha.cli.commands import cli


def _registry() -> object:
    from saleha.core.memory.session_registry import SessionRegistry
    from saleha.core.platform.path_utils import get_saleha_home
    return SessionRegistry(get_saleha_home())


@cli.group(name="sessions")
def sessions_group() -> None:
    """List, inspect, resume and delete named sessions."""


@sessions_group.command("list")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output")
def sessions_list(as_json: bool) -> None:
    """List saved sessions, newest first."""
    import json
    registry = _registry()
    summaries = registry.list()  # type: ignore[attr-defined]
    if as_json:
        click.echo(json.dumps(summaries, ensure_ascii=True))
        return
    if not summaries:
        click.echo("no saved sessions")
        return
    for item in summaries:
        click.echo(f"{item['session_id']}  {item['status']:<11}  {item['title']}")


@sessions_group.command("show")
@click.argument("session_id")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output")
def sessions_show(session_id: str, as_json: bool) -> None:
    """Show one saved session."""
    import json
    state = _registry().get(session_id)  # type: ignore[attr-defined]
    if state is None:
        click.echo(f"session not found: {session_id}")
        raise click.exceptions.Exit(1)
    if as_json:
        click.echo(json.dumps(asdict(state), ensure_ascii=True))
        return
    click.echo(f"session_id: {state.session_id}")
    click.echo(f"title: {state.title}")
    click.echo(f"status: {state.status}")
    click.echo(f"attempts: {state.attempts}/{state.max_attempts}")
    click.echo(f"goal: {state.goal}")


@sessions_group.command("delete")
@click.argument("session_id")
def sessions_delete(session_id: str) -> None:
    """Delete one saved session."""
    if not _registry().delete(session_id):  # type: ignore[attr-defined]
        click.echo(f"session not found: {session_id}")
        raise click.exceptions.Exit(1)
    click.echo(f"deleted session {session_id}")


@sessions_group.command("migrate")
def sessions_migrate() -> None:
    """Import the legacy single checkpoint into a named session."""
    created = _registry().migrate_legacy()  # type: ignore[attr-defined]
    if created:
        click.echo(f"migrated legacy session as {created}")
    else:
        click.echo("nothing to migrate")


@sessions_group.command("resume")
@click.argument("session_id")
@click.option("--model", "-m", default=None, help="Override the saved model")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output")
def sessions_resume(session_id: str, model: str | None, as_json: bool) -> None:
    """Resume a saved session through the orchestrator's checkpoint flow."""
    import json
    from saleha.core.memory.session_store import session_store
    registry = _registry()
    state = registry.get(session_id)  # type: ignore[attr-defined]
    if state is None:
        click.echo(f"session not found: {session_id}")
        raise click.exceptions.Exit(1)
    if model:
        state.model = model
    legacy_path = registry.base_dir / "session.json"  # type: ignore[attr-defined]
    session_store.storage_path = str(legacy_path)
    session_store.save(state)
    from saleha.orchestrator import SalehaOrchestrator
    orchestrator = SalehaOrchestrator(model=model or state.model or "auto")
    result = orchestrator.execute_task("", resume_session=True)
    updated = session_store.load()
    if updated is None:
        updated = state
    if updated.status == "in_progress":
        updated.status = "completed" if result.success else "failed"
    updated.session_id = session_id
    updated.title = state.title or updated.title
    updated.created_at = state.created_at
    registry.save(updated)  # type: ignore[attr-defined]
    payload = {
        "session_id": session_id,
        "success": bool(getattr(result, "success", False)),
        "attempts": getattr(result, "attempts", updated.attempts),
        "status": updated.status,
        "error": getattr(result, "error", "") or "",
    }
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
    else:
        state_word = "completed" if payload["success"] else "failed"
        click.echo(f"session {session_id} {state_word} after {payload['attempts']} attempt(s)")
    if not payload["success"]:
        raise click.exceptions.Exit(1)
