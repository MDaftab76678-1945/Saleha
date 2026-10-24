"""`saleha cloud`: Saleha Cloud server keys, quotas and usage (PLAN.md P2)."""

from __future__ import annotations

import json
from typing import Optional

import click
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group(name="cloud")
def cloud_group() -> None:
    """Saleha Cloud server: subscription keys, quotas and usage."""


@cloud_group.command(name="key-issue")
@click.option("--label", "-l", required=True,
              help="Who this key is for (e.g. a marketplace order id).")
@click.option("--calls-per-day", type=int, default=None,
              help="Call quota per UTC day (default from cloud_api).")
@click.option("--tokens-per-day", type=int, default=None,
              help="Token quota per UTC day (default from cloud_api).")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def key_issue(label: str, calls_per_day: Optional[int], tokens_per_day: Optional[int],
              as_json: bool) -> None:
    """Issue a subscription key. The plaintext is shown once, here only."""
    from saleha.server.cloud_api import issue_key

    record = issue_key(label=label, calls_per_day=calls_per_day,
                       tokens_per_day=tokens_per_day)
    if as_json:
        click.echo(json.dumps(record, indent=2))
        return
    console.print("[yellow]Copy this key now -- it is not stored in plaintext and "
                  "will not be shown again:[/]")
    console.print(f"  [bold]{record['key']}[/]")
    console.print(f"hash prefix {record['hash_prefix']} · label {record['label']} · "
                  f"{record['calls_per_day']} calls/day · "
                  f"{record['tokens_per_day']} tokens/day")


@cloud_group.command(name="key-list")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def key_list(as_json: bool) -> None:
    """List issued keys (hash prefixes only -- never plaintext)."""
    from saleha.server.cloud_api import list_keys

    keys = list_keys()
    if as_json:
        click.echo(json.dumps(keys, indent=2))
        return
    if not keys:
        console.print("No keys issued yet. Use: saleha cloud key-issue --label <who>")
        return
    table = Table(title="Saleha Cloud keys")
    for col in ("Hash prefix", "Label", "Created", "Calls/day", "Tokens/day", "Status"):
        table.add_column(col)
    for k in keys:
        status = "REVOKED" if k.get("revoked") else "live"
        table.add_row(k["hash_prefix"], k.get("label", ""), str(k.get("created_at", ""))[:19],
                      str(k.get("calls_per_day", "")), str(k.get("tokens_per_day", "")), status)
    console.print(table)


@cloud_group.command(name="key-revoke")
@click.option("--prefix", "-p", required=True, help="Hash prefix from key-list (>= 8 chars).")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def key_revoke(prefix: str, as_json: bool) -> None:
    """Revoke a key. It stops working on the next request."""
    from saleha.server.cloud_api import revoke_key

    done = revoke_key(prefix)
    if as_json:
        click.echo(json.dumps({"revoked": done, "prefix": prefix}))
        return
    if done:
        console.print(f"Revoked key {prefix}.")
    else:
        console.print(f"[red]No live key with prefix '{prefix}' "
                      "(need >= 8 chars; already-revoked keys do not match).[/]")
        raise SystemExit(1)


@cloud_group.command(name="usage")
@click.option("--prefix", "-p", default=None,
              help="Limit to one key's hash prefix (default: all keys).")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def usage_cmd(prefix: Optional[str], as_json: bool) -> None:
    """Today's (UTC) usage from the server ledger -- real recorded calls."""
    from saleha.server.cloud_api import _load_keys, _paths, usage_today

    keys_path, _ = _paths()
    digest: Optional[str] = None
    if prefix:
        data = _load_keys(keys_path)
        matches = [d for d in data["keys"] if d.startswith(prefix)]
        if not matches:
            console.print(f"[red]No key with prefix '{prefix}'.[/]")
            raise SystemExit(1)
        digest = matches[0]
    totals = usage_today(digest=digest)
    if as_json:
        click.echo(json.dumps({"prefix": prefix, **totals}, indent=2))
        return
    scope = f"key {prefix}" if prefix else "all keys"
    console.print(f"Today (UTC), {scope}: {totals['calls']} call(s), "
                  f"{totals['tokens']} token(s) recorded in the ledger.")
