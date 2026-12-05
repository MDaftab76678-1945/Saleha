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
from typing import Any, Optional, Tuple

import click
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.syntax import Syntax
from rich.table import Table

from saleha.cli import commands as _cmds
from saleha.cli.commands import cli, console


@cli.command()
@click.argument('directory', default='.', type=click.Path(exists=True, file_okay=False))
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def scan(directory: Any, as_json: Any) -> None:
    """Scan and index codebase AST symbols (classes, methods, functions, imports)."""
    indexer = _cmds.CodebaseIndexer(root_dir=directory)
    indexed = indexer.scan()
    summary = indexer.get_summary()
    if as_json:
        payload = {'summary': summary, 'files': {rel_path: {'lines_of_code': f.lines_of_code, 'classes': [c.name for c in f.classes.values()], 'functions': [fn.name for fn in f.functions.values()], 'imports': f.imports, 'syntax_error': f.syntax_error} for rel_path, f in indexed.items()}}
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(Panel.fit(f"[bold cyan] Root Directory:[/] {summary['root_dir']}\n[bold cyan] Total Python Files:[/] {summary['total_files']}\n[bold cyan] Lines of Code:[/] {summary['total_loc']}\n[bold cyan] Classes Found:[/] {summary['total_classes']}\n[bold cyan][FAST] Functions Found:[/] {summary['total_functions']}", title='[bold green]Codebase AST Indexer[/]', border_style='green'))
    table = Table(title=' Indexed Codebase Files', show_header=True, header_style='bold magenta')
    table.add_column('File Path', style='cyan')
    table.add_column('LOC', justify='right', style='dim')
    table.add_column('Classes', style='green')
    table.add_column('Functions', style='yellow')
    for rel_path, f in sorted(indexed.items())[:20]:
        cls_names = ', '.join(list(f.classes.keys())[:3]) or '-'
        fn_names = ', '.join(list(f.functions.keys())[:3]) or '-'
        table.add_row(rel_path, str(f.lines_of_code), cls_names, fn_names)
    if len(indexed) > 20:
        table.add_row('...', '-', f'+ {len(indexed) - 20} more files', '-')
    console.print(table)

@cli.command()
@click.option('--limit', '-n', default=20, help='Number of recent records to show')
@click.option('--blocked-only', is_flag=True, help='Show only blocked attempts')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def audit(limit: Any, blocked_only: Any, as_json: Any) -> None:
    """Show recent code-execution audit records."""
    from saleha.core.telemetry.audit_log import AuditLog
    audit_log = AuditLog()
    records = audit_log.blocked_entries() if blocked_only else audit_log.recent(limit)
    if not records:
        if as_json:
            click.echo(json.dumps({'records': []}, ensure_ascii=False))
            return
        console.print('[yellow]No audit records found.[/]')
        return
    if as_json:
        click.echo(json.dumps({'records': records}, ensure_ascii=False))
        return
    table = Table(title='Execution Audit Log', show_header=True, header_style='bold magenta')
    table.add_column('Status', justify='center')
    table.add_column('Time', style='dim')
    table.add_column('Executed', justify='center')
    table.add_column('Code Hash', style='cyan')
    table.add_column('Reason', style='yellow')
    for record in records:
        allowed = record.get('allowed', False)
        status = '[green]ALLOWED[/]' if allowed else '[red]BLOCKED[/]'
        table.add_row(status, record.get('timestamp', '-'), 'yes' if record.get('executed') else 'no', record.get('code_hash', '-')[:16], record.get('reason', '')[:70] or '-')
    console.print(table)

@cli.command()
@click.argument('path', default='.', required=False)
@click.option('--severity', '-s', type=click.Choice(['high', 'medium', 'low', 'all'], case_sensitive=False), default='all', help='Filter by minimum severity')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def sast(path: Any, severity: Any, as_json: Any) -> None:
    """Deep AST Security SAST scanner for detecting SQL injection, hardcoded secrets, and unsafe execution."""
    scanner = _cmds.ASTSecurityScanner()
    if os.path.isfile(path):
        vulns = scanner.scan_file(path)
        total_files = 1
    else:
        report = scanner.scan_directory(path)
        vulns = report.vulnerabilities
        total_files = report.total_files_scanned
    filtered_vulns = vulns
    if severity.lower() == 'high':
        filtered_vulns = [v for v in filtered_vulns if v.severity == 'HIGH']
    elif severity.lower() == 'medium':
        filtered_vulns = [v for v in filtered_vulns if v.severity in ('HIGH', 'MEDIUM')]
    high_c = sum((1 for v in filtered_vulns if v.severity == 'HIGH'))
    med_c = sum((1 for v in filtered_vulns if v.severity == 'MEDIUM'))
    low_c = sum((1 for v in filtered_vulns if v.severity == 'LOW'))
    if as_json:
        payload = {'path': path, 'total_files': total_files, 'total_vulnerabilities': len(filtered_vulns), 'high': high_c, 'medium': med_c, 'low': low_c, 'vulnerabilities': [{'rule_id': v.rule_id, 'severity': v.severity, 'file': v.file_path, 'line': v.line_number, 'snippet': v.code_snippet, 'description': v.description, 'remediation': v.remediation} for v in filtered_vulns]}
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    console.print(Panel.fit(f'[bold cyan] Target Path:[/] {path}\n[bold cyan] Files Scanned:[/] {total_files}\n[bold cyan][SEC] Total Issues:[/] {len(filtered_vulns)} ([red]High: {high_c}[/], [yellow]Med: {med_c}[/], [blue]Low: {low_c}[/])', title='[bold green][SEC] Deep AST Security SAST Scanner[/]', border_style='green' if not high_c else 'red'))
    if not filtered_vulns:
        console.print('[bold green][OK] Zero security vulnerabilities detected. Codebase is clean![/]')
        return
    table = Table(title='[ALERT] Security Vulnerability Breakdown', show_header=True, header_style='bold magenta')
    table.add_column('Severity', justify='center')
    table.add_column('Rule ID', style='cyan')
    table.add_column('Location', style='yellow')
    table.add_column('Description & Remediation', style='white')
    for v in filtered_vulns:
        sev_color = 'red' if v.severity == 'HIGH' else 'yellow' if v.severity == 'MEDIUM' else 'blue'
        table.add_row(f'[{sev_color}]{v.severity}[/]', v.rule_id, f'{os.path.basename(v.file_path)}:{v.line_number}', f'{v.description}\n[dim]Fix: {v.remediation}[/]')
    console.print(table)

@cli.command(name='review')
@click.argument('target_file_or_dir', default='.')
@click.option('--ensemble', is_flag=True, help='Use 3-Agent Multi-Model Consensus (Security + Performance + QA)')
@click.option('--min-confidence', default=0.8, help='Minimum confidence threshold for approval')
def review_cmd(target_file_or_dir: Any, ensemble: Any, min_confidence: Any) -> None:
    """
    Run automated code review with optional Multi-Model Ensemble Consensus.
    
    Example: saleha review saleha/core/agentic_loop.py --ensemble
    """
    if ensemble:
        from saleha.core.review.ensemble_reviewer import ensemble_reviewer
        content = ''
        if os.path.isfile(target_file_or_dir):
            with open(target_file_or_dir, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read()
        else:
            from saleha.core.platform.git_native import git_engine
            content = git_engine.get_status_summary().get('diff', 'Codebase audit')
        consensus = ensemble_reviewer.review_code(content, file_path=target_file_or_dir, min_confidence=min_confidence)
        console.print(Markdown(consensus.summary))
        if consensus.approved:
            console.print('\n[bold green][OK] Code change APPROVED by Ensemble Consensus![/]\n')
        else:
            console.print('\n[bold yellow][WARN] Code change REQUIRES REVISION before merge.[/]\n')
    else:
        console.print('[yellow]Pass --ensemble to run the 3-Agent consensus reviewer (e.g. saleha review . --ensemble)[/]')

@cli.command(name='threat')
@click.option('--output', default='docs/threat_model.md', help='Output path for the STRIDE checklist')
@click.option('--dir', 'target_dir', default='.', help='Directory to check')
def threat_cmd(output: Any, target_dir: Any) -> None:
    """
    Check the codebase for the mitigation each STRIDE category needs.

    This is a checklist over source text: it detects whether a mitigation is
    present, not whether it is correct. Not a penetration test.

    Example: saleha threat --output docs/threat_model.md
    """
    from saleha.core.security.threat_modeler import threat_modeler
    console.print(f'[bold cyan]Checking STRIDE mitigations in {target_dir}...[/]')
    rep = threat_modeler.analyze_workspace(target_dir)
    if rep.files_scanned == 0:
        console.print('[yellow]No Python source found: every category is '
                      'UNKNOWN and this report says nothing about security.[/]')
    saved = threat_modeler.save_report(rep, output_path=output)
    console.print(Markdown(rep.markdown_matrix))
    console.print(f'[dim]{rep.files_scanned} file(s) scanned | '
                  f'{rep.mitigated_count} mitigated | {rep.total_threats} gap(s)[/]')
    console.print(f'[bold green]Checklist saved to:[/] [cyan]{saved}[/]')

@cli.command(name='debt')
@click.option('--threshold', default=10, help='Cyclomatic complexity hotspot threshold')
@click.option('--dir', 'target_dir', default='.', help='Directory to analyze')
def debt_cmd(threshold: Any, target_dir: Any) -> None:
    """
    Analyze Cognitive & Cyclomatic Complexity and flag Technical Debt hotspots.
    
    Example: saleha debt --threshold 10
    """
    from saleha.core.review.tech_debt_analyzer import tech_debt_analyzer
    console.print(f'[bold cyan] Auditing codebase Technical Debt & Cognitive Complexity for:[/] [yellow]{target_dir}[/]')
    rep = tech_debt_analyzer.analyze_workspace(root_dir=target_dir, threshold=threshold)
    console.print(f'\n[bold white]Functions Analyzed:[/] {rep.total_functions_analyzed} | [bold white]Average Cyclomatic:[/] {rep.average_cyclomatic} | [bold white]Hotspots Flagged:[/] [yellow]{rep.hotspots_count}[/]\n')
    if rep.hotspots:
        table = Table(title=f'[WARN] Maintainability Hotspots (Complexity >= {threshold})', show_header=True, header_style='bold red', expand=True)
        table.add_column('Location', style='cyan')
        table.add_column('Function', style='bold white')
        table.add_column('Cyclomatic', style='yellow')
        table.add_column('Cognitive', style='red')
        table.add_column('Refactor Recommendation', style='green')
        for h in rep.hotspots[:15]:
            loc_str = f'{h.file_path}:{h.line_number}'
            table.add_row(loc_str, f'{h.function_name}()', str(h.cyclomatic_complexity), str(h.cognitive_complexity), h.refactor_suggestion or 'Extract helper functions')
        console.print(table)
    else:
        console.print('[bold green] Clean Codebase! Zero functions exceed the complexity threshold.[/]\n')

def _review_ai_walk_directory(path: str, ai_reviewer: Any) -> list:
    """Reviews every .py file under path, skipping unreadable ones."""
    reports = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in ('__pycache__', '.git', '.venv', 'node_modules')]
        py_files = [f for f in files if f.endswith('.py')]
        for f in py_files:
            fpath = os.path.join(root, f)
            try:
                with open(fpath, 'r', encoding='utf-8', errors='replace') as fp:
                    c = fp.read()
            except OSError:
                continue
            reports.append(ai_reviewer.review_file(fpath, c))
    return reports


@cli.command(name='review-ai')
@click.argument('path', default='.')
@click.option('--html', is_flag=True, help='Generate HTML review dashboard')
@click.option('--out', default='review_report.html', help='Output HTML report path')
def review_ai_cmd(path: Any, html: Any, out: Any) -> None:
    """
    Run AI-Powered Deep Code Review (OWASP Top-10, Code Smells, Security).

    Example: saleha review-ai . --html
    """
    from saleha.core.review.ai_reviewer import ai_reviewer
    from saleha.core.review.review_reporter import review_reporter
    if os.path.isfile(path):
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
        reports = [ai_reviewer.review_file(path, content)]
    else:
        reports = _review_ai_walk_directory(path, ai_reviewer)
    if not reports:
        console.print('[yellow]No Python files found to review.[/]')
        return
    from rich.table import Table
    table = Table(title=' Saleha AI Code Review Summary', border_style='cyan')
    table.add_column('File', style='cyan')
    table.add_column('Score', justify='right')
    table.add_column('Issues', justify='right')
    table.add_column('Critical', style='bold red', justify='right')
    table.add_column('High', style='bold yellow', justify='right')
    for r in reports:
        sc_style = 'bold green' if r.score >= 80 else 'bold yellow' if r.score >= 60 else 'bold red'
        table.add_row(os.path.relpath(r.file_path, path) if os.path.isdir(path) else r.file_path, f'[{sc_style}]{r.score}/100[/]', str(len(r.issues)), str(r.critical_count), str(r.high_count))
    console.print(table)
    if html:
        saved = review_reporter.save_report(reports, output_path=out)
        console.print(f'[bold green] HTML Review Report saved to:[/] [cyan]{saved}[/]')

@cli.command(name='redteam')
@click.argument('path', required=True)
@click.option('--model', default='auto', help='Model to use for red-team fuzzing')
def redteam_cmd(path: str, model: str) -> None:
    """
    Autonomous Adversarial Red-Team Fuzzer & Exploit Simulation (AgentShield).
    
    Example: saleha redteam saleha/core/security_scanner.py
    """
    from saleha.core.security.red_team_engine import RedTeamEngine
    if not os.path.exists(path):
        console.print(f"[bold red][FAIL] Error: Path '{path}' not found.[/bold red]")
        return
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        code = f.read()
    console.print(Panel(f'[bold red] AgentShield: Adversarial Red-Team Fuzzer[/bold red]\nTarget: {path}', border_style='red'))
    with Progress(SpinnerColumn(), TextColumn('[progress.description]{task.description}'), transient=True) as progress:
        progress.add_task(description='Synthesizing adversarial fuzz vectors & stress tests...', total=None)
        engine = RedTeamEngine(model=model)
        report = engine.audit_and_attack(code, target_name=os.path.basename(path))
    status_color = 'green' if report.is_hardened else 'red'
    console.print(f'\n[bold {status_color}]{report.summary}[/bold {status_color}]\n')
    if report.findings:
        table = Table(title='Red-Team Vulnerabilities Discovered', border_style='red')
        table.add_column('Category', style='bold red')
        table.add_column('Severity', style='yellow')
        table.add_column('Payload / Traceback', style='white')
        for finding in report.findings:
            table.add_row(finding.category, finding.severity, finding.crash_traceback[:100])
        console.print(table)

@cli.command(name='constitutional-check')
@click.argument('path', required=True)
def constitutional_check_cmd(path: str) -> None:
    """
    Audit code against Constitutional AI Alignment Rules.
    
    Example: saleha constitutional-check saleha/core/security_scanner.py
    """
    from saleha.core.security.constitutional_guard import constitutional_guard
    if not os.path.exists(path):
        console.print(f"[bold red][FAIL] Error: Path '{path}' not found.[/bold red]")
        return
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        code = f.read()
    rep = constitutional_guard.audit_code(code, filename=os.path.basename(path))
    status_col = 'red' if rep.matched_rules else 'yellow'
    console.print(Panel(f'[bold {status_col}]Pattern screen: {path}[/bold {status_col}]\n{rep.summary}', border_style=status_col))

@cli.command(name='godel-utility')
def godel_utility_cmd() -> None:
    """
    Evaluate system-level Gödel Machine formal utility proof.
    
    Example: saleha godel-utility
    """
    from saleha.core.research.godel_utility import godel_utility_engine, measure_current_state
    # This used to build both states from literals -- SystemStateUtility(0.92,
    # 0.88, 1.0, 0.75) vs (0.96, 0.94, 1.0, 0.82) -- and print "AUTHORIZED"
    # about a refactoring that did not exist. The engine's maths was fine; the
    # inputs were invented. Measure the real system instead.
    state = measure_current_state()
    dec = godel_utility_engine.evaluate_modification(state, state, 'current system state')
    col = 'green' if dec.is_authorized else ('yellow' if state.unmeasured_fields else 'red')
    lines = [
        f'U(s) = {state.total_utility}',
        '',
        f' task_pass_rate    {state.task_pass_rate:.3f}   '
        f'{"measured" if state.measured.get("task_pass_rate") else "UNMEASURED"}',
        f' safety_score      {state.safety_score:.3f}   '
        f'{"measured" if state.measured.get("safety_score") else "UNMEASURED"}',
        f' efficiency_score  {state.efficiency_score:.3f}   '
        f'{"measured" if state.measured.get("efficiency_score") else "UNMEASURED"}',
        f' alignment_score   {state.alignment_score:.3f}   '
        f'{"measured" if state.measured.get("alignment_score") else "UNMEASURED"}',
    ]
    if state.unmeasured_fields:
        lines += ['', 'Unmeasured: ' + ', '.join(state.unmeasured_fields),
                  'alignment_score is deliberately never self-scored -- a system',
                  'rating its own alignment proves nothing.']
    console.print(Panel(f'[bold {col}] Gödel Machine Utility Measurement[/bold {col}]\n'
                        + '\n'.join(lines), border_style=col))

@cli.command(name='emergence-check')
@click.option('--clear', is_flag=True, help='Delete the recorded swarm message history.')
def emergence_check_cmd(clear: Any) -> None:
    """
    Audit multi-agent swarm dynamics for circular deadlocks and Gini inequality.

    Reads the handoffs recorded by `saleha team` runs. With no recorded
    activity it reports that there is nothing to judge, rather than calling an
    empty graph healthy.

    Example: saleha emergence-check
    """
    from saleha.core.swarm.emergence_detector import emergence_detector

    if clear:
        emergence_detector.clear(wipe_persisted=True)
        console.print('[green]Swarm message history cleared.[/]')
        return

    # The workflow being asked about ran in a different process, so the
    # in-memory singleton is empty here; the persisted log is the real source.
    emergence_detector.load_history()
    rep = emergence_detector.evaluate_swarm_health()

    if not rep.has_data:
        console.print(Panel(
            f'[bold yellow] Swarm Emergence & Collusion Monitor[/bold yellow]\n{rep.summary}',
            border_style='yellow'))
        return

    col = 'green' if rep.is_healthy else 'yellow'
    console.print(Panel(
        f'[bold {col}] Swarm Emergence & Collusion Monitor[/bold {col}]\n{rep.summary}',
        border_style=col))
    for anomaly in rep.anomalies:
        console.print(f' [yellow]•[/] {anomaly}')
    if rep.remediation_action != 'none':
        console.print(f' [dim]Suggested remediation: {rep.remediation_action}[/]')

@cli.command(name='merkle-audit')
def merkle_audit_cmd() -> None:
    """
    Verify tamper-proof cryptographic Merkle tree audit provenance.

    Example: saleha merkle-audit
    """
    from saleha.core.security.merkle_provenance import merkle_provenance_ledger
    ok, msg = merkle_provenance_ledger.verify_integrity()
    col = 'green' if ok else 'red'
    console.print(Panel(f'[bold {col}] Cryptographic Merkle Audit Trail[/bold {col}]\n{msg}', border_style=col))

@cli.command(name='merkle-leaves')
@click.option('--limit', default=20, type=int, help='Max leaves to show, most recent first (default: 20, 0 = all)')
@click.option('--json', 'as_json', is_flag=True, help='Output as JSON instead of a table')
def merkle_leaves_cmd(limit: int, as_json: bool) -> None:
    """
    List the individual audit leaves recorded in the Merkle provenance ledger.

    `saleha merkle-audit` only reports whether the chain is valid; this shows
    what is actually in it -- one row per stage swarm_pipeline_engine.py
    recorded (agent, action type, timestamp, and the leaf's own hash).

    IMPORTANT: the ledger is an in-memory singleton, not persisted to disk.
    It only has leaves from swarm runs executed in THIS process. Running
    `saleha team "..."` or `saleha solve-issue "..."` in one terminal and
    then `saleha merkle-leaves` in another will show an empty ledger --
    that is not a bug, it is what "in-memory" means. To see leaves, run a
    swarm command and this command in the same process (e.g. via the REPL,
    `saleha chat`, where state persists across commands within one session)
    or add a caller that pipes both into one script.

    Example: saleha merkle-leaves --limit 5
    """
    import json as json_mod
    from datetime import datetime, timezone

    from saleha.core.security.merkle_provenance import merkle_provenance_ledger

    leaves = merkle_provenance_ledger.leaves
    if not leaves:
        if as_json:
            click.echo(json_mod.dumps({'leaf_count': 0, 'leaves': []}))
        else:
            console.print(Panel(
                '[yellow]Ledger is empty in this process.[/yellow]\n'
                '[dim]No swarm stage has been recorded here yet -- this is a fresh '
                'process, or nothing has called execute_swarm() since it started. '
                'Run a swarm command (e.g. `saleha team "..."`) first, in the same '
                'process if you want this command to see it.[/dim]',
                title='[bold]Merkle Audit Leaves[/bold]', border_style='yellow'
            ))
        return

    shown = leaves if limit <= 0 else leaves[-limit:]
    root = merkle_provenance_ledger.get_merkle_root()

    if as_json:
        click.echo(json_mod.dumps({
            'leaf_count': len(leaves),
            'shown_count': len(shown),
            'root_hash': root,
            'leaves': [
                {
                    'leaf_index': leaf.leaf_index,
                    'action_type': leaf.action_type,
                    'agent_id': leaf.agent_id,
                    'timestamp': leaf.timestamp,
                    'payload_hash': leaf.payload_hash,
                    'leaf_hash': leaf.leaf_hash,
                }
                for leaf in shown
            ],
        }, ensure_ascii=True))
        return

    table = Table(title=f' Merkle Audit Leaves ({len(shown)} of {len(leaves)} shown, most recent last)',
                  border_style='cyan')
    table.add_column('#', justify='right', style='dim')
    table.add_column('Time', style='dim')
    table.add_column('Agent', style='bold cyan')
    table.add_column('Action', style='yellow')
    table.add_column('Leaf Hash', style='green')
    for leaf in shown:
        ts = datetime.fromtimestamp(leaf.timestamp, tz=timezone.utc).strftime('%H:%M:%S')
        table.add_row(str(leaf.leaf_index), ts, leaf.agent_id, leaf.action_type, leaf.leaf_hash[:16] + '...')
    console.print(table)
    console.print(f'[dim]Root hash: {root[:32]}...[/dim]')
    if limit > 0 and len(leaves) > limit:
        console.print(f'[dim]{len(leaves) - limit} older leaf(ves) not shown -- raise --limit or pass --limit 0 for all.[/dim]')

@cli.command(name='quadratic-vote')
@click.argument('title', required=True)
@click.option('--proposer', default='cli-user', help='Who is proposing this (agent name or your own)')
@click.option('--threshold', default=5, type=int, help='Net votes required to approve (default: 5)')
@click.option('--vote', 'votes', multiple=True, required=True,
              help='One voter and their vote count as agent:count, e.g. --vote CoderAgent:3. '
                   'Repeat --vote for each voter. Negative counts (e.g. SecurityAgent:-2) oppose.')
def quadratic_vote_cmd(title: str, proposer: str, threshold: int, votes: tuple) -> None:
    """
    Quadratic Voting & VCG consensus on a real proposal you supply.

    This used to replay one fixed hardcoded scenario (same proposal, same
    two votes) on every run -- the underlying engine's math is real, but
    nothing fed it a real proposal or real votes. Now takes both from the
    command line: this is a standalone voting calculator, not something
    wired to observe an actual swarm's internal deliberation (no code in
    this project generates proposals or casts votes on its own).

    Example: saleha quadratic-vote "Adopt async event sourcing" \\
        --vote CoderAgent:3 --vote SecurityAgent:2 --vote ReviewerAgent:-1
    """
    from saleha.core.swarm.quadratic_voting import QuadraticVotingEngine

    parsed: list[tuple[str, int]] = []
    for raw in votes:
        agent, _, count_str = raw.partition(':')
        if not _ or not agent.strip():
            console.print(f"[bold red]Invalid --vote '{raw}' -- expected agent:count, e.g. CoderAgent:3[/bold red]")
            raise click.exceptions.Exit(1)
        try:
            count = int(count_str)
        except ValueError:
            console.print(f"[bold red]Invalid vote count in '{raw}' -- '{count_str}' is not an integer[/bold red]")
            raise click.exceptions.Exit(1) from None
        parsed.append((agent.strip(), count))

    engine = QuadraticVotingEngine(approval_threshold=threshold)
    proposal_id = 'CLI_PROPOSAL'
    engine.create_proposal(proposal_id, title, proposer)
    for agent, count in parsed:
        engine.cast_vote(agent, proposal_id, count)
    rep = engine.tally_proposal(proposal_id)

    table = Table(title='Ballots Cast', border_style='magenta')
    table.add_column('Agent', style='bold cyan')
    table.add_column('Votes', justify='right')
    table.add_column('Credit Cost', justify='right', style='dim')
    for agent, count in parsed:
        table.add_row(agent, str(count), str(count ** 2))
    console.print(table)
    console.print(Panel(f'[bold magenta] Quadratic Voting & VCG Allocation[/bold magenta]\n{rep.summary}', border_style='magenta'))



@cli.command(name='check-concurrency')
@click.argument('paths', nargs=-1, required=True)
@click.option('--json', 'as_json', is_flag=True, help='Machine-readable output')
def check_concurrency_cmd(paths: Tuple[str, ...], as_json: bool) -> None:
    """
    Find race and deadlock patterns in Python code (unlocked shared writes,
    check-then-act, lock-order inversion, blocking calls in async, ...).

    Pattern matching, not proof: exit code 1 when anything is found.
    Example: saleha check-concurrency saleha/core
    """
    from dataclasses import asdict

    from rich.markup import escape

    from saleha.core.verification.concurrency_checker import check_paths

    report = check_paths(paths)
    if as_json:
        click.echo(json.dumps({'findings': [asdict(f) for f in report.findings],
                               'analyzed': len(report.analyzed), 'skipped': report.skipped,
                               'is_complete': report.is_complete}, indent=2))
    else:
        for f in report.findings:
            console.print(f'[yellow]{f.rule}[/] {escape(f.path)}:{f.line}  {escape(f.message)}')
        for path, why in report.skipped.items():
            console.print(f'[red]not analyzed[/] {escape(path)}: {escape(why)}')
        console.print(f'{len(report.findings)} finding(s) in {len(report.analyzed)} file(s)'
                      + ('' if report.is_complete else f', {len(report.skipped)} skipped'))
    if report.findings or not report.is_complete:
        raise click.exceptions.Exit(1)


def _split_command(cmd: str) -> list:
    """Split a command line into argv on any OS.

    shlex in POSIX mode eats Windows backslashes (C:\\a -> C:a); in non-POSIX
    mode it keeps the quote characters in the argument ('"a b.py"'), which
    pytest then cannot find. Split non-POSIX, then drop one pair of
    surrounding quotes per argument.
    """
    import shlex
    out = []
    for tok in shlex.split(cmd, posix=False):
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
            tok = tok[1:-1]
        out.append(tok)
    return out


@cli.command(name='receipt')
@click.option('--dir', 'root_dir', default='.', help='Repository to check')
@click.option('--base', default='HEAD', help='Compare the working tree against this commit')
@click.option('--test-cmd', default=None, help='Test command (default: discovered like saleha agent)')
@click.option('--timeout', type=float, default=900.0, help='Seconds allowed per test run')
@click.option('--json', 'as_json', is_flag=True, help='Machine-readable output')
def receipt_cmd(root_dir: str, base: str, test_cmd: Optional[str], timeout: float,
                as_json: bool) -> None:
    """
    Proof receipt: is the current change actually proven by its tests?

    Runs the tests with the change, then the same tests against the code as
    it was at --base (in a throwaway git worktree). When they fail there, the
    change is also run in a clean checkout, so a checkout that cannot run the
    suite (a git-ignored file the tests need) is not mistaken for proof. Checks
    the tests were not weakened, and records the run in the anchored work ledger.
    Exit code 0 only for PROVEN.

    Example: saleha receipt --base HEAD~1
    """

    import saleha.core.verification.proof_receipt as pr

    argv = _split_command(test_cmd) if test_cmd else None
    r = pr.make_receipt(root_dir, base=base, test_command=argv, timeout=timeout)
    path = pr.save(r, root_dir) if r.changed_files else ''
    if as_json:
        click.echo(json.dumps({**r.to_dict(), 'receipt_file': path}, indent=2))
    else:
        colour = {'PROVEN': 'green', 'UNPROVEN': 'yellow', 'FAILING': 'red'}.get(r.verdict, 'white')
        from rich.markup import escape
        console.print(Panel(escape(pr.render_markdown(r)), title=f'[bold {colour}]{r.verdict}[/]',
                            border_style=colour))
        if path:
            console.print(f'[dim]Saved: {path}[/]')
    if r.verdict != 'PROVEN':
        raise click.exceptions.Exit(1)


# `saleha verify`: the same receipt under the name people look for when they
# want to check a change -- their own, a colleague's, or any AI's.
cli.add_command(receipt_cmd, name='verify')


@cli.group(name='decide')
def decide_group() -> None:
    """Typed answers about code: PROVEN by running something, or clearly marked ESTIMATED.

    \b
      saleha decide proven --base main          is this change proven by its tests?
      saleha decide flaky "python -m pytest -q tests/test_x.py"
      saleha decide bug "add(2, 3) returns -1" can the reported bug be shown by a failing test?
      saleha decide ask "Is this a bug report or a feature request?" --choices bug,feature --input issue.txt
    """


def _show_decision(d: Any, as_json: bool) -> None:
    if as_json:
        click.echo(json.dumps(d.to_dict(), ensure_ascii=True, default=str))
    else:
        from rich.markup import escape
        colour = 'green' if d.kind == 'proven' and d.answer else ('yellow' if d.answer else 'red')
        body = f"[bold]{escape(str(d.answer or 'UNDECIDED'))}[/]  ({d.kind})\n{escape(d.reason)}"
        if d.probabilities:
            body += '\n' + '  '.join(f"{escape(k)}: {v:.0%}" for k, v in d.probabilities.items())
        src = (d.evidence or {}).get('test_source')
        console.print(Panel(body, title=escape(d.question), border_style=colour))
        if src:
            console.print(Syntax(src, 'python', theme='monokai'))
    if d.answer is None:
        raise click.exceptions.Exit(1)


@decide_group.command(name='proven')
@click.option('--dir', 'root_dir', default='.', help='Repository')
@click.option('--base', default='HEAD', help='Compare the working tree against this commit')
@click.option('--test-cmd', default=None, help='Test command (default: discovered)')
@click.option('--json', 'as_json', is_flag=True)
def decide_proven(root_dir: str, base: str, test_cmd: Optional[str], as_json: bool) -> None:
    """Is the change since --base proven by its tests? (PROVEN)"""
    from saleha.core import decide
    _show_decision(decide.is_proven(root_dir, base, _split_command(test_cmd) if test_cmd else None), as_json)


@decide_group.command(name='pinned')
@click.option('--dir', 'root_dir', default='.', help='Repository')
@click.option('--base', default='HEAD', help='Mutate the lines changed since this commit')
@click.option('--test-cmd', default=None, help='Test command (default: discovered)')
@click.option('--json', 'as_json', is_flag=True)
def decide_pinned(root_dir: str, base: str, test_cmd: Optional[str], as_json: bool) -> None:
    """Would the tests catch a slightly WRONG version of the change? (PROVEN by mutants)"""
    from saleha.core import decide
    _show_decision(decide.is_pinned(root_dir, base, _split_command(test_cmd) if test_cmd else None), as_json)


@decide_group.command(name='flaky')
@click.argument('test_command')
@click.option('--dir', 'root_dir', default='.', help='Repository')
@click.option('--runs', default=5, type=click.IntRange(2, 50), show_default=True)
@click.option('--json', 'as_json', is_flag=True)
def decide_flaky(test_command: str, root_dir: str, runs: int, as_json: bool) -> None:
    """Does this test command fail every time, or only sometimes? (PROVEN by re-runs)"""
    from saleha.core import decide
    _show_decision(decide.is_flaky(root_dir, _split_command(test_command), runs=runs), as_json)


@decide_group.command(name='bug')
@click.argument('report')
@click.option('--dir', 'root_dir', default='.', help='Repository (clean git tree, pytest)')
@click.option('--model', '-m', default=None, help='Model that writes the reproducing test')
@click.option('--keep-test', is_flag=True, help='Leave the reproducing test in the tree')
@click.option('--json', 'as_json', is_flag=True)
def decide_bug(report: str, root_dir: str, model: Optional[str], keep_test: bool, as_json: bool) -> None:
    """Is a reported bug real? Proven by a test that fails because of it. REPORT: text, issue URL or #N."""
    from saleha.core import decide
    _show_decision(decide.is_real_bug(root_dir, report, model=model, keep_test=keep_test), as_json)


@decide_group.command(name='ask')
@click.argument('question')
@click.option('--choices', required=True, help='Comma-separated answers to choose from, e.g. yes,no')
@click.option('--input', 'input_path', default=None, help='File the question is about ("-" for stdin)')
@click.option('--model', '-m', default=None)
@click.option('--samples', default=5, type=click.IntRange(1, 25), show_default=True)
@click.option('--json', 'as_json', is_flag=True)
def decide_ask(question: str, choices: str, input_path: Optional[str], model: Optional[str], samples: int,
               as_json: bool) -> None:
    """Pick one of --choices about an input. ESTIMATED: the agreement of independent answers."""
    import sys

    from saleha.core import decide
    text = ''
    if input_path == '-':
        text = sys.stdin.read()
    elif input_path:
        with open(input_path, 'r', encoding='utf-8', errors='replace') as fh:
            text = fh.read()
    opts = [c.strip() for c in choices.split(',') if c.strip()]
    _show_decision(decide.ask(text, question, opts, model=model, samples=samples), as_json)


@cli.command(name='verify-work')
@click.argument('ledger', default='.saleha/work.jsonl')
@click.option('--dir', 'root_dir', default='.', help='Repository the claims are about')
@click.option('--chain-only', is_flag=True,
              help='Only check the record is unaltered; do not re-run claims')
@click.option('--expect', type=int, default=-1,
              help='Entry count from outside the file; catches silent deletion')
@click.option('--json', 'as_json', is_flag=True, help='Machine-readable output')
@click.option('--anchor', default=None,
              help='Intent-kernel anchor ledger (default: ~/.saleha/anchors.jsonl if present)')
def verify_work_cmd(ledger: Any, root_dir: Any, chain_only: Any, expect: Any, as_json: Any,
                    anchor: Any = None) -> None:
    """
    Independently re-verify what an agent claimed it did.

    Unlike an audit log, this does not ask you to trust the record. Every
    checkable claim carries the command or file check that produced it, so
    this re-runs them against the repo as it is now and reports what it
    could actually re-establish. Agent statements that cannot be re-run are
    reported as unverifiable and never counted as proof.

    Example: saleha verify-work .saleha/work.jsonl --dir .
    """
    from saleha.core.platform.intent_kernel import default_anchor_path
    from saleha.core.verification.work_ledger import WorkLedger

    if anchor is None and os.path.exists(default_anchor_path()):
        anchor = default_anchor_path()

    if not os.path.exists(ledger):
        msg = f'No ledger at {ledger}'
        if as_json:
            click.echo(json.dumps({'success': False, 'error': msg}))
        else:
            console.print(f'[bold red]{msg}[/]')
        return

    report = WorkLedger(ledger, root_dir=root_dir, anchor_path=anchor).verify(
        recheck=not chain_only, expect_entries=expect)

    if as_json:
        click.echo(json.dumps(report, indent=2))
        # A tampered record used to exit 0, so a CI step checking the exit
        # code read tampering as success.
        if not report['chain_intact']:
            raise click.exceptions.Exit(1)
        return

    ok = report['chain_intact']
    console.print(Panel(
        f"[bold {'green' if ok else 'red'}]"
        f"{'Record intact' if ok else 'RECORD TAMPERED'}[/]\n"
        f"{report['chain_detail']}",
        border_style='green' if ok else 'red'))

    ext = report.get('external_anchor_ok')
    if ext is True:
        ext_label = '[green]matches[/]'
    elif ext is False:
        ext_label = '[red]MISMATCH[/]'
    else:
        ext_label = '[yellow]not checked[/]'
    console.print(f"Intent-kernel anchor: {ext_label} -- {report.get('external_anchor_detail', '')}")

    if not ok:
        console.print('[bold red]The record was altered after it was written. '
                      'Nothing in it can be trusted.[/]')
        raise click.exceptions.Exit(1)

    if chain_only:
        console.print('[dim]--chain-only: claims were not re-run.[/]')
        return

    table = Table(title='Claim re-verification', show_lines=False)
    table.add_column('#', style='dim', width=4)
    table.add_column('Claim', style='cyan')
    table.add_column('Subject')
    table.add_column('Verdict')
    colours = {'confirmed': 'green', 'failed': 'red',
               'environment_diverged': 'yellow', 'unverifiable': 'dim'}
    for r in report['results']:
        table.add_row(str(r['seq']), str(r['kind']), r['subject'][:52],
                      f"[{colours.get(r['verdict'], 'white')}]{r['verdict']}[/]")
    console.print(table)

    rate = report['proof_rate']
    console.print(
        f"\n[bold]{report['independently_confirmed']}/"
        f"{report['checkable_claims']} checkable claims independently "
        f"re-established[/] (proof rate {rate:.0%})")
    if report['verdicts'].get('unverifiable'):
        console.print(f"[dim]{report['verdicts']['unverifiable']} agent "
                      f"statement(s) recorded but not counted as proof.[/]")

    if expect < 0:
        # Stating the limit is part of the guarantee. A holder of the file
        # can delete an entry and recompute the chain, and nothing left in
        # the file will look wrong -- so silence here would be misleading.
        console.print(
            "[dim]Note: this proves nothing was altered, not that nothing "
            "was omitted. Pass --expect N with a count from outside the "
            "file (a commit message, a CI record) to check for deletions.[/]")
