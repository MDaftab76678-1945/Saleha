"""
CLI: `saleha rsi` -- Autonomous Recursive Self-Improvement (RSI) Engine.

Executes closed-loop multi-generational evolution of runtime algorithms and kernels:
- MAP-Elites stepping-stone mutation exploration
- Dual formal SMT equivalence proofs (Z3) and sandbox test execution
- Atomic hotpath promotion via NanosecondAdaptiveKernel
- Cryptographic audit trail logging
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group("rsi")
def rsi_group() -> None:
    """Autonomous Recursive Self-Improvement (RSI) engine commands."""
    pass


@rsi_group.command("run")
@click.option("--file", "-f", "target_file", default=None, type=click.Path(exists=True, dir_okay=False), help="Target Python file containing function to self-improve")
@click.option("--function", "-fn", default="calc", help="Function name to optimize (default: calc)")
@click.option("--generations", "-g", default=3, type=click.IntRange(1, 20), help="Number of evolutionary generations (default: 3)")
@click.option("--tests", "-t", default="", help="Inline test code string or path to test file")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON summary")
def rsi_run_cmd(target_file: Optional[str], function: str, generations: int, tests: str, as_json: bool) -> None:
    """Run an autonomous Recursive Self-Improvement (RSI) campaign on a function."""
    from saleha.core.rsi.rsi_engine import RecursiveSelfImprovementEngine

    source_code = ""
    if target_file:
        source_code = Path(target_file).read_text(encoding="utf-8")
    else:
        # Default representative baseline arithmetic kernel
        source_code = (
            f"def {function}(x):\n"
            f"    # Baseline recursive/arithmetic kernel\n"
            f"    return x + (10 * 5) - (20 // 4)\n"
        )

    test_suite = tests
    if tests and Path(tests).is_file():
        test_suite = Path(tests).read_text(encoding="utf-8")
    elif not test_suite:
        test_suite = (
            f"def run_tests():\n"
            f"    assert {function}(5) == 50\n"
            f"    assert {function}(0) == 45\n"
        )

    if not as_json:
        console.print(
            Panel(
                f"[bold white]Target Function:[/] [cyan]{function}[/]\n"
                f"[bold white]Evolutionary Generations:[/] [magenta]{generations}[/]\n"
                f"[bold white]Verification Gate:[/] [green]Dual SMT Formal Proof (Z3) + Sandbox Execution[/]",
                title="[bold green]Saleha Recursive Self-Improvement (RSI) Engine[/]",
                border_style="green",
                safe_box=True,
            )
        )

    engine = RecursiveSelfImprovementEngine(
        source_code=source_code,
        test_suite=test_suite,
        function_name=function,
    )

    results = engine.run_campaign(generations=generations)

    if as_json:
        payload = {
            "function": function,
            "generations": generations,
            "final_winner_id": engine.active_winner_id,
            "final_code": engine.active_code,
            "results": [
                {
                    "generation": r.generation,
                    "winner_id": r.active_winner_id,
                    "explored": r.total_candidates_explored,
                    "verified": r.verified_candidates_count,
                    "speedup": r.best_speedup_ratio,
                    "promoted": r.promoted_new_winner,
                }
                for r in results
            ],
        }
        click.echo(json.dumps(payload, indent=2))
        return

    table = Table(title="RSI Generational Progression", safe_box=True, show_header=True)
    table.add_column("Gen", style="cyan bold", justify="center")
    table.add_column("Active Winner ID", style="magenta")
    table.add_column("Variants Explored", justify="center")
    table.add_column("Verified Clean", justify="center", style="green")
    table.add_column("Speedup Ratio", justify="right", style="yellow bold")
    table.add_column("Promoted?", justify="center", style="bold")

    for r in results:
        promoted_str = "[bold green]YES[/]" if r.promoted_new_winner else "[dim]NO[/]"
        table.add_row(
            str(r.generation),
            r.active_winner_id,
            str(r.total_candidates_explored),
            str(r.verified_candidates_count),
            f"{r.best_speedup_ratio:.2f}x",
            promoted_str,
        )

    console.print(table)
    console.print(f"\n[bold green]Final Evolved Code ([cyan]{engine.active_winner_id}[/]):[/]")
    console.print(f"```python\n{engine.active_code}\n```")


@rsi_group.command("audit")
@click.option("--limit", "-n", default=10, help="Maximum recent audit records to display (default: 10)")
def rsi_audit_cmd(limit: int) -> None:
    """Display the cryptographic audit ledger of recursive self-improvements."""
    from saleha.core.platform.path_utils import get_saleha_home

    ledger_path = get_saleha_home() / "rsi_audit_ledger.jsonl"
    if not ledger_path.exists():
        fallback_path = Path(".saleha") / "rsi_audit_ledger.jsonl"
        if fallback_path.exists():
            ledger_path = fallback_path
        else:
            console.print("[yellow]No RSI audit records found yet.[/]")
            return

    lines = ledger_path.read_text(encoding="utf-8").strip().splitlines()
    recent = lines[-limit:] if limit > 0 else lines

    table = Table(title="RSI Cryptographic Audit Ledger", safe_box=True, show_header=True)
    table.add_column("Gen", justify="center", style="cyan bold")
    table.add_column("Winner ID", style="magenta")
    table.add_column("Speedup", justify="right", style="yellow")
    table.add_column("Verified / Total", justify="center")
    table.add_column("SHA-256 Digest", style="dim")

    for raw in reversed(recent):
        try:
            entry = json.loads(raw)
            table.add_row(
                str(entry.get("generation", "?")),
                str(entry.get("winner_id", "?")),
                f"{entry.get('speedup_ratio', 1.0):.2f}x",
                f"{entry.get('verified_candidates', 0)}/{entry.get('total_candidates', 0)}",
                entry.get("winner_code_sha256", "")[:16] + "...",
            )
        except Exception:
            pass

    console.print(table)


@rsi_group.command("cosmic")
@click.option("--goal", "-g", default="Implement zero-allocation integer sorting algorithm", help="High-level engineering goal")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON summary")
def rsi_cosmic_cmd(goal: str, as_json: bool) -> None:
    """Execute a COSMIC-REA Recursive Self-Improvement & Meta-Evolution cycle."""
    from saleha.core.harness.code_executor import ExecutionResult
    from saleha.core.rsi.cosmic_rea_engine import CosmicREAEngine, SubtaskSpec

    engine = CosmicREAEngine()

    # Define subtasks for the specified goal
    subtasks = [
        SubtaskSpec(
            subtask_id="st_1_algorithm",
            description=f"Design algorithmic core for {goal} with O(N log N) sorting behavior",
            acceptance_criteria=[
                "Returns a sorted list for unsorted input",
                "Handles empty lists",
            ],
            parent_goal=goal,
        ),
        SubtaskSpec(
            subtask_id="st_2_contract",
            description="Formal boundary condition verification and single-element handling",
            acceptance_criteria=[
                "Handles single element lists",
                "Does not mutate the caller's input list",
            ],
            parent_goal=goal,
        ),
    ]

    candidate_code = (
        "def sort_kernel(arr):\n"
        "    if not arr or len(arr) <= 1:\n"
        "        return list(arr)\n"
        "    return sorted(arr)\n"
    )

    # Real independent physical executor: the assertions below run in a
    # subprocess through CodeExecutor. The previous version returned a
    # hardcoded ExecutionResult(success=True) without executing anything.
    def _execute_test() -> ExecutionResult:
        from saleha.core.harness.code_executor import CodeExecutor

        harness = (
            f"{candidate_code}\n\n"
            "assert sort_kernel([]) == []\n"
            "assert sort_kernel([1]) == [1]\n"
            "assert sort_kernel([3, 1, 2]) == [1, 2, 3]\n"
            "assert sort_kernel([5, -1, 5, 0]) == [-1, 0, 5, 5]\n"
            "source = [3, 1, 2]\n"
            "sort_kernel(source)\n"
            "assert source == [3, 1, 2], 'input list was mutated'\n"
        )
        return CodeExecutor(timeout=10).execute(harness, language="python")

    result = engine.run_evolution_cycle(
        goal=goal,
        subtasks=subtasks,
        candidate_code=candidate_code,
        test_executor_fn=_execute_test,
    )

    if as_json:
        payload = {
            "cycle_id": result.cycle_id,
            "goal": result.goal,
            "promoted": result.promoted,
            "strategy": {
                "id": result.active_strategy.strategy_id,
                "generation": result.active_strategy.generation,
                "mutation_rate": result.active_strategy.mutation_rate,
                "temperature": result.active_strategy.exploration_temperature,
                "score": result.active_strategy.score,
            },
            "sera_evaluation": {
                "rubric_score": result.sera_report.rubric_score,
                "definition_score": result.sera_report.definition_score,
                "criteria_score": result.sera_report.criteria_score,
                "coverage_score": result.sera_report.coverage_score,
                "verdict": result.sera_report.verdict,
                "physical_exit_code": result.sera_report.physical_exit_code,
            },
            "red_team_audit": {
                "passed": result.red_team_report.passed,
                "vulnerabilities": result.red_team_report.vulnerabilities_detected,
                "static_checks_passed": result.red_team_report.static_checks_passed,
            },
            "distributed_coordination": {
                "active_leases": result.active_leases,
                "reconciled_facts": result.global_reconciled_facts,
            },
            "experiment_id": result.experiment_id,
        }
        click.echo(json.dumps(payload, indent=2))
        return

    # Rich formatted output
    table = Table(title="COSMIC-REA Meta-Evolution & Verification Report", safe_box=True)
    table.add_column("Evaluation Dimension", style="bold cyan")
    table.add_column("Score / Status", style="bold")
    table.add_column("Independent Evidence", style="dim")

    verdict_style = "bold green" if result.promoted else "bold red"

    vuln_count = len(result.red_team_report.vulnerabilities_detected)
    table.add_row("SERA Task Decomposition", f"{result.sera_report.rubric_score * 100:.1f}%", f"Def: {result.sera_report.definition_score:.2f}, Crit: {result.sera_report.criteria_score:.2f}, Cov: {result.sera_report.coverage_score:.2f}")
    table.add_row("Independent Physical Test", f"Exit Code {result.sera_report.physical_exit_code}", "Subprocess executed via CodeExecutor (Hinton-Amodei rule)")
    table.add_row("BlueCode Red-Team Audit", "[green]PASS[/green]" if result.red_team_report.passed else "[red]FAIL[/red]", f"{result.red_team_report.static_checks_passed}/{result.red_team_report.static_checks_run} static checks passed, {vuln_count} vulnerabilities found")
    table.add_row("DPBench Deadlock Avoidance", f"{result.active_leases} active lease(s)", "Wait-For Graph cycle check ran during lease acquisition")
    table.add_row("Decrypto Knowledge Reconciliation", f"{result.global_reconciled_facts} facts", "Shared state reconciled from private beliefs")
    table.add_row("Promotion Verdict", f"[{verdict_style}]{result.sera_report.verdict}[/{verdict_style}]", f"Experiment: {result.experiment_id}")

    console.print(table)
    console.print(Panel(
        f"[bold cyan]Cycle ID:[/] {result.cycle_id}\n"
        f"[bold cyan]Active Strategy:[/] {result.active_strategy.strategy_id} (Gen {result.active_strategy.generation}, Mut: {result.active_strategy.mutation_rate}, Temp: {result.active_strategy.exploration_temperature})\n"
        f"[bold cyan]Evolution-of-Evolution:[/] Persistent Knowledge Base updated with experiment evidence\n"
        f"[bold cyan]Final Status:[/] [{'green' if result.promoted else 'red'}]{'PROMOTED TO CODEBASE' if result.promoted else 'REJECTED - STRATEGY MUTATED'}[/]",
        title="[bold green]COSMIC-REA Autonomous Evolution Summary[/bold green]",
        border_style="green",
    ))

