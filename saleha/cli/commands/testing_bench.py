"""Auto-extracted from the former monolithic saleha/cli/commands.py.

Imports `cli` to register commands against the same Click group, and `_cmds`
(the package module itself) so any reference to a lazily-imported name (see
_LAZY_IMPORT_MAP in __init__.py) or a shared helper resolves through the
original module -- this keeps mock.patch("saleha.cli.commands.X") working
for tests that patch those names, and preserves the PEP 562 lazy-loading
behavior for whatever this file's commands use.
"""
import json
import os
from typing import Optional

import click
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from saleha.cli import commands as _cmds
from saleha.cli.commands import cli, console


@cli.command()
@click.argument('code_file', type=click.Path(exists=True))
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def test(code_file: str, as_json: bool) -> None:
    """
    Test code for syntax and security
    
    Example: saleha test my_script.py
    """
    with open(code_file, 'r', encoding='utf-8') as f:
        code = f.read()
    tester = _cmds.TesterAgent()
    if as_json:
        result = tester.test_code(code)
    else:
        console.print(Panel.fit(f'[bold cyan] Testing:[/] {code_file}', title='[bold green]Saleha Tester[/]', border_style='green'))
        with Progress(SpinnerColumn(), TextColumn('[progress.description]{task.description}'), console=console) as progress:
            progress.add_task('[cyan]Testing code...', total=None)
            result = tester.test_code(code)
    if as_json:
        click.echo(json.dumps({'passed': result.passed, 'error_type': result.error_type, 'error_message': result.error_message, 'file': code_file}, ensure_ascii=False))
        if not result.passed:
            raise click.exceptions.Exit(1)
        return
    console.print()
    if result.passed:
        console.print(Panel('[bold green][OK] PASSED[/] - Code is syntactically correct and secure', border_style='green'))
    else:
        console.print(Panel(f'[bold red][FAIL] FAILED[/] - {result.error_type}', border_style='red'))
        # escape(): the reason can contain brackets ("[import-check]") that
        # rich otherwise eats as markup, printing "(pattern: '')".
        from rich.markup import escape
        console.print(f'\n[yellow]Reason:[/] {escape(result.error_message)}')
        # A failed check used to exit 0, so a script or CI step read it as a pass.
        raise click.exceptions.Exit(1)

# Renamed from 'benchmark'. That name is also declared by
# saleha/cli/benchmark_cli.py (the micro-benchmark suite), and Click keeps
# whichever registers last -- so this command, the one that benchmarks an
# Ollama model on coding tasks, could not be invoked at all. It had been
# unreachable since the CLI monolith was split on 2026-09-06. The two do
# genuinely different things, so the fix is to give this one its own name
# rather than delete either. Pinned by test_cli_reachability.py.
@cli.command(name='benchmark-model')
@click.option('--model', '-m', default='auto', help='Ollama model to benchmark')
@click.option('--limit', '-l', default=None, type=int, help='Limit number of test cases')
@click.option('--dry-run', is_flag=True, help='Simulate benchmark run without LLM calls')
@click.option('--json', 'as_json', is_flag=True, help='Output as JSON')
def benchmark_cmd(model: str, limit: int, dry_run: bool, as_json: bool) -> None:
    """
    Benchmark local Ollama models on HumanEval-style coding challenges.
    
    Example: saleha benchmark-model -m qwen2.5-coder:3b
    Example dry run: saleha benchmark-model --dry-run
    """
    from saleha.core.harness.evaluator import evaluator
    with Progress(SpinnerColumn(), TextColumn(f"[cyan]Benchmarking model '{model}'..."), console=console) as progress:
        progress.add_task('bench', total=None)
        score = evaluator.run_benchmark(model=model, limit=limit, dry_run=dry_run)
    if as_json:
        # A dry run executes nothing, so `passed_tasks` stays 0 and
        # `pass_rate` computes to 0.0 -- arithmetically correct, but a script
        # reading this JSON sees a measured 0% rather than "no measurement".
        # The table path below was fixed to say so; this branch returns before
        # reaching it, so it needs the same treatment.
        payload = {
            'model': score.model,
            'total_tasks': score.total_tasks,
            'did_execute': not dry_run,
            'passed_tasks': None if dry_run else score.passed_tasks,
            'pass_rate': None if dry_run else score.pass_rate,
            'avg_latency_sec': None if dry_run else score.avg_latency_sec,
            'task_results': score.task_results,
        }
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    from rich.table import Table
    table = Table(title=f' Saleha Benchmark Report — Model: {score.model}', border_style='green')
    table.add_column('Task ID', style='bold cyan')
    table.add_column('Difficulty', style='dim')
    table.add_column('Passed', style='bold')
    table.add_column('Latency', style='yellow')
    for res in score.task_results:
        # `passed` is None on a dry run -- evaluator.py sets it that way
        # deliberately (pass 51 removed a hardcoded True there). None is
        # falsy, so this used to paint every dry-run row a red FAIL: the
        # engine was made honest and the display kept lying, just in the
        # other direction. A task that never ran neither passed nor failed.
        if res['passed'] is None:
            pass_txt = '[dim]not run[/]'
        else:
            pass_txt = '[green][OK] PASS[/]' if res['passed'] else '[red][FAIL] FAIL[/]'
        table.add_row(res['task_id'], res['difficulty'], pass_txt, f"{res['latency_sec']}s")
    console.print(table)

    # Same reason: pass_rate is computed from a counter that cannot increment
    # when nothing executes, so "0.0%" reads as "the model failed everything"
    # on a run that invoked no model at all.
    if dry_run:
        console.print(Panel(
            f'[bold cyan]Model:[/] {score.model}\n'
            f'[yellow]Nothing was executed (--dry-run), so there is no pass '
            f'rate.[/] {score.total_tasks} task(s) would be attempted.',
            title='[bold yellow]Dry run[/]', border_style='yellow'))
        return
    console.print(Panel(f'[bold cyan]Model:[/] {score.model}\n[bold cyan]Pass@1 Rate:[/] [bold green]{score.pass_rate}%[/] ({score.passed_tasks}/{score.total_tasks} passed)\n[bold cyan]Average Latency:[/] {score.avg_latency_sec}s per task', title='[bold green] Benchmark Summary[/]', border_style='green'))

@cli.command(name='sandbox-selfcheck')
@click.option('--limit', '-l', default=None, type=int, help='Limit number of instances')
@click.option('--list-only', is_flag=True, help='List the instances without executing them')
@click.option('--json', 'as_json', is_flag=True, help='Output as JSON')
def sandbox_selfcheck_cmd(limit: int, list_only: bool, as_json: bool) -> None:
    """Check the sandbox executes known-good code and observes its output.

    This is not a benchmark. The instances are pre-written correct code, no
    model is invoked, and nothing is fixed -- so it measures the executor,
    not the agent. For a real capability measurement run
    `python scripts/measure_real_pass_rate.py`.
    """
    with Progress(SpinnerColumn(), TextColumn('[cyan]Running sandbox self-check...'), console=console) as progress:
        progress.add_task('selfcheck', total=None)
        report = _cmds.sandbox_self_check.run_self_check(limit=limit, list_only=list_only)
    if as_json:
        click.echo(json.dumps({'total_instances': report.total_instances, 'executed_ok': report.executed_ok, 'did_execute': report.did_execute, 'avg_latency_sec': report.avg_latency_sec, 'results': report.results}, ensure_ascii=True))
        return
    from rich.table import Table
    table = Table(title='Sandbox self-check', border_style='cyan')
    table.add_column('Instance ID', style='bold cyan')
    table.add_column('Source', style='dim')
    table.add_column('Executed cleanly', style='bold')
    table.add_column('Latency', style='yellow')
    for r in report.results:
        if r['executed_ok'] is None:
            res_txt = '[dim]not run[/]'
        else:
            res_txt = '[green]yes[/]' if r['executed_ok'] else '[red]NO[/]'
        table.add_row(r['instance_id'], r['repo'], res_txt, f"{r['latency_sec']}s")
    console.print(table)
    if not report.did_execute:
        console.print(Panel('[yellow]Nothing was executed (--list-only), so there is no result.[/]', border_style='yellow'))
        return
    console.print(Panel(f'[bold cyan]Executed cleanly:[/] {report.executed_ok}/{report.total_instances}\n[bold cyan]Average time:[/] {report.avg_latency_sec}s per instance\n[dim]Executor check only -- no model invoked, no bug fixed.[/]', border_style='cyan'))

@cli.command(name='benchmark-local')
@click.option('--model', '-m', default=None, help='Ollama model to benchmark')
@click.option('--limit', '-l', default=None, type=int, help='Limit number of tasks')
@click.option('--preflight', is_flag=True, help='Only check that every test can fail')
@click.option('--suite', type=click.Choice(['local', 'hard']), default='local',
              help='local = 12 easy tasks; hard = 24 train/held-out tasks')
@click.option('--think/--no-think', 'think', default=None,
              help='Reasoning models: --no-think disables the thinking phase. '
                   'Default is the model default; a thinking model with a tight '
                   'budget can time out on every task and that is reported as '
                   'a refusal, not a score.')
@click.option('--repairs', '-r', default=0, type=int,
              help='Max closed-loop agentic self-repair attempts on failing test executions (default: 0).')
@click.option('--docker', is_flag=True,
              help='Execute candidate verification in isolated Docker containers.')
def benchmark_local_cmd(model: str, limit: int, preflight: bool,
                        suite: str, think: Optional[bool], repairs: int,
                        docker: bool = False) -> None:
    """Run Saleha's local task benchmark against a real model.

    Twelve small self-contained problems, each with a test verified to fail
    on wrong code before the run starts. Not SWE-bench, not a leaderboard.
    Measured scores: EVALS.md.

    Example: saleha benchmark-local -m qwen2.5-coder:3b
    Example: saleha benchmark-local -m qwen3.5:4b --no-think
    Example: saleha benchmark-local -m qwen2.5-coder:3b --suite hard
    Example: saleha benchmark-local -m qwen2.5-coder:3b --suite hard --repairs 2
    Example: saleha benchmark-local --preflight --docker
    """
    from saleha.core.harness.real_task_bench import DEFAULT_MODEL
    from saleha.core.harness.swe_leaderboard import local_benchmark

    tasks = None
    suite_name = 'local_tasks'
    if suite == 'hard':
        from saleha.core.harness.hard_task_bench import HARD_TASKS
        tasks = list(HARD_TASKS)
        suite_name = 'hard_tasks'

    if preflight:
        pre = local_benchmark.preflight(tasks, use_docker=docker if docker else None)
        mode = " (in Docker)" if docker else ""
        if pre['usable']:
            console.print(f"[green]All {pre['total_tasks']} tests fail on wrong code{mode}, as they must.[/]")
        else:
            console.print(f"[red]These tests cannot fail, so they measure nothing:[/] {pre['tests_that_cannot_fail']}")
            raise click.exceptions.Exit(1)
        return

    chosen = model or DEFAULT_MODEL
    repair_info = f' [bold magenta](closed-loop repairs: {repairs})[/]' if repairs > 0 else ''
    docker_info = ' [bold cyan](Docker sandbox isolation)[/]' if docker else ''
    console.print(f'[cyan]Running {suite} benchmark against[/] [yellow]{chosen}[/]{repair_info}{docker_info}[cyan]...[/]')

    def _report(outcome):
        mark = '[green]PASS[/]' if outcome.passed else '[red]FAIL[/]'
        err_line = outcome.error.strip().splitlines()[-1] if outcome.error else ''
        detail = f'  {err_line[:70]}' if err_line else ''
        console.print(f'  {outcome.task_id:<24} {mark}  ({outcome.duration_sec}s){detail}')

    run = local_benchmark.run_suite(model=chosen, limit=limit, on_task=_report,
                                    think=think, tasks=tasks, suite=suite_name,
                                    max_repairs=repairs,
                                    use_docker=docker if docker else None)

    if not run.metadata.get('did_run', True):
        console.print(Panel(f'[yellow]Benchmark did not run.[/]\n{run.notes}', border_style='yellow'))
        raise click.exceptions.Exit(1)

    console.print(Panel(
        f'[bold cyan]Passed:[/] {run.solved}/{run.total_tasks}  '
        f'([bold]{run.score_pct:.1f}%[/])\n'
        f'[bold cyan]Model:[/] {run.model}\n'
        f'[dim]Self-contained problems on one machine, each test verified '
        f'to fail on wrong code. Not SWE-bench, not a leaderboard '
        f'position. Scores: EVALS.md[/]',
        border_style='cyan'))


@cli.command(name='benchmark-public')
def benchmark_public_cmd() -> None:
    """Show Saleha's best recorded local score, and published SWE-bench figures.

    The two are reported separately on purpose: Saleha has not run SWE-bench
    Verified, so its local score is not comparable to those figures.

    Example: saleha benchmark-public
    """
    from saleha.core.harness.real_task_bench import scored_swebench_availability
    from saleha.core.harness.swe_leaderboard import local_benchmark

    console.print(local_benchmark.leaderboard_text())
    available, detail = scored_swebench_availability()
    if available:
        console.print(f'\n[green]Scored SWE-bench is available here:[/] {detail}')
    else:
        console.print(f'\n[yellow]Scored SWE-bench cannot run here:[/] {detail}')


@cli.command(name='swe-export')
@click.option('--output', '-o', default='all_preds.jsonl', help='Output JSONL file path')
@click.option('--scorecard', '-s', default='scorecard.md', help='Output markdown scorecard path')
@click.option('--model', '-m', default=None, help='Model to run and tag predictions with')
def swe_export_cmd(output: str, scorecard: str, model: str) -> None:
    """Run the local benchmark and export predictions plus a scorecard.

    The JSONL is in SWE-bench submission format. The scorecard reports the
    run's real numbers and states plainly which benchmark produced them --
    it does not present a local score as a SWE-bench result.

    Example: saleha swe-export -o dist/all_preds.jsonl
    """
    from saleha.core.harness.real_task_bench import DEFAULT_MODEL
    from saleha.core.harness.swe_bench_exporter import SWEBenchExporter
    from saleha.core.harness.swe_leaderboard import local_benchmark

    chosen = model or DEFAULT_MODEL
    console.print(f'[cyan]Running local benchmark for[/] [yellow]{chosen}[/][cyan]...[/]')

    def _report(outcome):
        mark = '[green]PASS[/]' if outcome.passed else '[red]FAIL[/]'
        console.print(f'  {outcome.task_id:<24} {mark}  ({outcome.duration_sec}s)')

    run = local_benchmark.run_suite(model=chosen, on_task=_report)
    exporter = SWEBenchExporter(model_name=chosen)
    jsonl_path = exporter.export_predictions(
        run, output_file=output, task_results=local_benchmark.task_results(run))
    md = exporter.generate_scorecard(run)
    with open(scorecard, 'w', encoding='utf-8') as f:
        f.write(md)

    console.print(f'[green]Predictions written:[/] {jsonl_path}')
    console.print(f'[green]Scorecard written:[/] {os.path.abspath(scorecard)}')
    if run.metadata.get('did_run', True):
        console.print(f'[cyan]Local pass rate:[/] {run.score_pct:.2f}% '
                      f'({run.solved}/{run.total_tasks}) -- not a SWE-bench score.')
    else:
        console.print(f'[yellow]Benchmark did not run:[/] {run.notes}')


@cli.command(name='resolve-issue')
@click.argument('issue_ref')
@click.option('--branch', '-b', default=None, help='Custom branch name')
@click.option('--auto-pr', is_flag=True, help='Open a Pull Request on GitHub')
@click.option('--test-command', default=None,
              help='Command to run as verification, e.g. "pytest -q". '
                   'Without it nothing is verified.')
@click.option('--agent', is_flag=True, help='Run autonomous AgentLoop solver to write and verify the fix')
@click.option('--model', '-m', default='auto', help='Model to use with --agent')
def resolve_issue_cmd(issue_ref: str, branch: str, auto_pr: bool, test_command: str,
                      agent: bool, model: str) -> None:
    """
    Fetch a GitHub issue and create a fix branch with a PR description.

    Pass --agent to have Saleha autonomously investigate, patch, and verify the fix.
    Pass --test-command to have the result reflect a real test run.

    Example: saleha resolve-issue 42 --test-command "pytest -q" --agent
    """
    import shlex

    from saleha.core.github.issue_resolver import issue_resolver
    console.print(f'[bold cyan]Preparing fix branch for:[/] [yellow]{issue_ref}[/]')

    res = issue_resolver.resolve_issue(
        issue_ref=issue_ref,
        branch_name=branch,
        auto_pr=auto_pr,
        test_command=shlex.split(test_command) if test_command else None,
        autonomous=agent,
        model=model,
    )

    if not res.success and res.error:
        console.print(f'[bold red]Failed:[/] {res.error}')
        raise click.exceptions.Exit(1)

    # The old version printed "Issue #N Resolved Successfully!" here on a run
    # that created an empty branch, fabricated a diff and ran no tests. The
    # headline now states what actually happened.
    colour = 'green' if res.tests_passed else (
        'red' if res.tests_passed is False else 'yellow')
    console.print(f'[bold {colour}]{res.summary}[/]')
    console.print(f' Branch: [cyan]{res.branch_name}[/]')
    if res.diff_result:
        console.print(f' Changes: {res.diff_result.change_summary}')
    if res.tests_passed is None:
        console.print(' Tests: [yellow]not run[/]')
    else:
        console.print(f" Tests: "
                      f"[{'green' if res.tests_passed else 'red'}]"
                      f"{'passed' if res.tests_passed else 'FAILED'}[/]")
    if res.pr_result and res.pr_result.pr_url:
        console.print(f' Pull Request: [bold blue]{res.pr_result.pr_url}[/]')
    elif res.pr_result:
        console.print(f' Status: [yellow]{res.pr_result.message}[/]')

    if res.caveats:
        console.print('\n[bold yellow]Not established by this run:[/]')
        for caveat in res.caveats:
            console.print(f'  - {caveat}')

    if res.tests_passed is False:
        raise click.exceptions.Exit(1)


@cli.command(name='agent-bench')
@click.option('--model', '-m', default=None, help='Model to benchmark (e.g. qwen2.5-coder:3b, qwen3.5:4b)')
@click.option('--suite', type=click.Choice(['basic', 'multi-file']), default='basic', show_default=True,
              help='Benchmark suite: basic (16 repo tasks) or multi-file (8 cross-module hard bugs)')
@click.option('--octopus', is_flag=True, help='Enable Octopus multi-model test-time search + reproducer verifier')
@click.option('--limit', '-l', default=None, type=int, help='Limit number of tasks to run')
@click.option('--max-steps', default=15, type=int, help='Max loop steps per task')
@click.option('--timeout', default=300, type=int, help='Per-task timeout in seconds')
@click.option('--fast-path/--no-fast-path', 'fast_path', default=True,
              help='Use TouristSolver fast path before ReAct AgentLoop (matches `saleha agent` default)')
@click.option('--save-report', default=True, is_flag=True, help='Save report to .saleha/benchmarks/latest.md')
@click.option('--json', 'as_json', is_flag=True, help='Output report as JSON')
def agent_bench_cmd(model: Optional[str], suite: str, octopus: bool, limit: Optional[int], max_steps: int,
                    timeout: int, fast_path: bool, save_report: bool, as_json: bool) -> None:
    """Run Saleha's physical repository benchmark (16 tasks with double-gate hidden tests).

    Every task is a miniature multi-file repository with a planted bug. The agent must
    investigate, locate, and patch the bug. Solved is decided exclusively by running
    hidden tests from outside the repository -- never on the agent's claim.

    Example: saleha agent-bench -m qwen2.5-coder:3b
    """
    from saleha.core.harness.agent_bench import AGENT_TASKS, run_bench
    from saleha.core.harness.multi_file_bench import (
        MULTI_FILE_HARD_TASKS,
        run_multi_file_bench,
        run_octopus_bench,
    )
    from saleha.core.harness.real_task_bench import DEFAULT_MODEL

    chosen_model = model or DEFAULT_MODEL
    base_tasks = MULTI_FILE_HARD_TASKS if suite == 'multi-file' else AGENT_TASKS
    tasks = base_tasks[:limit] if limit else base_tasks

    if not as_json:
        console.print(Panel(
            f"[bold cyan][FAST] SALEHA REPO AGENT BENCHMARK[/bold cyan]\n"
            f"Model: [bold yellow]{chosen_model}[/] | Tasks: [bold green]{len(tasks)}[/] | Max steps: {max_steps}\n"
            f"[dim]Physical verification: each task is evaluated by hidden pytest suites outside the repo.[/dim]",
            border_style="cyan"
        ))

    from rich.table import Table
    table = Table(title="Live Task Execution", border_style="cyan")
    table.add_column("Task ID", style="bold white", width=24)
    table.add_column("Result", width=12)
    table.add_column("Claimed", width=10)
    table.add_column("Steps", justify="right", width=8)
    table.add_column("Time", justify="right", width=8)
    table.add_column("Rollbacks", justify="right", width=10)
    table.add_column("Folded", justify="right", width=8)
    table.add_column("Detail", style="dim", width=30)

    def on_task(outcome):
        res_str = "[bold green][OK] PASS[/]" if outcome.solved else "[bold red][FAIL] FAIL[/]"
        claim_str = "[green]Yes[/]" if outcome.agent_claimed else "[dim]No[/]"
        table.add_row(
            outcome.task_id,
            res_str,
            claim_str,
            str(outcome.steps),
            f"{outcome.seconds}s",
            str(outcome.rollbacks_executed),
            str(outcome.observations_folded),
            (outcome.detail or "")[:30],
        )
        if not as_json:
            status_msg = f"{outcome.task_id:<24} {'PASS' if outcome.solved else 'FAIL'} ({outcome.seconds}s, steps={outcome.steps}, rollbacks={outcome.rollbacks_executed}, folded={outcome.observations_folded})"
            console.print(f"  {'[green][OK][/]' if outcome.solved else '[red][/]'} {status_msg}")

    if suite == 'multi-file':
        report = run_multi_file_bench(
            model=chosen_model,
            octopus=octopus,
            tasks=tasks,
            on_task=on_task,
            max_steps=max_steps,
            timeout_sec=float(timeout),
            use_fast_path=fast_path,
        )
    elif octopus:
        report = run_octopus_bench(
            tasks=tasks,
            on_task=on_task,
            timeout_sec=float(timeout),
        )
    else:
        report = run_bench(
            model=chosen_model,
            tasks=tasks,
            on_task=on_task,
            max_steps=max_steps,
            timeout_sec=float(timeout),
            use_fast_path=fast_path,
        )

    if as_json:
        payload = {
            "model": report.model,
            "solved": report.solved,
            "total": len(report.outcomes),
            "pass_rate_pct": report.pass_rate_pct,
            "false_claims": report.false_claims,
            "total_rollbacks": report.total_rollbacks,
            "total_observations_folded": report.total_observations_folded,
            "total_tokens_saved": report.total_tokens_saved,
            "total_seconds": report.total_seconds,
            "refused": report.refused,
            "outcomes": [
                {
                    "task_id": o.task_id,
                    "solved": o.solved,
                    "claimed": o.agent_claimed,
                    "steps": o.steps,
                    "seconds": o.seconds,
                    "detail": o.detail,
                    "tool_counts": o.tool_counts,
                    "rollbacks_executed": o.rollbacks_executed,
                    "observations_folded": o.observations_folded,
                    "tokens_saved": o.tokens_saved,
                }
                for o in report.outcomes
            ]
        }
        click.echo(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    console.print()
    console.print(table)
    summary_color = "green" if report.solved > 0 else "yellow"
    console.print(Panel(
        f"[bold {summary_color}]BENCHMARK SUMMARY[/]\n\n"
        f"• Model: [bold yellow]{report.model}[/]\n"
        f"• Pass@1: [bold {summary_color}]{report.solved}/{len(report.outcomes)} ({report.pass_rate_pct:.1f}%)[/]\n"
        f"• False Success Claims: [bold {'red' if report.false_claims else 'green'}]{report.false_claims}[/]\n"
        f"• Shadow Rollbacks Executed: [bold cyan]{report.total_rollbacks}[/]\n"
        f"• Folded Observations: [bold cyan]{report.total_observations_folded}[/] ({report.total_tokens_saved} tokens saved)\n"
        f"• Total Time: [dim]{report.total_seconds:.1f}s[/]",
        title=" Final Report",
        border_style=summary_color
    ))

    if save_report:
        bench_dir = os.path.join(os.getcwd(), ".saleha", "benchmarks")
        os.makedirs(bench_dir, exist_ok=True)
        report_path = os.path.join(bench_dir, "latest.md")
        with open(report_path, "w", encoding="utf-8") as fh:
            fh.write(report.render_markdown())
        console.print(f"[dim]Report saved to: {report_path}[/dim]")


@cli.command(name='benchmark-eval')
@click.option('--model', default='auto', help='Model to benchmark')
def benchmark_eval_cmd(model: str) -> None:
    """
    Autonomous Benchmark & Evaluation Runner (SiliconCopilot-Eval).
    
    Example: saleha benchmark-eval
    """
    from saleha.core.harness.benchmark_harness import BenchmarkHarness
    console.print(Panel('[bold yellow] Saleha Autonomous Evaluation Benchmark Harness[/bold yellow]', border_style='yellow'))
    with Progress(SpinnerColumn(), TextColumn('[progress.description]{task.description}'), transient=True) as progress:
        progress.add_task(description='Evaluating benchmark task suite...', total=None)
        harness = BenchmarkHarness(model=model)
        summary = harness.run_suite()
    console.print(Markdown(harness.render_markdown(summary)))

@cli.command(name='test-ui')
@click.argument('path', required=True)
def test_ui_cmd(path: str) -> None:
    """
    Autonomous Headless Browser DOM & UI Health Inspector.
    
    Example: saleha test-ui index.html
    """
    from saleha.core.vision.browser_agent import browser_agent
    rep = browser_agent.inspect_file(path)
    col = 'green' if rep.is_ui_valid else 'yellow'
    console.print(Panel(f'[bold {col}] Headless Browser DOM & UI Audit: {path}[/bold {col}]\n{rep.summary}', border_style=col))

@cli.command(name='swebench-eval')
def swebench_eval_cmd() -> None:
    """
    Run standardized SWE-Bench real-world software engineering benchmarks.
    
    Example: saleha swebench-eval
    """
    from saleha.core.harness.swebench_runner import swebench_runner
    rep = swebench_runner.run_benchmark_suite()
    console.print(Panel(f'[bold cyan] SWE-Bench Benchmark Scorecard[/bold cyan]\n{rep.summary}', border_style='cyan'))

@cli.command('solve-issue')
@click.argument('issue_description')
@click.option('--repo', default='Saleha', help='Target repository name')
def solve_issue_cli_cmd(issue_description: str, repo: str) -> None:
    """Autonomously triage, patch, test, and generate a GitHub PR for an issue."""
    from saleha.agents.issue_resolver import issue_resolver
    console.print(f'\n[bold cyan] Autonomous Issue Resolver Bot — Target:[/] [white]{repo}[/]')
    console.print(f'[dim]Analyzing issue report: "{issue_description[:60]}..."[/dim]\n')
    plan = issue_resolver.resolve_issue(issue_description, repo_name=repo)
    if plan.success:
        # This pipeline generates code as a string and never writes it to
        # disk, so nothing was resolved: what finished is a proposed patch
        # plus a PR description. The old headline read "Issue Successfully
        # Resolved", and the test line read "100% Passed" -- a percentage
        # computed nowhere, over a sandbox run of tests this pipeline wrote
        # for its own patch. The PR body itself was corrected earlier; this
        # is the same claim one layer up, in the terminal that prints it.
        console.print(f'[bold green]Patch and PR description generated in {plan.duration_ms}ms[/bold green]')
        console.print(f'  • Issue Reference : [bold yellow]{plan.issue_id}[/]')
        console.print(f'  • Suggested Branch: [bold cyan]{plan.branch_name}[/] [dim](not created)[/]')
        console.print(f"  • Security Audit  : {('[green]PASS (0 CVEs)[/]' if plan.security_clean else '[yellow]Hardened[/]')}")
        console.print(f"  • Generated tests : {('[green]passed in sandbox[/]' if plan.tests_passed else '[red]FAILED[/]')}")
        console.print(' [dim]This repository\'s own test suite was not run.[/]\n')
        console.print(Panel(plan.pr_body_markdown, title='[bold green] Generated GitHub PR Markdown[/]', border_style='green'))
    else:
        console.print('[bold red][FAIL] Failed to resolve issue automatically.[/]')


@cli.command(name='infra-status')
@click.option('--json', 'as_json', is_flag=True, help='Output runtime discovery as JSON')
def infra_status_cmd(as_json: bool) -> None:
    """Inspect local inference stack (Ollama, llama.cpp, vLLM, and GPU VRAM)."""
    from saleha.core.platform.local_backends import discover_local_runtimes

    data = discover_local_runtimes()
    if as_json:
        click.echo(json.dumps(data, ensure_ascii=True, indent=2))
        return
    ol = data['ollama']
    lc = data['llama_cpp']
    vl = data['vllm']
    console.print(Panel(
        f"[bold cyan]Local Inference Stack[/]\n"
        f"• GPU VRAM: {data['gpu'].get('gpus') or data['gpu'].get('detail')}\n"
        f"• Ollama  : live={ol['server_live']} models={len(ol['models'])} ({ol['url']})\n"
        f"• llama.cpp: live={lc['server_live']} cli={bool(lc['llama_cli'])} server_bin={bool(lc['llama_server_bin'])} gguf_conv={lc['gguf_converter_present']}\n"
        f"• vLLM    : live={vl['server_live']} pkg={vl['python_pkg_installed']} ({vl['server_url']})",
        title="Saleha Local Inference Infra",
        border_style="cyan",
    ))


@cli.command(name='train-minimind')
@click.option('--arch', type=click.Choice(['transformer', 'hybrid']), default='hybrid', show_default=True)
@click.option('--preset', type=click.Choice(['nano', 'mini', 'small']), default='nano', show_default=True)
@click.option('--steps', default=20, type=int, show_default=True)
@click.option('--corpus', default=None, help='Path to .txt/.jsonl/.zip training corpus')
@click.option('--compare', is_flag=True, help='Benchmark Standard Transformer vs Saleha Hybrid head-to-head')
def train_minimind_cmd(arch: str, preset: str, steps: int, corpus: Optional[str], compare: bool) -> None:
    """Pretrain a MiniMind Transformer or Saleha DeltaNet+LaCT Hybrid LM from scratch."""
    from dataclasses import asdict

    from saleha.core.training.minimind_trainer import compare_architectures, train_minimind

    if compare:
        res = compare_architectures(preset_name=preset, steps=steps, corpus_path=corpus)
        click.echo(json.dumps({k: asdict(v) for k, v in res.items()}, indent=2))
    else:
        res = train_minimind(arch=arch, preset_name=preset, steps=steps, corpus_path=corpus)
        click.echo(json.dumps(asdict(res), indent=2))


