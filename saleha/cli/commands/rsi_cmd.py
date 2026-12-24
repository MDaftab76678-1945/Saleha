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


@rsi_group.command("bench")
@click.option("--out", "out_path", default=None, type=click.Path(dir_okay=False), help="Optional JSON output path")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_bench_cmd(out_path: Optional[str], as_json: bool) -> None:
    """Run the reproducible local COSMIC-REA + Six-Loop + AIEP benchmark suite."""
    from saleha.core.rsi.benchmark_suite import run_local_benchmark_suite

    target = Path(out_path) if out_path else None
    report = run_local_benchmark_suite(output_json=target)
    if as_json:
        click.echo(json.dumps(report.to_dict(), indent=2, sort_keys=True))
        return

    table = Table(title="Local COSMIC-REA / AIEP Benchmark Suite", safe_box=True)
    table.add_column("Metric", style="bold cyan")
    table.add_column("Measured Result", style="green")
    for key, val in report.to_dict().items():
        table.add_row(key, json.dumps(val) if isinstance(val, dict) else str(val))
    console.print(table)


@rsi_group.command("ledger")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_ledger_cmd(as_json: bool) -> None:
    """Verify the Master Engineering Ledger v0.2 against physical repo files."""
    from saleha.core.rsi.research_ledger import build_default_ledger_v02

    repo_root = Path(__file__).resolve().parents[3]
    reg = build_default_ledger_v02(repo_root)
    if as_json:
        payload = {
            "summary": reg.summary_by_status(),
            "entries": [
                {
                    "id": e.entry_id,
                    "title": e.title,
                    "status": e.status.value,
                    "evidence_level": e.evidence_level.value,
                    "repo_paths": e.repo_paths,
                    "notes": e.notes,
                }
                for e in reg.entries.values()
            ],
        }
        click.echo(json.dumps(payload, indent=2))
        return

    table = Table(title="Master Engineering Ledger v0.2 (File-Verified)", safe_box=True)
    table.add_column("ID", style="cyan bold")
    table.add_column("Workstream", style="white")
    table.add_column("Status", style="green")
    table.add_column("Evidence", style="yellow")
    for e in reg.entries.values():
        table.add_row(e.entry_id, e.title, e.status.value, e.evidence_level.value)
    console.print(table)


@rsi_group.command("architecture")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
@click.option("--gaps", "show_gaps", is_flag=True, help="Show open architecture gaps")
@click.option("--verify", "verify", is_flag=True, help="Exit non-zero when verification fails")
def rsi_architecture_cmd(as_json: bool, show_gaps: bool, verify: bool) -> None:
    """Verify the Master Architecture Register against physical repo files."""
    from saleha.core.architecture.register import build_default_architecture_register

    repo_root = Path(__file__).resolve().parents[3]
    reg = build_default_architecture_register(repo_root)
    verification = reg.verify()

    if as_json:
        click.echo(json.dumps(reg.to_dict(verification), indent=2))
        if verify and not verification.ok:
            raise SystemExit(1)
        return

    if show_gaps:
        table = Table(title="Master Architecture Register: Open Gaps", safe_box=True)
        table.add_column("Gap", style="cyan bold")
        table.add_column("Layer", style="white")
        table.add_column("Status", style="yellow")
        table.add_column("Description", style="white")
        table.add_column("Needed Evidence", style="green")
        for gap in reg.gaps.values():
            table.add_row(
                gap.gap_id,
                gap.layer_id,
                gap.status.value,
                gap.description,
                gap.needed_evidence,
            )
        console.print(table)
        if verify and not verification.ok:
            raise SystemExit(1)
        return

    layers = Table(title="Master Architecture Register: Layers", safe_box=True)
    layers.add_column("Layer", style="cyan bold")
    layers.add_column("Name", style="white")
    layers.add_column("Components", justify="right", style="green")
    for layer in reg.layers.values():
        layers.add_row(
            layer.layer_id,
            layer.name,
            str(len(reg.components_for_layer(layer.layer_id))),
        )
    console.print(layers)

    ideas = Table(title="AIEP-X Research Ideas", safe_box=True)
    ideas.add_column("ID", style="cyan bold")
    ideas.add_column("Idea", style="white")
    ideas.add_column("Evidence", style="yellow")
    for idea in reg.ideas.values():
        ideas.add_row(idea.idea_id, idea.title, idea.evidence.value)
    console.print(ideas)

    checks = Table(title="Architecture Invariants", safe_box=True)
    checks.add_column("Invariant", style="cyan bold")
    checks.add_column("Title", style="white")
    checks.add_column("Result", style="green")
    for check in verification.invariant_checks:
        checks.add_row(
            check.invariant_id,
            check.title,
            "pass" if check.passed else "fail",
        )
    console.print(checks)
    console.print(
        f"Layers: {len(reg.layers)} | Components: {len(reg.components)} | "
        f"Ideas: {len(reg.ideas)} | Harnesses: {len(reg.harnesses)} | "
        f"Retained legacy names: {verification.retained_legacy_names} | "
        f"Verification: {'ok' if verification.ok else 'failed'}"
    )
    for issue in verification.issues:
        console.print(f"[red]Issue:[/] {issue}")
    for missing in verification.missing_required_paths:
        console.print(f"[red]Missing required path:[/] {missing}")
    if verify and not verification.ok:
        raise SystemExit(1)


@rsi_group.command("foundation")
@click.option("--corpus", "corpus_path", default=None, type=click.Path(exists=True, dir_okay=False), help="Training text file (default: AGENTS.md in repo root)")
@click.option("--steps", default=24, type=click.IntRange(1, 500), help="Optimizer steps (default: 24)")
@click.option("--seed", default=0, type=int, help="Deterministic seed (default: 0)")
@click.option("--seq-len", default=16, type=click.IntRange(2, 64), help="Training window length (default: 16)")
@click.option("--output-dir", default=None, type=click.Path(file_okay=False), help="Write tokenizer, checkpoint, and evidence JSON here")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_foundation_cmd(corpus_path: Optional[str], steps: int, seed: int, seq_len: int, output_dir: Optional[str], as_json: bool) -> None:
    """Train and evaluate the AFT foundation reference spec, reporting measured evidence."""
    from saleha.core.aft.foundation_model import (
        default_aft_foundation_spec,
        run_reproducible_training,
    )

    repo_root = Path(__file__).resolve().parents[3]
    source = Path(corpus_path) if corpus_path else repo_root / "AGENTS.md"
    text = source.read_text(encoding="utf-8")
    evidence = run_reproducible_training(
        text=text,
        spec=default_aft_foundation_spec(),
        steps=steps,
        seed=seed,
        seq_len=seq_len,
        output_dir=output_dir,
    )
    payload = {"corpus": str(source), "evidence": evidence.to_dict()}
    if as_json:
        click.echo(json.dumps(payload, indent=2))
    else:
        console.print(
            f"AFT foundation evidence: params={evidence.parameters}, tokens={evidence.tokens_total}, "
            f"baseline_eval_loss={evidence.baseline_eval_loss:.4f} -> "
            f"final_eval_loss={evidence.final_eval_loss:.4f}, "
            f"improved={'yes' if evidence.improved else 'no'}, elapsed={evidence.elapsed_s:.2f}s"
        )
        if evidence.report_path:
            console.print(f"Report: {evidence.report_path}")
            console.print(f"Checkpoint: {evidence.checkpoint_path}")
    if not evidence.improved:
        raise SystemExit(1)


@rsi_group.command("firmware-scan")
@click.option("--file", "-f", "target_file", default=None, type=click.Path(exists=True, dir_okay=False), help="Optional source/config file to scan; defaults to SEC-07 corpus")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_firmware_scan_cmd(target_file: Optional[str], as_json: bool) -> None:
    """Run the SEC-07 static firmware scanner on a file or the synthetic corpus."""
    from saleha.core.security.firmware_corpus import (
        FirmwareStaticScanner,
        default_synthetic_firmware_corpus,
    )

    scanner = FirmwareStaticScanner()
    if target_file:
        content = Path(target_file).read_text(encoding="utf-8", errors="replace")
        findings = scanner.scan_text(content)
        payload = {
            "file": target_file,
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "cwe": f.cwe,
                    "severity": f.severity,
                    "line": f.line_number,
                    "description": f.description,
                }
                for f in findings
            ],
        }
        if as_json:
            click.echo(json.dumps(payload, indent=2))
            return
        console.print(f"Scanned {target_file}: {len(findings)} finding(s)")
        for f in findings:
            console.print(f"  L{f.line_number} [{f.severity}] {f.rule_id} ({f.cwe}): {f.description}")
        return

    rep = scanner.evaluate_corpus(default_synthetic_firmware_corpus())
    payload = {
        "total_fixtures": rep.total_fixtures,
        "true_positives": rep.true_positives,
        "true_negatives": rep.true_negatives,
        "false_positives": rep.false_positives,
        "false_negatives": rep.false_negatives,
        "precision": rep.precision,
        "recall": rep.recall,
        "f1": rep.f1,
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(
        f"SEC-07 synthetic corpus: {rep.total_fixtures} fixtures, "
        f"TP={rep.true_positives}, TN={rep.true_negatives}, "
        f"FP={rep.false_positives}, FN={rep.false_negatives}, F1={rep.f1}"
    )


@rsi_group.command("aiep-run")
@click.option("--objective", "-o", default="Check Python code security via AST", help="Task objective")
@click.option("--file", "-f", "target_file", default=None, type=click.Path(exists=True, dir_okay=False), help="Python file to check")
@click.option("--db", "db_path", default=".saleha/aiep.sqlite", help="SQLite runtime/knowledge DB path")
@click.option("--model", default=None, help="Optional local Ollama model (e.g. qwen2.5-coder:3b)")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_aiep_run_cmd(
    objective: str,
    target_file: Optional[str],
    db_path: str,
    model: Optional[str],
    as_json: bool,
) -> None:
    """Execute one durable IntegratedAIEPPipeline cycle on a real file or snippet."""
    import time

    from saleha.core.aiep.adapters import IntegratedAIEPPipeline, LocalOllamaEngine
    from saleha.core.rsi.problem_state import ProblemState

    code = (
        Path(target_file).read_text(encoding="utf-8", errors="replace")
        if target_file
        else "def safe_add(a: int, b: int) -> int:\n    return a + b\n"
    )
    pipe = IntegratedAIEPPipeline(Path(db_path))
    if model:
        pipe.platform.registry.register(LocalOllamaEngine(model=model))

    ps = ProblemState("cli_ps", objective)
    ps.register_hypothesis("h_main", f"Selected engine satisfies: {objective}", "Verification fails", prior_prob=0.5)
    task_id = f"cli_{int(time.time() * 1000)}"
    try:
        report = pipe.execute_guarded_cycle(
            problem_state=ps,
            hypothesis_id="h_main",
            project_id="saleha_cli",
            task_id=task_id,
            objective=objective,
            output_check=lambda out: bool(out) and (not isinstance(out, dict) or out.get("safe", True)),
            execution_check=lambda out: not isinstance(out, dict) or out.get("syntax_ok", True),
            generalization_check=lambda out: out is not None,
            payload={"code": code, "prompt": f"{objective}\n\n{code[:1500]}"},
        )
    finally:
        pipe.close()

    payload = {
        "task_id": task_id,
        "db_path": db_path,
        "engine_used": report.aiep_outcome.engine_result.engine_id,
        "accepted": report.aiep_outcome.verdict.accepted,
        "task_state": report.aiep_outcome.task.state.value,
        "problem_state_status": report.problem_state_status,
        "problem_state_confidence": report.problem_state_confidence,
        "events_persisted": report.aiep_outcome.events_emitted,
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(
        f"AIEP task {task_id} via {payload['engine_used']}: "
        f"state={payload['task_state']}, accepted={payload['accepted']}, "
        f"confidence={payload['problem_state_confidence']}"
    )


@rsi_group.command("aiep-native")
@click.option("--objective", "-o", required=True, help="Task objective executed by the native AIEP Rust runtime")
@click.option("--title", default="", help="Optional task title (defaults to a clipped objective)")
@click.option("--timeout", default=60.0, type=float, show_default=True, help="Lifecycle timeout in seconds")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_aiep_native_cmd(objective: str, title: str, timeout: float, as_json: bool) -> None:
    """Run one full task lifecycle through the compiled aiep-server binary over HTTP."""
    from saleha.core.aiep.native_runtime import run_native_task

    payload = run_native_task(objective=objective, title=title or None, timeout_s=timeout)
    if as_json:
        click.echo(json.dumps(payload, indent=2))
    elif payload["ok"]:
        console.print(
            f"AIEP native task {payload['task_id']}: status={payload['status']}, "
            f"verified={payload['verified']}, events={len(payload['events'])}, "
            f"audit={payload['audit_count']}, server={payload['server_detail']}"
        )
    else:
        console.print(f"AIEP native task failed: {payload['error']} (server={payload['server_detail']})")
    if not payload["ok"]:
        raise SystemExit(1)


@rsi_group.command("rust-check")
@click.option("--run-tests", is_flag=True, help="Run cargo test -p aor-ck when linker is available")
@click.option(
    "--run-native-tests",
    is_flag=True,
    help="Run cargo test --workspace for the aiep/ workspace when linker is available",
)
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_rust_check_cmd(run_tests: bool, run_native_tests: bool, as_json: bool) -> None:
    """Inspect live Rust workspaces: legacy crate parity and the native aiep/ workspace."""
    from saleha.core.aiep.rust_runtime_bridge import (
        AIEPNativeWorkspaceBridge,
        AIEPRustWorkspaceBridge,
    )

    repo_root = Path(__file__).resolve().parents[3]
    bridge = AIEPRustWorkspaceBridge(repo_root)
    probe = bridge.probe_toolchain()
    parity = bridge.verify_aor_ck_parity()
    test_res = bridge.run_crate_tests("aor-ck") if run_tests else None
    native_bridge = AIEPNativeWorkspaceBridge(repo_root)
    native_crates = native_bridge.inspect_crates()
    native_surfaces = native_bridge.verify_native_surfaces()
    native_test_res = native_bridge.run_workspace_tests() if run_native_tests else None

    payload = {
        "can_link": probe.can_link,
        "detail": probe.detail,
        "aor_ck_parity": parity,
        "cargo_test": (
            {
                "executed": test_res.executed,
                "passed": test_res.passed,
                "exit_code": test_res.exit_code,
                "reason": test_res.reason,
            }
            if test_res is not None
            else None
        ),
        "native": {
            "crates": sorted(native_crates),
            "surfaces": native_surfaces,
            "all_surfaces_present": all(native_surfaces.values()) if native_surfaces else False,
            "cargo_test": (
                {
                    "executed": native_test_res.executed,
                    "passed": native_test_res.passed,
                    "exit_code": native_test_res.exit_code,
                    "reason": native_test_res.reason,
                }
                if native_test_res is not None
                else None
            ),
        },
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(f"Rust toolchain: can_link={probe.can_link} ({probe.detail})")
    console.print(f"aor-ck parity: {sum(parity.values())}/{len(parity)} symbols found")
    if test_res is not None:
        console.print(f"cargo test -p aor-ck: executed={test_res.executed}, passed={test_res.passed} ({test_res.reason})")
    console.print(
        f"aiep/ native workspace: {len(native_crates)} crates, "
        f"surfaces_present={sum(native_surfaces.values())}/{len(native_surfaces)}"
    )
    if native_test_res is not None:
        console.print(
            f"cargo test --workspace (aiep/): executed={native_test_res.executed}, "
            f"passed={native_test_res.passed} ({native_test_res.reason})"
        )


@rsi_group.command("tracks-check")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_tracks_check_cmd(as_json: bool) -> None:
    """Run live checks across NAIF, CQ, RTRH, Nerul Quantum, WS-14, WS-15, and Unified DNA."""
    from saleha.core.enri.digital_dna import ENRIGenome
    from saleha.core.identity.digital_dna import default_sections
    from saleha.core.identity.unified_dna import UnifiedDNAEnvelope
    from saleha.core.research.frontier_tracks_v1 import (
        AIOutcomeEvidenceAnalyzer,
        CQEngine,
        NAIFEngine,
        NerulQuantumSim,
        OutcomeStudyRecord,
        ProvenanceIntegrityEngine,
        RTRHSimulator,
    )
    from saleha.core.rsi.ucis_substrate import CapabilityGene, CapabilityGenome

    naif = NAIFEngine({"accuracy": 1.0, "speed": 1.0})
    naif_score = naif.update({"accuracy": 0.9, "speed": 0.4})
    cq = CQEngine.evaluate(0.9, 0.9, 0.9, [(0.9, True), (0.1, False)])
    rtrh = RTRHSimulator((2.0, 3.0), invariant_fn=sum)
    _, rtrh_ok = rtrh.step(lambda v: (v[0] - 1.0, v[1] + 1.0), 1.0, "cli")
    qsim = NerulQuantumSim(2)
    qsim.h(0)
    qsim.cnot(0, 1)
    ev = AIOutcomeEvidenceAnalyzer()
    ev.add_study(OutcomeStudyRecord("s1", "eng", 50, 0.25, True, True))
    syn = ev.synthesize("eng")
    prov = ProvenanceIntegrityEngine()
    prov.register_claim("c1", "CLI live check", "cli_origin")
    dna = UnifiedDNAEnvelope(
        generation=0,
        identity_sections=default_sections(),
        enri_genome=ENRIGenome(modules=("core",), connections=()),
        capability_genome=CapabilityGenome("g0", 0, [CapabilityGene("id", "identity", "list", "list")]),
    )
    payload = {
        "naif_score": naif_score,
        "cq_quotient": cq.quotient,
        "rtrh_conserved": rtrh_ok,
        "nerul_bell_probs": qsim.probabilities(),
        "ws14_weighted_effect": syn.weighted_effect_size,
        "ws15_integrity_ok": prov.verify_integrity("c1"),
        "unified_dna_integrity_ok": dna.verify_integrity(),
    }
    if as_json:
        click.echo(json.dumps(payload, indent=2))
        return
    console.print(json.dumps(payload, indent=2))


@rsi_group.command("crystal-smoke")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_crystal_smoke_cmd(as_json: bool) -> None:
    """Run live 6-check Crystal Core smoke test with real Python subprocess oracle."""
    from saleha.core.rsi.crystal_engine import check_toolchains, run_python_crystal_smoke

    result = {
        "toolchains": check_toolchains(),
        "smoke": run_python_crystal_smoke(),
    }
    if as_json:
        click.echo(json.dumps(result, indent=2))
        return
    console.print(json.dumps(result, indent=2))


@rsi_group.command("crystal-export")
@click.option("--db", default=".saleha/crystal_rules.sqlite", help="Crystal SQLite DB path")
@click.option("--out", default=".saleha/verified.crystal.json", help="Portable bundle output path")
def rsi_crystal_export_cmd(db: str, out: str) -> None:
    """Export verified Crystal rules and repair lemmas as a SHA-256 bundle."""
    from saleha.core.rsi.crystal_engine import RuleStore

    store = RuleStore(db)
    try:
        digest = store.export_bundle(out)
    finally:
        store.close()
    console.print(f"Exported {out} (sha256={digest[:16]}...)")


@rsi_group.command("crystal-import")
@click.option("--db", default=".saleha/crystal_rules.sqlite", help="Target Crystal SQLite DB path")
@click.option("--bundle", required=True, type=click.Path(exists=True, dir_okay=False), help="Bundle file path")
def rsi_crystal_import_cmd(db: str, bundle: str) -> None:
    """Import a SHA-256 verified Crystal rule bundle into local SQLite store."""
    from saleha.core.rsi.crystal_engine import RuleStore

    store = RuleStore(db)
    try:
        stats = store.import_bundle(bundle)
    finally:
        store.close()
    console.print(json.dumps(stats, indent=2))


@rsi_group.command("showcase")
@click.option("--with-ollama", is_flag=True, help="Also run warmed 3-way Crystal-AST benchmark on local Ollama")
@click.option("--model", default="qwen2.5-coder:3b", help="Local Ollama model for --with-ollama")
@click.option("--out", "out_path", default="scratch/saleha_showcase_receipt.json", help="Receipt JSON path")
@click.option("--skip-cargo", is_flag=True, help="Skip running cargo test -p aor-ck")
@click.option("--json", "as_json", is_flag=True, help="Print machine-readable JSON output")
def rsi_showcase_cmd(
    with_ollama: bool,
    model: str,
    out_path: str,
    skip_cargo: bool,
    as_json: bool,
) -> None:
    """Run the 1-command live sovereign proof across Rust, AST+Z3, Crystal, and guards."""
    from saleha.core.rsi.showcase import run_saleha_showcase

    repo_root = Path(__file__).resolve().parents[3]
    report = run_saleha_showcase(
        repo_root=repo_root,
        with_ollama=with_ollama,
        model=model,
        receipt_path=Path(out_path),
        run_cargo=(not skip_cargo),
    )
    if as_json:
        click.echo(json.dumps(report, indent=2))
        return

    table = Table(title="Saleha Live Sovereign Proof (Zero Cloud)", safe_box=True)
    table.add_column("Stage", style="bold cyan")
    table.add_column("Live Result", style="green")
    s1 = report["stage_1_rust_kernel"]
    s2 = report["stage_2_repo_ast_z3_audit"]
    s3 = report["stage_3_crystal_oracle"]
    s4 = report["stage_4_safety_and_tamper_guards"]
    table.add_row(
        "1. Rust aor-ck Kernel",
        f"symbols={s1['aor_ck_symbols_verified']}, cargo_pass={s1['cargo_test_passed']}",
    )
    table.add_row(
        "2. Real Repo AST + Z3 Audit",
        f"files={s2['files_scanned']}, flags={s2['ast_security_flags']}, z3_safe={s2['divisions_z3_proven_safe']}/{s2['divisions_scanned']}, tokens=0 ({s2['elapsed_ms']}ms)",
    )
    table.add_row(
        "3. Crystal Core Live Oracle",
        f"6/6_ok={s3['all_6_checks_passed']}, tier_a_0_tok={s3['tier_a_zero_tokens']}, bundle={s3['bundle_sha256']}",
    )
    table.add_row(
        "4. Tamper & Safety Guards",
        f"rot={s4['stale_schema_blocked']}, readback={s4['false_success_caught']}, cold_rb={s4['cold_start_rollback_ok']}, tamper={s4['tampered_crystal_rejected']}, merkle={s4['merkle_proof_verified']}",
    )
    if "stage_5_live_ollama_3way" in report:
        d = report["stage_5_live_ollama_3way"]["delta_ast"]
        table.add_row(
            f"5. Ollama 3-Way ({model})",
            f"tokens={d['token_reduction_pct']}% saved, calls={d['llm_call_reduction_pct']}% saved, time={d['time_saved_s']}s saved",
        )
    console.print(table)
    console.print(f"Receipt saved: {out_path} (total={report['total_elapsed_s']}s, cloud_bytes=0)")




