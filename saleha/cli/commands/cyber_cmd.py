"""CLI: `saleha cyber` -- proof-carrying exploit, patch and antibody loops."""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any, Optional

import click

from saleha.cli.commands import cli, console


def _parse_test_command(text: Optional[str]) -> Optional[list[str]]:
    if text is None:
        return None
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("--test-cmd must not be empty")
    tokens = shlex.split(cleaned, posix=(os.name != "nt"))
    if os.name == "nt":
        tokens = [token.strip('"') for token in tokens]
    if not tokens or not all(token.strip() for token in tokens):
        raise ValueError("--test-cmd did not produce a runnable command")
    if tokens[0].lower() in ("python", "python3", "py"):
        tokens[0] = sys.executable
    return tokens


@cli.group(name="cyber")
def cyber_group() -> None:
    """Proof-carrying cyber defense: exploit, patch, counterfactual proof, antibodies."""


@cyber_group.command(name="prove")
@click.option(
    "--target",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Original vulnerable Python file",
)
@click.option(
    "--patched",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Patched Python file to prove",
)
@click.option(
    "--exploit",
    "exploits",
    required=True,
    multiple=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Exploit script: exit 0 means vulnerable, non-zero means blocked",
)
@click.option(
    "--class",
    "vuln_class",
    default=None,
    type=click.Choice(
        ["generic", "sql_injection", "code_injection", "command_injection",
         "hardcoded_secret", "weak_crypto", "xss", "unsafe_deserialization",
         "unsafe_code"],
        case_sensitive=False,
    ),
    help="Vulnerability class; inferred from SAST rules when omitted",
)
@click.option(
    "--test-cmd",
    default=None,
    help="Regression command run in the patched sandbox workspace",
)
@click.option(
    "--aux",
    "aux_files",
    multiple=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Extra file copied into the sandbox workspace before running",
)
@click.option(
    "--sweep-root",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Directory swept for sibling occurrences after a proof",
)
@click.option(
    "--store",
    "store_dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory for antibodies.jsonl and receipts.jsonl",
)
@click.option("--timeout", default=10.0, type=float, show_default=True)
@click.option("--memory-mb", default=256, type=int, show_default=True)
@click.option("--mutation-budget", default=8, type=int, show_default=True)
@click.option("--no-antibody", is_flag=True, help="Skip antibody creation and sibling sweep")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def cyber_prove_cmd(
    target: Path,
    patched: Path,
    exploits: tuple[Path, ...],
    vuln_class: Optional[str],
    test_cmd: Optional[str],
    aux_files: tuple[Path, ...],
    sweep_root: Optional[Path],
    store_dir: Optional[Path],
    timeout: float,
    memory_mb: int,
    mutation_budget: int,
    no_antibody: bool,
    as_json: bool,
) -> None:
    """Prove a patch blocks all exploits and is tied to the change."""
    from saleha.core.security.cyber_proof_agent import ProofConfig, prove_vulnerability

    try:
        config = ProofConfig(
            timeout_sec=timeout,
            memory_limit_mb=memory_mb,
            mutation_budget=mutation_budget,
        )
        regression = _parse_test_command(test_cmd)
        result = prove_vulnerability(
            target=target,
            patched=patched,
            exploits=list(exploits),
            regression_command=regression,
            aux_files=list(aux_files),
            vuln_class=vuln_class.lower() if vuln_class else None,
            sweep_root=sweep_root,
            store_dir=store_dir,
            config=config,
            create_antibody=not no_antibody,
        )
    except (OSError, ValueError) as exc:
        click.echo(f"cyber prove failed: {exc}", err=True)
        raise SystemExit(2) from exc

    payload = result.to_dict()
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
    else:
        antibody_id = "-"
        if isinstance(result.antibody, dict):
            antibody_id = str(result.antibody.get("antibody_id", "-"))
        click.echo(
            f"verdict={result.verdict} proven={result.proven} "
            f"class={result.vuln_class} antibody={antibody_id} "
            f"siblings={len(result.sibling_hits)}"
        )
        click.echo(f"reason={result.reason}")
        click.echo(f"receipt={result.receipt_hash}")
        if not result.ledger_ok:
            console.print("receipt ledger verification failed")
    if not result.proven:
        raise SystemExit(1)


@cyber_group.command(name="scan")
@click.option(
    "--workspace",
    default=".",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Directory to sweep using stored antibodies",
)
@click.option(
    "--store",
    "store_dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory containing antibodies.jsonl",
)
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def cyber_scan_cmd(workspace: Path, store_dir: Optional[Path], as_json: bool) -> None:
    """Sweep a workspace for sibling hits against stored antibodies."""
    from saleha.core.security.cyber_proof_agent import (
        default_cyber_store_dir,
        load_antibodies,
        sweep_antibodies,
    )

    store = store_dir or default_cyber_store_dir()
    try:
        antibodies = load_antibodies(store / "antibodies.jsonl")
        hits = sweep_antibodies(workspace, antibodies)
    except (OSError, ValueError) as exc:
        click.echo(f"cyber scan failed: {exc}", err=True)
        raise SystemExit(2) from exc
    payload: dict[str, Any] = {
        "workspace": str(workspace),
        "store": str(store),
        "antibodies": len(antibodies),
        "hit_count": len(hits),
        "hits": hits,
    }
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    click.echo(f"antibodies={len(antibodies)} hits={len(hits)} workspace={workspace}")
    for hit in hits:
        click.echo(
            f"{hit['file']}:{hit['line']} {hit['rule_id']} "
            f"match={hit['match']} class={hit['vuln_class']}"
        )


@cyber_group.command(name="antibodies")
@click.option(
    "--store",
    "store_dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory containing antibodies.jsonl",
)
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def cyber_antibodies_cmd(store_dir: Optional[Path], as_json: bool) -> None:
    """List stored vulnerability antibodies."""
    from saleha.core.security.cyber_proof_agent import (
        default_cyber_store_dir,
        load_antibodies,
    )

    store = store_dir or default_cyber_store_dir()
    try:
        antibodies = load_antibodies(store / "antibodies.jsonl")
    except (OSError, ValueError) as exc:
        click.echo(f"could not load antibodies: {exc}", err=True)
        raise SystemExit(2) from exc
    payload = {"store": str(store), "count": len(antibodies), "antibodies": antibodies}
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    click.echo(f"antibodies={len(antibodies)} store={store}")
    for antibody in antibodies:
        click.echo(
            f"{antibody['antibody_id']} class={antibody['vuln_class']} "
            f"rules={','.join(antibody['rule_ids']) or '-'}"
        )


@cyber_group.command(name="receipts")
@click.option(
    "--store",
    "store_dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory containing receipts.jsonl",
)
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON")
def cyber_receipts_cmd(store_dir: Optional[Path], as_json: bool) -> None:
    """Verify the hash-chained cyber proof receipt ledger."""
    from saleha.core.security.cyber_proof_agent import (
        default_cyber_store_dir,
        verify_receipt_chain,
    )

    store = store_dir or default_cyber_store_dir()
    result = verify_receipt_chain(store / "receipts.jsonl")
    payload = {"store": str(store), **result}
    if as_json:
        click.echo(json.dumps(payload, ensure_ascii=True))
    else:
        click.echo(
            f"ok={result['ok']} count={result['count']} "
            f"last_hash={result['last_hash']}"
        )
        click.echo(str(result["message"]))
    if not result["ok"]:
        raise SystemExit(1)
