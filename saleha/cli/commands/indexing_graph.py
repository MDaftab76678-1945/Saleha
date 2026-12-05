"""Auto-extracted from the former monolithic saleha/cli/commands.py.

Imports `cli` to register commands against the same Click group, and `_cmds`
(the package module itself) so any reference to a lazily-imported name (see
_LAZY_IMPORT_MAP in __init__.py) or a shared helper resolves through the
original module -- this keeps mock.patch("saleha.cli.commands.X") working
for tests that patch those names, and preserves the PEP 562 lazy-loading
behavior for whatever this file's commands use.
"""
import contextlib
import io
import json
from typing import Any, Dict, Optional

import click
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.syntax import Syntax
from rich.table import Table

from saleha.cli import commands as _cmds
from saleha.cli.commands import cli, console


@cli.command()
@click.argument('goal')
@click.option('--parallel/--no-parallel', default=True, help='Execute independent task batches in parallel')
@click.option('--workers', '-w', default=4, type=int, help='Maximum parallel worker threads')
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def dag(goal: Any, parallel: Any, workers: Any, model: Any, as_json: Any) -> None:
    """Execute a complex engineering goal using a parallel Directed Acyclic Graph (DAG) of agents."""
    task_dag = _cmds.TaskDAG.build_default_dag_for_goal(goal=goal, model=model)
    if as_json:
        with contextlib.redirect_stdout(io.StringIO()):
            res = task_dag.execute_parallel(max_workers=workers if parallel else 1)
        payload = {'success': res.success, 'goal': res.goal, 'total_tasks': res.total_tasks, 'completed_tasks': res.completed_tasks, 'failed_tasks': res.failed_tasks, 'total_time': res.total_time, 'mermaid_graph': res.mermaid_graph, 'tasks': {node.id: {'title': node.title, 'role_profile': node.role_profile, 'status': node.status, 'duration': node.duration, 'result_preview': node.result[:150] if node.result else '', 'error': node.error} for node in res.nodes.values()}}
        click.echo(json.dumps(payload, ensure_ascii=True))
        if not res.success:
            raise click.exceptions.Exit(1)
        return
    console.print(Panel.fit(f"[bold cyan] DAG Goal:[/] {goal}\n[bold cyan][FAST] Mode:[/] {('Parallel Execution (' + str(workers) + ' threads)' if parallel else 'Sequential')}\n[bold cyan] Total Nodes:[/] {len(task_dag.nodes)}", title='[bold green][FAST] Parallel Multi-Agent Task Graph (DAG)[/]', border_style='green'))
    with Progress(SpinnerColumn(), TextColumn('[progress.description]{task.description}'), console=console) as progress:
        progress.add_task('[cyan]Executing DAG nodes in topological order...', total=None)
        res = task_dag.execute_parallel(max_workers=workers if parallel else 1)
    table = Table(title=' DAG Node Execution Status', show_header=True, header_style='bold magenta')
    table.add_column('Node ID', style='cyan')
    table.add_column('Task Title', style='white')
    table.add_column('Agent Profile', style='yellow')
    table.add_column('Duration', justify='right', style='dim')
    table.add_column('Status', justify='center')
    for node in res.nodes.values():
        status = '[green][OK] COMPLETED[/]' if node.status == 'COMPLETED' else '[red][FAIL] FAILED[/]'
        table.add_row(node.id, node.title, node.role_profile, f'{node.duration:.2f}s', status)
    console.print(table)
    console.print(f'\n[bold green]⏱️ Total DAG Execution Time:[/] {res.total_time:.2f}s')

@cli.command(name='graph')
@click.option('--output', default='docs/architecture_graph.html', help='Path to output HTML file')
@click.option('--dir', 'target_dir', default='.', help='Workspace root directory to map')
def graph_cmd(output: Any, target_dir: Any) -> None:
    """
    Generate live interactive 2D/3D force-directed architecture visualizer HTML.
    
    Example: saleha graph --output docs/architecture_graph.html
    """
    from saleha.core.ui.graph_visualizer import ArchitectureGraphVisualizer
    console.print(f'[bold cyan] Generating interactive architecture graph visualizer for:[/] [yellow]{target_dir}[/]')
    vis = ArchitectureGraphVisualizer(root_dir=target_dir)
    out_p = vis.render_html(output_path=output)
    console.print(f'\n[bold green][OK] Interactive Architecture Graph generated:[/] [cyan]{out_p}[/]')
    console.print('[dim]Open this file in your browser to inspect nodes and dependencies.[/]\n')

@cli.command(name='callers')
@click.argument('symbol')
@click.option('--json', 'as_json', is_flag=True, help='Output as JSON')
def callers_cmd(symbol: Any, as_json: Any) -> None:
    """Find all code callers referencing a specific function, class, or method."""
    from saleha.core.graph.dependency_graph import dependency_graph
    if not dependency_graph.files_indexed:
        dependency_graph.build_graph()
    callers = dependency_graph.find_callers(symbol)
    if as_json:
        payload = [{'symbol': c.symbol_called, 'file': c.caller_file, 'line': c.caller_line, 'context': c.caller_context} for c in callers]
        click.echo(json.dumps(payload, ensure_ascii=True))
        return
    if not callers:
        console.print(f"[yellow]No callers found for symbol '{symbol}'.[/]")
        return
    from rich.table import Table
    table = Table(title=f" Callers of '{symbol}'", border_style='cyan')
    table.add_column('Caller File', style='bold cyan')
    table.add_column('Line', style='yellow')
    table.add_column('Context', style='green')
    for c in callers:
        table.add_row(c.caller_file, str(c.caller_line), c.caller_context)
    console.print(table)

@cli.command(name='rag')
@click.argument('question')
@click.option('--path', '-p', default='.', help='Codebase path to index')
@click.option('--json', 'as_json', is_flag=True, help='Output as JSON')
def rag_cmd(question: Any, path: Any, as_json: Any) -> None:
    """Natural language architectural Q&A fused with AST Dependency Graph."""
    from saleha.core.rag.graph_rag import graph_rag
    ans = graph_rag.query(question=question, root_dir=path)
    if as_json:
        click.echo(json.dumps({'question': ans.question, 'answer': ans.answer, 'relevant_files': ans.relevant_files, 'key_symbols': ans.key_symbols, 'call_hierarchy': ans.call_hierarchy}, ensure_ascii=True))
        return
    console.print(Panel(f"[bold cyan]Question:[/] {ans.question}\n[bold cyan]Relevant Files:[/] {', '.join(ans.relevant_files[:5]) or 'All'}\n[bold cyan]Key Symbols:[/] {', '.join(ans.key_symbols[:5]) or 'General'}", title='[bold green] Saleha Graph RAG Codebase Q&A[/]', border_style='green'))
    console.print(Markdown(ans.answer))

@cli.command(name='fix')
@click.argument('test_command', required=False, default=None)
@click.option('--dir', 'root_dir', default='.', type=click.Path(exists=True, file_okay=False),
              help='Repository to fix (default: current directory)')
@click.option('--model', '-m', default=None, help='Model (default: qwen2.5-coder:3b, or $SALEHA_FIX_MODEL)')
@click.option('--escalate', default=None,
              help='A bigger local model to try when the first cannot prove a fix, e.g. qwen3.5:9b')
@click.option('--issue', default=None,
              help='Fix a reported bug instead: its text, a GitHub issue URL, or #N. A failing test '
                   'that reproduces it is written first, and the fix is proven against it.')
@click.option('--max-steps', default=15, type=click.IntRange(1, 40), show_default=True, help='Agent steps')
@click.option('--timeout', default=900, type=click.IntRange(30, 7200), show_default=True,
              help='Seconds for the whole agent run')
@click.option('--harden', is_flag=True,
              help='When the tests would also accept a wrong version of the fix, write tests that tell '
                   'them apart (each kept only if it passes now and fails on the wrong version)')
@click.option('--no-search', is_flag=True,
              help='Skip the model-free search of small edits (operator, comparison, off-by-one ...) '
                   'and go straight to the model')
@click.option('--no-model', is_flag=True,
              help='Only the model-free search: never call a model, so no Ollama or API key is needed')
@click.option('--no-memory', is_flag=True,
              help="Do not replay the edits of this machine's past proven fixes")
@click.option('--commit', is_flag=True, help='Commit a proven fix on a new branch saleha/fix-...')
@click.option('--receipt', 'receipt_path', default=None, type=click.Path(dir_okay=False),
              help='Also write the proof receipt (Markdown) to this file')
@click.option('--json', 'as_json', is_flag=True, help='Machine-readable result')
def fix_cmd(test_command: Optional[str], root_dir: str, model: Optional[str], escalate: Optional[str],
            issue: Optional[str], max_steps: int, timeout: int, harden: bool, no_search: bool,
            no_model: bool, no_memory: bool, commit: bool, receipt_path: Optional[str],
            as_json: bool) -> None:
    """
    Fix the failing tests of a repo, and prove the fix.

    Runs the tests; if they fail, Saleha first tries small edits at the lines
    the tests point to (no model), then its agent fixes the source with a local
    model, re-runs them, and proves the fix with a receipt (the tests pass
    with it and fail without it, and were not weakened). An unproven fix is
    taken back out. Needs a clean git tree.

    \b
    Examples:
      saleha fix                                      tests found automatically
      saleha fix "python -m pytest tests/test_calc.py" --commit
      saleha fix --issue https://github.com/owner/repo/issues/7
      saleha fix -m gemini:gemini-3.8-flash           a cloud model instead
      saleha fix --no-model                           no model at all: small edits only
    """
    from saleha.core.loop import fix_flow

    def show(ev: Dict[str, Any]) -> None:
        if as_json:
            return
        if ev.get('stage') == 'try':
            from rich.markup import escape
            console.print(f"[dim] try {escape(ev.get('message', ''))}[/]")
        elif ev.get('stage') == 'agent':
            from rich.markup import escape
            console.print(f"[dim]step {ev.get('step')}[/] [cyan]{ev.get('action')}[/] -> "
                          f"{escape(_cmds._one_line(ev.get('observation', '')))}")
        else:
            console.print(f"[bold cyan]{ev.get('stage')}:[/] {ev.get('message', '')}")

    argv = fix_flow.split_command(test_command) if test_command else None
    if issue:
        res = fix_flow.fix_issue(root_dir, issue, model=model, test_command=argv, max_steps=max_steps,
                                 timeout=float(timeout), on_event=show, escalate=escalate,
                                 harden_tests=harden, search=not no_search, use_model=not no_model,
                                memory=not no_memory)
    else:
        res = fix_flow.fix_repo(root_dir, model=model, test_command=argv, max_steps=max_steps,
                                timeout=float(timeout), on_event=show, escalate=escalate,
                                harden_tests=harden, search=not no_search, use_model=not no_model,
                                memory=not no_memory)
    branch = ''
    if commit and res.verdict == fix_flow.FIXED:
        ok, branch = fix_flow.commit_fix(root_dir, res)
        if not ok:
            res.reason += f' (commit failed: {branch})'
            branch = ''
    if receipt_path and res.receipt_markdown:
        with open(receipt_path, 'w', encoding='utf-8') as fh:
            fh.write(res.receipt_markdown)
    if as_json:
        click.echo(json.dumps({**res.to_dict(), 'branch': branch}, ensure_ascii=True))
    else:
        from rich.markup import escape
        colour = {'FIXED': 'green', 'ALREADY_PASSING': 'green', 'FIXED_UNPROVEN': 'yellow',
                  'FLAKY': 'yellow'}.get(res.verdict, 'red')
        body = escape(res.reason)
        if res.changed_files:
            body += '\n\nChanged: ' + ', '.join(escape(p) for p in res.changed_files)
        if branch:
            body += f'\nCommitted on branch: {escape(branch)}'
        body += f'\n\n{res.model} · {res.agent_steps} agent step(s) · {res.seconds}s'
        console.print(Panel(body, title=f'[{colour}]{res.verdict}[/]', border_style=colour))
        if res.diff and res.verdict != fix_flow.NOT_FIXED:
            console.print(Syntax(res.diff, 'diff', theme='monokai'))
        survivors = (res.pin or {}).get('survivors') or []
        if survivors:
            console.print(f"\n[bold yellow]The tests would also accept {len(survivors)} wrong version(s) of this fix "
                          f"-- a test that tells them apart would make the proof stronger:[/]")
            for m in survivors[:8]:
                console.print(f"  {escape(m['file'])}:{m['line']}  {escape(m['kind'])}:  {escape(m['mutated'])}")
        if res.repro_source:
            # The proof is only as good as this test: always show it.
            console.print(f"\n[bold cyan]The test written to reproduce the report ({escape(', '.join(res.repro_tests))}):[/]")
            console.print(Syntax(res.repro_source, 'python', theme='monokai'))
        if res.receipt_markdown:
            console.print(Markdown(res.receipt_markdown))
    if not res.ok:
        raise click.exceptions.Exit(1)

@cli.command(name='search')
@click.argument('query')
@click.option('--limit', default=10, help='Max results to display')
@click.option('--semantic/--lexical', default=True, help='Enable hybrid BM25 + Vector cosine similarity')
@click.option('--json', 'as_json', is_flag=True, help='Output JSON format')
def search_cmd(query: Any, limit: Any, semantic: Any, as_json: Any) -> None:
    """
    Hybrid BM25 + Vector Semantic Code Search across codebase symbols and syntax trees.
    
    Example: saleha search "memory compact history" --semantic
    """
    from saleha.core.rag.semantic_search import semantic_search
    results = semantic_search.search(query, top_k=limit, semantic=semantic)
    if as_json:
        click.echo(json.dumps([r.__dict__ for r in results], ensure_ascii=False, indent=2))
        return
    table = Table(title=f" Codebase Search: '{query}' ({('Hybrid Semantic' if semantic else 'Lexical BM25')})", show_header=True, header_style='bold magenta', expand=True)
    table.add_column('Score', width=8, style='bold green')
    table.add_column('Location', style='bold cyan', width=30)
    table.add_column('Type', width=12, style='yellow')
    table.add_column('Snippet / Symbol', style='white')
    for r in results:
        table.add_row(f'{r.score:.3f}', f'{r.file_path}:{r.line_number}', r.symbol_type, r.snippet)
    console.print(table)
    if not results:
        console.print('[dim]No matching symbols or comments found.[/]\n')

@cli.command(name='learn')
@click.argument('skill_goal')
@click.option('--name', default=None, help='Custom skill identifier name')
def learn_cmd(skill_goal: Any, name: Any) -> None:
    """
    Synthesize and distill an engineering task pattern into a permanent reusable skill.
    
    Example: saleha learn "optimize postgres connection pool and vacuum"
    """
    from saleha.core.skills.skill_synthesizer import skill_synthesizer
    console.print(f'[bold cyan] Distilling continuous learning skill for:[/] [yellow]{skill_goal}[/]')
    skill = skill_synthesizer.distill_from_execution(task_goal=skill_goal, execution_trace=f'Task pattern: {skill_goal}', skill_name=name)
    saved_path = skill_synthesizer.save_skill(skill)
    console.print(f'\n[bold green][OK] Synthesized permanent skill:[/] [cyan]{skill.name}[/]')
    console.print(f'[dim]Saved to: {saved_path}[/]\n')

@cli.command(name='budget')
@click.option('--history', is_flag=True, help='Show recent invocation history')
def budget_cmd(history: Any) -> None:
    """
    Token Economics & Cumulative Cloud API Cost Savings Analytics.
    
    Example: saleha budget
    """
    from saleha.core.telemetry.token_analytics import token_analytics
    summary = token_analytics.get_summary()
    table = Table(title=' Token Economics & Cloud Cost Savings', show_header=True, header_style='bold green', expand=True)
    table.add_column('Metric', style='bold white')
    table.add_column('Value', style='cyan')
    table.add_row('Total Invocations', str(summary['total_invocations']))
    table.add_row('Total Tokens (In + Out)', f"{summary['total_tokens']:,}")
    table.add_row('Prompt Tokens', f"{summary['total_prompt_tokens']:,}")
    table.add_row('Completion Tokens', f"{summary['total_completion_tokens']:,}")
    table.add_row('Reasoning (<think>) Tokens', f"{summary['total_reasoning_tokens']:,}")
    table.add_row('Average Generation Speed', f"{summary['average_speed_tps']} tokens/sec")
    table.add_row('Claude 3.5 Sonnet Equivalent Saved', f"[bold green]{summary['claude_equivalent_saved']}[/]")
    table.add_row('GPT-4o Equivalent Saved', f"[bold green]{summary['gpt4o_equivalent_saved']}[/]")
    console.print(table)

@cli.command(name='diff-preview')
@click.argument('file_path')
@click.argument('new_file_path')
def diff_preview_cmd(file_path: Any, new_file_path: Any) -> None:
    """
    Preview Surgical Unified Diff with AST Blast Radius & Risk Score.
    
    Example: saleha diff-preview old.py new.py
    """
    from saleha.core.editing.diff_engine import diff_engine
    from saleha.core.graph.change_impact import change_impact
    with open(file_path, 'r', encoding='utf-8') as f:
        old_code = f.read()
    with open(new_file_path, 'r', encoding='utf-8') as f:
        new_code = f.read()
    diff = diff_engine.compute_diff(file_path, old_code, new_code)
    impact = change_impact.analyze(old_code, new_code, file_path)
    console.print(diff_engine.format_rich_preview(diff))
    console.print(f'\n[bold magenta] AST Impact Analysis:[/] {impact.summary}')
    console.print(f" Blast Radius: [bold {('red' if impact.blast_radius > 50 else 'green')}]{impact.blast_radius}/100[/] ({impact.risk_level.upper()} RISK)")



@cli.command(name='impact')
@click.argument('target')
@click.option('--dir', 'target_dir', default='.', help='Repository root to scan')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
@click.option('--rebuild', is_flag=True, help='Ignore the saved graph and extract again')
def impact_cmd(target: Any, target_dir: Any, as_json: Any, rebuild: bool) -> None:
    """
    Show which files actually depend on a module, via a real cross-file graph.

    Answers "if I change this, what else can break?" using tree-sitter based
    extraction across the whole repo -- the question saleha's older
    same-file-only graph could not answer (it returned an empty list for
    modules that six other files import).

    Example: saleha impact saleha/core/agentic_loop.py
    """
    from saleha.core.graph.repo_graph import RepoGraph, graphify_available

    if not graphify_available():
        msg = ("cross-file graph needs the 'graphifyy' package, a core Saleha "
               "dependency; this install is broken -- run `pip install -e .`.")
        if as_json:
            click.echo(json.dumps({'success': False, 'error': msg}))
        else:
            console.print(f'[bold red]{msg}[/]')
        return

    graph = RepoGraph(target_dir)
    if not as_json:
        console.print(f'[bold cyan]Cross-file graph for[/] [yellow]{target_dir}[/] ...')
    with contextlib.redirect_stdout(io.StringIO()):
        stats = graph.load_or_build(rebuild=rebuild)
    importers = graph.importers_of(target)

    if as_json:
        click.echo(json.dumps({
            'success': True,
            'target': target,
            'importers': importers,
            'importer_count': len(importers),
            'files_scanned': stats.files_scanned,
            'files_with_symbols': stats.files_with_symbols,
            'files_absent': stats.files_absent,
            'coverage_is_complete': stats.coverage_is_complete,
            'nodes': stats.nodes,
            'edges': stats.edges,
            'build_seconds': stats.build_seconds,
            'graph_source': stats.source,
            'rebuild_reason': stats.reason,
            'saved': stats.saved,
            'save_error': stats.save_error,
        }, indent=2))
        return

    if stats.source == 'store':
        console.print(f'[dim]{stats.files_scanned} files -> {stats.nodes} nodes, '
                      f'{stats.edges} edges (loaded from {graph.store_path()}; '
                      f'no source file changed)[/]')
    else:
        console.print(f'[dim]{stats.files_scanned} files -> {stats.nodes} nodes, '
                      f'{stats.edges} edges in {stats.build_seconds}s '
                      f'(rebuilt: {stats.reason})[/]')
        if stats.saved:
            console.print(f'[dim]saved to {graph.store_path()}[/]')
        else:
            console.print(f'[yellow]Warning: graph was built but NOT saved: '
                          f'{stats.save_error}[/]')
    # An absent file contributes no edges, so "no importer found" for a target
    # is only trustworthy if the files that might import it were parsed at all.
    if not stats.coverage_is_complete:
        n = len(stats.files_absent)
        console.print(f'[yellow]Warning: {n} scanned file(s) contributed no symbols '
                      f'and are missing from this graph[/]')
        for f in stats.files_absent[:5]:
            console.print(f'[dim]  - {f}[/]')
        if n > 5:
            console.print(f'[dim]  ... and {n - 5} more[/]')
        console.print('[dim]  (usually a language grammar graphify does not have '
                      'installed; results below may be incomplete)[/]')
    if importers:
        table = Table(title=f'Files that import {target}', show_lines=False)
        table.add_column('Dependent file', style='cyan')
        for f in importers:
            table.add_row(f)
        console.print(table)
        console.print(f'[bold yellow]{len(importers)} file(s) can be affected by changing this.[/]')
    else:
        console.print(f'[bold]No static importer found for[/] [yellow]{target}[/]')
        console.print('[dim]Note: this is static analysis. Lazy imports inside '
                      'function bodies are not visible here, so this does NOT '
                      'prove the module is unused.[/]')
