"""CLI: `saleha dna` and `saleha twin` -- identity genome and isolated twin runs.

`dna` manages the versioned, content-addressed identity genome. `twin` runs a
real check inside a disposable copy of a workspace under a genome, compares a
candidate against the active baseline, and only on a measured pass may it
promote the candidate. Every refusal, timeout and regression is printed as
such; nothing here invents a green result.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli.commands import cli, console
from saleha.core.identity.digital_dna import (
    DEFAULT_STORE_ROOT,
    DigitalDNA,
    DNAError,
    DNAStore,
)
from saleha.core.identity.digital_twin import DigitalTwinRunner, TwinCheck
from saleha.core.identity.evolution import SelfEvolutionEngine


def _store(root: Optional[Path]) -> DNAStore:
    return DNAStore(root or DEFAULT_STORE_ROOT)


def _resolve(store: DNAStore, value: str) -> DigitalDNA:
    """Accept a full genome id or an unambiguous prefix."""
    if not value:
        raise click.ClickException("a genome id is required")
    matches: List[str] = [entry.genome_id for entry in store.history() if entry.genome_id.startswith(value)]
    if not matches:
        raise click.ClickException(f"no genome matches {value!r}")
    if len(matches) > 1:
        raise click.ClickException(
            f"{value!r} is ambiguous; it matches {len(matches)} genomes"
        )
    return store.load(matches[0])


def _read_json_file(path: Path, label: str) -> Dict[str, object]:
    if not path.is_file():
        raise click.ClickException(f"{label} file does not exist: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise click.ClickException(f"cannot read {label} JSON: {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise click.ClickException(f"{label} must be a non-empty JSON object")
    return data


def _print_dna(dna: DigitalDNA) -> None:
    console.print(
        Panel.fit(
            f"[bold]{dna.genome_id}[/bold]\n"
            f"version: {dna.version}\n"
            f"parent: {dna.parent_id or 'none (genesis)'}\n"
            f"created: {dna.created_at}\n"
            f"author: {dna.author}\n"
            f"notes: {dna.notes or '-'}",
            title="Digital DNA",
        )
    )
    sections = Table(show_header=True, header_style="bold")
    sections.add_column("Section")
    sections.add_column("Content")
    for name in ("constitution", "persona", "models", "tools", "memory", "governance"):
        value = dna.sections.get(name)
        rendered = json.dumps(value, ensure_ascii=False) if not isinstance(value, list) else f"{len(value)} rules"
        sections.add_row(name, rendered)
    console.print(sections)


@cli.group("dna")
def dna_group() -> None:
    """Digital DNA: versioned, content-addressed identity genome."""


@dna_group.command("init")
@click.option("--root", type=click.Path(path_type=Path), default=None, help="DNA store root (default: .saleha/dna)")
@click.option("--author", default="saleha", help="Author recorded on the genesis genome")
@click.option("--notes", default="genesis", help="Notes recorded on the genesis genome")
def dna_init(root: Optional[Path], author: str, notes: str) -> None:
    """Create the genesis genome. Refuses when the store already has genomes."""
    try:
        dna = _store(root).genesis(author=author, notes=notes)
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"genesis genome created: {dna.genome_id}")
    console.print("status: active")


@dna_group.command("show")
@click.option("--root", type=click.Path(path_type=Path), default=None)
@click.option("--id", "genome_id", default=None, help="Genome id or unambiguous prefix (default: active)")
@click.option("--json", "as_json", is_flag=True, help="Print the full genome as JSON")
def dna_show(root: Optional[Path], genome_id: Optional[str], as_json: bool) -> None:
    """Show the active genome, or a specific one."""
    store = _store(root)
    try:
        dna = _resolve(store, genome_id) if genome_id else store.active()
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    if dna is None:
        raise click.ClickException("no active genome; run `saleha dna init` first")
    if as_json:
        console.print_json(json.dumps(dna.to_dict(), ensure_ascii=False))
    else:
        _print_dna(dna)


@dna_group.command("history")
@click.option("--root", type=click.Path(path_type=Path), default=None)
def dna_history(root: Optional[Path]) -> None:
    """List every stored genome with its status."""
    store = _store(root)
    try:
        entries = store.history()
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    if not entries:
        raise click.ClickException("the DNA store is empty; run `saleha dna init` first")
    table = Table(show_header=True, header_style="bold")
    table.add_column("Version")
    table.add_column("Genome")
    table.add_column("Status")
    table.add_column("Parent")
    table.add_column("Created")
    table.add_column("Notes")
    for entry in entries:
        table.add_row(
            str(entry.version),
            entry.genome_id[:12],
            entry.status,
            entry.parent_id[:8] if entry.parent_id else "-",
            entry.created_at,
            entry.notes or "-",
        )
    console.print(table)


@dna_group.command("stats")
@click.option("--root", type=click.Path(path_type=Path), default=None, help="DNA store root")
@click.option(
    "--history",
    "history_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Task history file (default: the Saleha home history.jsonl)",
)
def dna_stats(root: Optional[Path], history_path: Optional[Path]) -> None:
    """Which genomes actually did the work, and how each one did.

    The counts are read back from the recorded runs, so a genome's rate is
    measured, not remembered. Runs with no verified genome are shown under
    "unattributed" rather than folded into a genome that did not do them.
    """
    from saleha.core.memory.task_history import DEFAULT_HISTORY_PATH, TaskHistory

    history = TaskHistory(str(history_path) if history_path else DEFAULT_HISTORY_PATH)
    stats = history.genome_stats()
    if not stats:
        console.print("No attributed runs yet: nothing to report.")
        return
    store = _store(root)
    statuses: Dict[str, str] = {}
    try:
        for entry in store.history():
            statuses[entry.genome_id] = entry.status
    except DNAError:
        statuses = {}
    table = Table(show_header=True, header_style="bold")
    table.add_column("Genome")
    table.add_column("Runs", justify="right")
    table.add_column("Success", justify="right")
    table.add_column("Failure", justify="right")
    table.add_column("Success rate", justify="right")
    table.add_column("Status")
    for genome_id, bucket in sorted(stats.items()):
        rate = bucket["success_rate"] * 100.0
        table.add_row(
            genome_id[:12],
            str(bucket["total"]),
            str(bucket["success"]),
            str(bucket["failure"]),
            f"{rate:.1f}%",
            statuses.get(genome_id, "-"),
        )
    console.print(table)


@dna_group.command("evolve")
@click.option("--root", type=click.Path(path_type=Path), default=None)
@click.option("--parent", "parent_id", default=None, help="Parent genome (default: active)")
@click.option("--patch", required=True, help="JSON object of section changes, e.g. '{\"persona\":{\"role\":\"...\"}}'")
@click.option("--author", default="saleha")
@click.option("--notes", default="", help="Why this candidate exists")
def dna_evolve(
    root: Optional[Path],
    parent_id: Optional[str],
    patch: str,
    author: str,
    notes: str,
) -> None:
    """Create a candidate genome. Evolution never activates anything."""
    try:
        changes = json.loads(patch)
    except json.JSONDecodeError as exc:
        raise click.ClickException(f"--patch is not valid JSON: {exc}") from exc
    if not isinstance(changes, dict) or not changes:
        raise click.ClickException("--patch must be a non-empty JSON object of section changes")
    store = _store(root)
    try:
        parent = _resolve(store, parent_id) if parent_id else store.active()
        if parent is None:
            raise click.ClickException("no active genome; run `saleha dna init` first")
        candidate = store.evolve(parent.genome_id, changes, author=author, notes=notes)
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"candidate genome created: {candidate.genome_id}")
    console.print(f"parent: {parent.genome_id}")
    console.print("status: candidate (not active)")
    console.print("next: `saleha twin compare --candidate <id> --workspace <dir> -- <command>`")


@dna_group.command("promote")
@click.argument("genome_id")
@click.option("--root", type=click.Path(path_type=Path), default=None)
@click.option("--evidence", required=True, type=click.Path(path_type=Path), help="JSON evidence from a real twin comparison (TwinComparison.as_dict())")
@click.option("--reason", required=True, help="Why this genome is being promoted")
@click.option("--author", default="saleha")
def dna_promote(
    genome_id: str,
    root: Optional[Path],
    evidence: Path,
    reason: str,
    author: str,
) -> None:
    """Activate a candidate using a real evidence record (never empty)."""
    record = _read_json_file(evidence, "evidence")
    store = _store(root)
    try:
        dna = _resolve(store, genome_id)
        store.promote(dna.genome_id, record, author=author, reason=reason)
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"promoted: {dna.genome_id}")
    console.print("status: active")


@dna_group.command("activate")
@click.argument("genome_id")
@click.option("--root", type=click.Path(path_type=Path), default=None)
@click.option("--reason", required=True, help="Why this switch is being made")
@click.option("--author", default="saleha")
def dna_activate(
    genome_id: str,
    root: Optional[Path],
    reason: str,
    author: str,
) -> None:
    """Switch the active genome without twin evidence (manual step, audited)."""
    store = _store(root)
    try:
        dna = _resolve(store, genome_id)
        store.activate(dna.genome_id, author=author, reason=reason)
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"active genome: {dna.genome_id}")
    console.print("recorded in promotions.json with evidence=null")


@dna_group.command("rollback")
@click.option("--root", type=click.Path(path_type=Path), default=None)
@click.option("--reason", required=True, help="Why the rollback is needed")
@click.option("--author", default="saleha")
def dna_rollback(root: Optional[Path], reason: str, author: str) -> None:
    """Reactivate the most recently archived genome."""
    store = _store(root)
    try:
        archived = [entry for entry in store.history() if entry.status == "archived"]
        if not archived:
            raise click.ClickException("no archived genome to roll back to")
        target = archived[-1]
        store.activate(target.genome_id, author=author, reason=reason)
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"rolled back to: {target.genome_id}")


@dna_group.command("verify")
@click.option("--root", type=click.Path(path_type=Path), default=None)
def dna_verify(root: Optional[Path]) -> None:
    """Verify every genome hash, the parent chain and the single active rule."""
    store = _store(root)
    try:
        report = store.verify_chain()
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    console.print(f"checked: {report.checked}")
    console.print(f"valid: {report.is_valid}")
    if report.active_genome_id:
        console.print(f"active: {report.active_genome_id}")
    for error in report.errors:
        console.print(f"error: {error}", style="red")
    if not report.is_valid:
        raise SystemExit(1)


@dna_group.command("selfevolve")
@click.option("--root", type=click.Path(path_type=Path), default=None, help="DNA store root")
@click.option("--patch", required=True, help="JSON object of section changes")
@click.option("--workspace", type=click.Path(exists=True, file_okay=False, path_type=Path), default=Path("."))
@click.option("--parent", "parent_id", default=None, help="Parent genome (default: active)")
@click.option("--timeout", "timeout_s", type=float, default=120.0, show_default=True)
@click.option("--no-promote", is_flag=True, help="Measure the candidate but leave it inactive")
@click.option("--author", default="saleha")
@click.option("--notes", default="", help="Why this candidate exists and what the check proves")
@click.argument("command", nargs=-1, required=True)
def dna_selfevolve(
    root: Optional[Path],
    patch: str,
    workspace: Path,
    parent_id: Optional[str],
    timeout_s: float,
    no_promote: bool,
    author: str,
    notes: str,
    command: tuple,
) -> None:
    """Evolve, measure in the twin, and promote only on a measured pass."""
    try:
        changes = json.loads(patch)
    except json.JSONDecodeError as exc:
        raise click.ClickException(f"--patch is not valid JSON: {exc}") from exc
    if not isinstance(changes, dict) or not changes:
        raise click.ClickException("--patch must be a non-empty JSON object of section changes")
    store = _store(root)
    try:
        parent = _resolve(store, parent_id) if parent_id else None
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc

    result = SelfEvolutionEngine(store).propose(
        changes,
        _check(workspace, command, timeout_s),
        parent_id=parent.genome_id if parent else None,
        author=author,
        notes=notes,
        promote=not no_promote,
    )
    if result.comparison is not None:
        if result.comparison.baseline is not None:
            _print_observation("baseline", result.comparison.baseline)
        if result.comparison.candidate is not None:
            _print_observation("candidate", result.comparison.candidate)
    console.print(
        Panel(
            f"did run: {result.did_run}\n"
            f"measured: {result.measured}\n"
            f"promoted: {result.promoted}\n"
            f"baseline: {result.baseline_id or '-'}\n"
            f"candidate: {result.candidate_id or '-'}\n"
            f"reason: {result.reason}",
            title="self-evolution",
        )
    )
    if not result.did_run:
        raise SystemExit(2)
    if not result.promoted:
        raise SystemExit(1)


def _check(workspace: Path, command: tuple, timeout_s: float) -> TwinCheck:
    return TwinCheck(workspace=workspace, command=command, timeout_s=timeout_s)


def _print_observation(label: str, observation) -> None:
    table = Table(show_header=False)
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("genome", observation.dna_id[:12])
    table.add_row("did run", str(observation.did_run))
    table.add_row("passed", str(observation.passed))
    table.add_row("exit code", "none" if observation.exit_code is None else str(observation.exit_code))
    table.add_row("timed out", str(observation.timed_out))
    table.add_row("duration", f"{observation.duration_s}s")
    if observation.refusal_reason:
        table.add_row("reason", observation.refusal_reason)
    console.print(Panel(table, title=label))
    if observation.stdout_tail.strip():
        console.print("[dim]stdout tail:[/dim]")
        console.print(observation.stdout_tail.strip())
    if observation.stderr_tail.strip():
        console.print("[dim]stderr tail:[/dim]")
        console.print(observation.stderr_tail.strip())


@cli.group("twin")
def twin_group() -> None:
    """Digital Twin: run a real check in a disposable workspace copy."""


@twin_group.command("run")
@click.option("--workspace", type=click.Path(exists=True, file_okay=False, path_type=Path), default=Path("."))
@click.option("--root", type=click.Path(path_type=Path), default=None, help="DNA store root")
@click.option("--dna", "genome_id", default=None, help="Genome id or prefix (default: active)")
@click.option("--timeout", "timeout_s", type=float, default=120.0, show_default=True)
@click.argument("command", nargs=-1, required=True)
def twin_run(
    workspace: Path,
    root: Optional[Path],
    genome_id: Optional[str],
    timeout_s: float,
    command: tuple,
) -> None:
    """Run COMMAND under one genome inside the twin sandbox."""
    store = _store(root)
    try:
        dna = _resolve(store, genome_id) if genome_id else store.active()
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    if dna is None:
        raise click.ClickException("no active genome; run `saleha dna init` first")
    observation = DigitalTwinRunner().run(dna, _check(workspace, command, timeout_s))
    _print_observation("twin run", observation)
    if not observation.did_run:
        raise SystemExit(2)
    if not observation.passed:
        raise SystemExit(1)


@twin_group.command("compare")
@click.option("--workspace", type=click.Path(exists=True, file_okay=False, path_type=Path), default=Path("."))
@click.option("--root", type=click.Path(path_type=Path), default=None, help="DNA store root")
@click.option("--candidate", "candidate_id", required=True, help="Candidate genome id or prefix")
@click.option("--baseline", "baseline_id", default=None, help="Baseline genome id (default: active)")
@click.option("--timeout", "timeout_s", type=float, default=120.0, show_default=True)
@click.option("--promote", is_flag=True, help="Promote the candidate if and only if the twin measured a pass")
@click.option("--reason", default="", help="Promotion reason (required with --promote)")
@click.argument("command", nargs=-1, required=True)
def twin_compare(
    workspace: Path,
    root: Optional[Path],
    candidate_id: str,
    baseline_id: Optional[str],
    timeout_s: float,
    promote: bool,
    reason: str,
    command: tuple,
) -> None:
    """Compare a candidate against the active genome on one real check."""
    store = _store(root)
    try:
        candidate = _resolve(store, candidate_id)
        baseline = _resolve(store, baseline_id) if baseline_id else store.active()
    except DNAError as exc:
        raise click.ClickException(str(exc)) from exc
    if baseline is None:
        raise click.ClickException("no active genome to use as the baseline")
    if promote and not reason.strip():
        raise click.ClickException("--promote requires --reason")

    comparison = DigitalTwinRunner().compare(
        baseline, candidate, _check(workspace, command, timeout_s)
    )
    if comparison.baseline is None:
        console.print(Panel("the twin did not run", title="baseline"))
    else:
        _print_observation("baseline", comparison.baseline)
    if comparison.candidate is None:
        console.print(Panel("the twin did not run", title="candidate"))
    else:
        _print_observation("candidate", comparison.candidate)
    console.print(
        Panel(
            f"did run: {comparison.did_run}\n"
            f"promoted: {comparison.promoted}\n"
            f"regression: {comparison.regression}\n"
            f"reason: {comparison.reason}",
            title="twin comparison",
        )
    )

    if promote:
        if not comparison.promoted:
            raise click.ClickException(
                f"candidate was not promoted: {comparison.reason}"
            )
        try:
            store.promote(
                candidate.genome_id,
                comparison.as_dict(),
                reason=reason,
            )
        except DNAError as exc:
            raise click.ClickException(str(exc)) from exc
        console.print(f"promoted: {candidate.genome_id} (evidence recorded in promotions.json)")

    if not comparison.did_run:
        raise SystemExit(2)
    if not comparison.promoted:
        raise SystemExit(1)
