"""`saleha eval` -- unified benchmark gate with baseline regression check."""

from __future__ import annotations

import json

import click

from saleha.cli.commands import cli


@cli.command(name="eval")
@click.option("--suite", "suites", multiple=True,
              help="Suite to run (repeatable); default runs every registered suite")
@click.option("--model", "-m", default="auto", help="Model under test")
@click.option("--baseline", "baseline", default=None,
              help="Baseline JSON file to compare pass rates against")
@click.option("--update-baseline", "update_baseline", default=None,
              help="Write the measured pass rates to this baseline file")
@click.option("--reports-dir", "reports_dir", default=None,
              help="Directory for the JSON report (default ~/.saleha/evals)")
@click.option("--dry-run", is_flag=True,
              help="Pass --dry-run to suites that support it; tasks are not executed")
@click.option("--list", "list_suites", is_flag=True, help="List available suites and exit")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable report")
def eval_cmd(suites: tuple[str, ...], model: str, baseline: str | None,
             update_baseline: str | None, reports_dir: str | None,
             dry_run: bool, list_suites: bool, as_json: bool) -> None:
    """Run benchmark suites in one gate and fail on a baseline regression."""
    from saleha.core.harness.eval_gate import (
        SUITE_DESCRIPTIONS,
        SUITE_RUNNERS,
        evaluate_gate,
        write_baseline,
    )
    if list_suites:
        for name in sorted(SUITE_RUNNERS):
            click.echo(f"{name}: {SUITE_DESCRIPTIONS.get(name, '')}")
        return
    report = evaluate_gate(
        list(suites) or None,
        model=model,
        baseline=baseline,
        reports_dir=reports_dir,
        dry_run=dry_run,
    )
    if update_baseline:
        if dry_run:
            click.echo("refusing to update baseline from a dry run")
            raise click.exceptions.Exit(1)
        if write_baseline(report, update_baseline):
            click.echo(f"wrote baseline: {update_baseline}")
        else:
            click.echo(f"could not write baseline: {update_baseline}")
            raise click.exceptions.Exit(1)
    if as_json:
        click.echo(json.dumps(report.to_dict(), ensure_ascii=True))
    else:
        for result in report.results:
            if not result.ran:
                click.echo(f"{result.suite}: NOT RUN -- {result.error or 'no reason reported'}")
            else:
                click.echo(f"{result.suite}: {result.passed}/{result.total} "
                           f"({result.pass_rate}%) in {result.seconds:.1f}s")
        for note in report.notes:
            click.echo(f"note: {note}")
        for regression in report.regressions:
            click.echo(f"REGRESSION: {regression}")
        if report.report_path:
            click.echo(f"report: {report.report_path}")
        click.echo("GATE: PASS" if report.ok else "GATE: FAIL")
    if dry_run:
        return
    if not report.ok:
        raise click.exceptions.Exit(1)
