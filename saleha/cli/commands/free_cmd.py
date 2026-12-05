"""`saleha free`: the free-tier model router's live state.

`status` answers the only question that matters when a free quota dies: which
free model is answering now, which ones are cooling, and when the next one
comes back. It never prints "available" for a model that was never tried.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict

import click
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group(name="free")
def free_group() -> None:
    """Free-tier models: automatic switching when one quota runs out."""


def _router(model: str = "") -> Any:
    from saleha.core.platform.free_tier import free_router

    return free_router()


@free_group.command(name="status")
@click.option("--model", "requested_model", default="", help="Requested local model name (for the primary slot)")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def free_status(requested_model: str, as_json: bool) -> None:
    """Which free model answers now, and which ones are cooling.

    A model that was never tried is reported as untried (attempts 0, no
    cooldown); only a real 429/402/401 response starts a cooldown.
    """
    router = _router(requested_model)
    if not router.has_providers():
        message = (
            "No free-tier key found. Set one of GROQ_API_KEY, OPENROUTER_API_KEY "
            "or GEMINI_API_KEY, or save a key with `saleha cloud`."
        )
        if as_json:
            click.echo(json.dumps({"configured": False, "reason": message}))
            return
        console.print(f"[yellow]{message}[/]")
        return

    status = router.status(requested_model)
    if as_json:
        click.echo(json.dumps(status, indent=2))
        return

    table = Table(title="Free-tier models (priority order)")
    table.add_column("Endpoint")
    table.add_column("Model")
    table.add_column("State")
    table.add_column("Last status")
    table.add_column("Tries", justify="right")
    available = set(status["available"])
    for row in status["models"]:
        if row["key"] in available:
            state = "[green]next up[/]"
        elif row["cooling"]:
            until = row.get("until")
            stamp = time.strftime("%H:%M:%S", time.localtime(float(until))) if until else "?"
            state = f"[yellow]cooling until {stamp}[/]"
        else:
            state = "[dim]untried[/]"
        table.add_row(
            row["endpoint"],
            row["model"],
            state,
            str(row["last_status"] if row["last_status"] is not None else "-"),
            str(row["attempts"]),
        )
    console.print(table)
    if status["skipped"]:
        console.print("[dim]Skipped this call:[/]")
        for line in status["skipped"]:
            console.print(f" [dim]{line}[/]")
    if status["next_available"]:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S",
                              time.localtime(float(status["next_available"])))
        console.print(f"Next free model becomes available at {stamp}.")


@free_group.command(name="reset")
@click.option("--endpoint", default="", help="Only clear cooldowns for this endpoint (e.g. cloud_groq)")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def free_reset(endpoint: str, as_json: bool) -> None:
    """Clear recorded cooldowns so the free models are tried again now."""
    from saleha.core.platform.free_tier import QuotaLedger

    cleared = QuotaLedger().clear_all(endpoint)
    if as_json:
        click.echo(json.dumps({"cleared": cleared, "endpoint": endpoint or "*"}))
        return
    if not cleared:
        console.print("No cooldowns were recorded for that scope.")
        return
    console.print(f"Cleared {cleared} cooldown(s); the next call will try those models again.")


@free_group.command(name="models")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def free_models(as_json: bool) -> None:
    """The free models Saleha knows, per provider (config, not a live probe)."""
    from saleha.core.platform.free_tier import (
        FREE_MODEL_CANDIDATES,
        priority_order,
    )
    from saleha.core.platform.model_provider import CLOUD_PROVIDERS, get_cloud_settings

    settings = get_cloud_settings()
    specs = {spec["id"]: spec for spec in CLOUD_PROVIDERS}
    order = priority_order()
    extras = {name: list(models) for name, models in FREE_MODEL_CANDIDATES.items()}
    primary: Dict[str, str] = {}
    key_set: Dict[str, bool] = {}
    for name in order:
        spec = specs.get(name) or {}
        primary[name] = (settings["models"].get(name)
                         or os.environ.get(spec.get("model_env", ""), "").strip()
                         or spec.get("model", ""))
        key_set[name] = bool(os.environ.get(spec.get("env", ""), "").strip())
    if as_json:
        click.echo(json.dumps({"priority": list(order), "models": extras,
                               "primary": primary, "key_set": key_set}, indent=2))
        return
    console.print("Free-tier priority: " + " -> ".join(order))
    for name in order:
        paid = " (paid key)" if name in ("openai", "deepseek") else ""
        key_note = "" if key_set[name] else f", no {specs.get(name, {}).get('env', 'key')} set"
        more = extras.get(f"cloud_{name}") or []
        console.print(f"  {name}{paid}: {primary[name] or '(no model)'}{key_note}" +
                      (f", then {', '.join(more)}" if more else ""))


@free_group.command(name="use")
@click.argument("provider")
@click.option("--model", "model_id", default="",
              help="Model id for that provider; omit it to reset the provider to its default.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def free_use(provider: str, model_id: str, as_json: bool) -> None:
    """Pick a provider's model by hand, or put it back on auto.

    `saleha free use auto` restores every provider's default model, which is
    the same state as a fresh install. A manual pick wins over the default but
    never over the key: a provider whose key is missing is still skipped.
    """
    from saleha.core.platform.model_provider import (
        CLOUD_PROVIDERS,
        get_cloud_settings,
        save_cloud_settings,
    )

    specs = {spec["id"]: spec for spec in CLOUD_PROVIDERS}
    name = provider.strip().lower()
    if name.startswith("cloud_"):
        name = name[len("cloud_"):]
    settings = get_cloud_settings()

    if name in ("auto", "default", "reset"):
        cleared = save_cloud_settings(enabled=settings["enabled"], models={})
        payload = {"mode": "auto", "models": cleared["models"]}
        if as_json:
            click.echo(json.dumps(payload))
            return
        console.print("Auto mode: every provider's default model is used again.")
        return

    if name not in specs:
        raise click.ClickException(
            f"Unknown provider {provider!r}. Choose one of: "
            + ", ".join(sorted(specs)) + " (or 'auto')."
        )

    models = dict(settings["models"])
    if model_id.strip():
        models[name] = model_id.strip()
    else:
        models.pop(name, None)
    saved = save_cloud_settings(enabled=settings["enabled"], models=models)

    chosen = (saved["models"].get(name)
              or os.environ.get(specs[name].get("model_env", ""), "").strip()
              or specs[name].get("model", ""))
    key_env = specs[name].get("env", "")
    key_present = bool(os.environ.get(key_env, "").strip())
    if as_json:
        click.echo(json.dumps({"provider": name, "model": chosen,
                               "key_set": key_present, "key_env": key_env}))
        return
    console.print(f"{name}: model set to {chosen or '(default)'}.")
    if not key_present:
        console.print(f"[yellow]Note: {key_env} is not set, so this provider is "
                      f"still skipped until you set it.[/]")
    console.print("Check the live order with `saleha free status`.")
