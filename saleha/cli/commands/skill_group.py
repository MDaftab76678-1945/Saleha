"""Auto-extracted from the former monolithic saleha/cli/commands.py.

Imports `cli` to register commands against the same Click group, and `_cmds`
(the package module itself) so any reference to a lazily-imported name (see
_LAZY_IMPORT_MAP in __init__.py) or a shared helper resolves through the
original module -- this keeps mock.patch("saleha.cli.commands.X") working
for tests that patch those names, and preserves the PEP 562 lazy-loading
behavior for whatever this file's commands use.
"""
import json
from typing import Optional

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli.commands import cli, console


@cli.group(name='skill')
def skill_group() -> None:
    """Search and run specialized AgentSkills."""
    pass

@skill_group.command(name='list')
@click.option('--domain', '-d', help='Filter skills by domain name (e.g., frontend_web, cloud_iac, vector_rag)')
@click.option('--limit', '-l', default=25, help='Number of skills to display')
def skill_list_cmd(domain: Optional[str], limit: int) -> None:
    """List catalogued skills, with personas loaded."""
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    skills = skill_catalog.list_skills(domain=domain, limit=limit)
    stats = skill_catalog.get_stats()
    table = Table(title=f"Saleha AgentSkills Catalog ({stats['total_skills']} skills, {stats['total_domains']} domains)", border_style='cyan')
    table.add_column('Skill Name', style='bold cyan')
    table.add_column('Domain', style='magenta')
    table.add_column('Description', style='white')
    table.add_column('Triggers', style='yellow')
    for s in skills:
        table.add_row(s.name, s.domain, s.description[:55] + '...', ', '.join(s.trigger_keywords[:3]))
    console.print(table)
    console.print(f"[dim]Showing {len(skills)} of {stats['total_skills']} skills. "
                  f"{stats['skills_with_code_handler']} hold tested code; "
                  f"{stats['skills_run_by_model']} run as a work order via the model. "
                  f"Use --domain or 'saleha skill search <query>' to explore.[/dim]")

@skill_group.command(name='search')
@click.argument('query')
@click.option('--domain', '-d', help='Filter search within specific domain')
@click.option('--limit', '-l', default=10, help='Maximum search results')
def skill_search_cmd(query: str, domain: Optional[str], limit: int) -> None:
    """Keyword search across the catalog and the bundled personas."""
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    results = skill_catalog.search_skills(query, domain=domain, limit=limit)
    if not results:
        console.print(f"[bold yellow]No skills found matching '{query}'.[/bold yellow]")
        return
    table = Table(title=f"Skill Search Results for '{query}' ({len(results)} matches)", border_style='green')
    table.add_column('Skill Name', style='bold green')
    table.add_column('Domain', style='magenta')
    table.add_column('Description', style='white')
    for s in results:
        table.add_row(s.name, s.domain, s.description)
    console.print(table)

@skill_group.command(name='info')
@click.argument('skill_name')
def skill_info_cmd(skill_name: str) -> None:
    """Display full AgentSkills specification and schema for a skill."""
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    skill = skill_catalog.get_skill(skill_name)
    if not skill:
        console.print(f"[bold red]Skill '{skill_name}' not found.[/bold red]")
        return
    console.print(Panel(skill.to_markdown(), title=f'AgentSkill: {skill.name}', border_style='cyan'))

@skill_group.command(name='run')
@click.argument('skill_name')
@click.option('--task', '-t', default='', help='Task input description')
@click.option('--model', '-m', default='auto', help='Model to use when the skill has no code handler')
@click.option('--param', '-p', multiple=True, help='Structured input as key=value, repeatable')
@click.option('--verify', is_flag=True,
              help='Run the code the model produced and report whether it works')
def skill_run_cmd(skill_name: str, task: str, model: str, param: tuple,
                  verify: bool) -> None:
    """Run a skill: its tested code handler if it has one, else the model."""
    import json as _json
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    context: dict = {}
    for item in param:
        key, _, value = item.partition('=')
        if not key:
            continue
        # Structured input has to arrive as structure. `-p items=[{...}]` used to
        # hand the handler the *string* "[{...}]", and a skill whose input is a
        # list then refused it -- correctly, but the command gave no sign that a
        # JSON value was what it was asking for.
        try:
            context[key] = _json.loads(value)
        except (ValueError, TypeError):
            context[key] = value
    params = {'task': task, 'model': model, 'verify': verify}
    if context:
        params['context'] = context
    res = skill_catalog.execute_skill(skill_name, params)

    if res.get('success'):
        mode = res.get('execution_mode', 'unknown')
        if mode == 'handler':
            title = "Skill ran (tested code)"
        elif res.get('verified'):
            title = "Model output ran to completion"
        else:
            title = "Model answered (not executed or checked)"
        payload = {k: v for k, v in res.items() if k != 'output'}
        console.print(Panel(json.dumps(payload, indent=2), title=title, border_style='green'))
        console.print(Panel(str(res.get('output', ''))[:4000],
                            title='Model output', border_style='cyan'))
        if res.get('verified'):
            console.print("[green]The code parsed and ran. That is not proof it does "
                          "the right thing -- only that it does not crash.[/green]")
        elif mode != 'handler':
            reason = res.get('unverified_reason', 'no reason recorded')
            console.print(f"[yellow]Not verified: {reason}[/yellow]")
    else:
        reason = res.get('error') or res.get('status') or 'unknown reason'
        console.print(f"[bold red]Skill did not run: {reason}[/bold red]")

@skill_group.command(name='handlers')
def skill_handlers_cmd() -> None:
    """Show which code handlers exist and whether their own tests passed."""
    from saleha.core.skills.deterministic_handlers import self_test_report
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    report = self_test_report(skill_catalog)
    table = Table(title='Tested code handlers', border_style='blue')
    table.add_column('Skill', style='bold cyan')
    table.add_column('Result', style='white')
    for name, result in report.items():
        if name in ('registered', 'candidates'):
            continue
        colour = 'green' if result == 'passed' else 'yellow'
        table.add_row(name, f"[{colour}]{result}[/{colour}]")
    console.print(table)
    # get_stats() materializes the tested handlers, which are otherwise attached
    # lazily on first use, so read the count from there rather than reporting zero.
    attached = skill_catalog.get_stats()["skills_with_code_handler"]
    console.print(f"[bold green]{attached} handlers are attached to skills. "
                  f"A handler is attached only if its tests pass and a catalog skill "
                  f"carries its name.[/bold green]")

@skill_group.command(name='cost')
@click.option('--budget-usd', type=float, default=0.0, help='Spend cap in USD; 0 means no cap')
@click.option('--budget-tokens', type=int, default=0, help='Token cap; 0 means no cap')
@click.option('--ledger', default=None, help='Ledger file to read instead of the recorded one')
def skill_cost_cmd(budget_usd: float, budget_tokens: int, ledger: Optional[str]) -> None:
    """Show what the skill ledger actually cost, and in which skills.

    Local and cloud are reported separately: a local run has a real token count
    and a real cost of zero, and adding the two together would hide which is
    which.
    """
    from saleha.core.skills.cost_governor import CostGovernor
    governor = CostGovernor(max_cost_usd=budget_usd, max_tokens=budget_tokens,
                            persist_path=ledger) if ledger is not None \
        else CostGovernor(max_cost_usd=budget_usd, max_tokens=budget_tokens)
    totals = governor.spend()
    table = Table(title='Skill cost ledger', border_style='blue')
    table.add_column('Measure', style='bold cyan')
    table.add_column('Value', style='green', justify='right')
    for label, value in (
        ("calls", totals["calls"]),
        ("tokens (total)", totals["total_tokens"]),
        ("tokens (local)", totals["local_tokens"]),
        ("tokens (cloud)", totals["cloud_tokens"]),
        ("cost USD", f"{totals['cost_usd']:.6f}"),
        ("refused calls", totals["refusals"]),
    ):
        table.add_row(label, str(value))
    console.print(table)
    if totals['calls']:
        by_skill = governor.by_skill()
        detail = Table(title='By skill', border_style='cyan')
        detail.add_column('Skill', style='bold cyan')
        detail.add_column('Calls', justify='right')
        detail.add_column('Tokens', justify='right')
        detail.add_column('Cost USD', justify='right')
        for name, row in list(by_skill.items())[:20]:
            detail.add_row(name, str(row['calls']), str(row['total_tokens']),
                            f"{row['cost_usd']:.6f}")
        console.print(detail)
    if not totals['calls']:
        console.print("[dim]No accounted skill calls in the ledger.[/dim]")

@skill_group.command(name='index')
@click.option('--budget-tokens', '-b', type=int, default=2000,
              help='Token budget for the routing index')
@click.option('--domain', '-d', multiple=True, help='Limit to these domain(s)')
@click.option('--prompt-only', is_flag=True, help='Print only the block for a model prompt')
def skill_index_cmd(budget_tokens: int, domain: tuple, prompt_only: bool) -> None:
    """Build the routing index that fits a token budget, and report what it left out.

    The index is stage one of progressive disclosure: every skill's name and a
    one-line summary, sized to a budget. The skill's full body is loaded later,
    for one skill at a time, via `saleha skill info`.
    """
    from saleha.core.skills import discovery
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    index = discovery.build_index(skill_catalog, budget_tokens, domains=list(domain) or None)
    if prompt_only:
        console.print(discovery.render_for_prompt(index))
        return
    console.print(Panel(index["text"], title='Skill routing index', border_style='cyan'))
    table = Table(title='Coverage', border_style='blue')
    table.add_column('Measure', style='bold cyan')
    table.add_column('Value', style='white', justify='right')
    for label, value in (
        ("estimated tokens", f"{index['estimated_tokens']} / {index['token_budget']}"),
        ("skills included", index['skills_included']),
        ("skills available", index['skills_available']),
        ("skills dropped", index['skills_dropped']),
        ("domains covered", f"{len(index['domains_included'])} of "
                             f"{len(index['domains_included']) + len(index['domains_missing'])}"),
        ("estimate basis", index['estimate_basis']),
    ):
        table.add_row(label, str(value))
    console.print(table)
    if not index['complete']:
        console.print(f"[yellow]{index['note']}[/yellow]")
    else:
        console.print("[bold green]Every available skill fits in this budget.[/bold green]")

@skill_group.command(name='decide')
@click.argument('text')
@click.option('--model', '-m', default=None,
              help='Small decision model to consult when the heuristic is unsure')
@click.option('--always-model', is_flag=True,
              help='Consult the model for every decision, not only low-confidence ones')
def skill_decide_cmd(text: str, model: Optional[str], always_model: bool) -> None:
    """Route, risk and complexity for a task, without a chat-style model call.

    The heuristic answers when it is confident and costs nothing. A model is
    consulted only for the decisions it was unsure about, which is the point:
    most of these questions do not need a chain of thought.
    """
    from saleha.core.skills.decision_router import DecisionEngine, ollama_decision_backend
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    backend = ollama_decision_backend(model or 'qwen3.5:4b', timeout=120) if model else None
    engine = DecisionEngine(model_backend=backend, catalog=skill_catalog,
                            handoff_confidence=1.01 if always_model else 0.62)
    table = Table(title=f'Decisions for: {text}', border_style='cyan')
    table.add_column('Question', style='bold cyan')
    table.add_column('Answer', style='green')
    table.add_column('Conf', justify='right')
    table.add_column('By', style='magenta')
    for decision in (engine.route_task(text), engine.classify_risk(text),
                     engine.classify_complexity(text), engine.decide_approval(text)):
        table.add_row(decision.question, decision.choice,
                      f"{decision.confidence:.2f}", decision.backend)
    console.print(table)
    for decision in engine.decisions:
        console.print(f"[dim]{decision.question}: {decision.reason[:110]}[/dim]")
    console.print(f"[dim]{engine.session_report()}[/dim]")

@skill_group.command(name='probe')
@click.argument('model', required=False)
@click.option('--all', 'probe_all', is_flag=True, help='Probe every installed model')
def skill_probe_cmd(model: Optional[str], probe_all: bool) -> None:
    """Measure what a model can actually do, per case, with no blended score.

    `saleha-asi:latest` is named here on purpose. It was this project's claimed
    own model, it scored 0 of 5, and it was deleted in a464b68; AGENTS.md still
    warns that it does not exist. Probing it now reports ABSENT with the reason
    rather than inventing a score for a model that is not there.
    """
    from saleha.core.skills.capability_probe import installed_models, probe_model
    if probe_all or not model:
        models = installed_models()
        if not models:
            console.print("[bold red]No models reported by Ollama.[/bold red]")
            return
        for name in models:
            console.print(probe_model(name).summary())
            console.print('')
        return
    report = probe_model(model)
    console.print(report.summary())
    if report.present and report.counts()['FAIL']:
        console.print('[yellow]A failing case above is a measurement, not a verdict on '
                      'the model overall. Read the reply in `per_case` before '
                      'concluding anything.[/yellow]')

@skill_group.command(name='coverage')
@click.argument('skill_name')
@click.option('--task', '-t', default='probe this skill')
@click.option('--model', '-m', default='auto', help='Model when the skill has no code handler')
@click.option('--param', '-p', multiple=True, help='Structured input as key=value, repeatable')
def skill_coverage_cmd(skill_name: str, task: str, model: str, param: tuple) -> None:
    """Run a skill and print only what it could NOT determine.

    The REA lesson, applied to ourselves. An independent test found REA reporting
    every code location correctly while recording none of eight reply paths and
    missing four files that grant full system access -- flagging neither. Silence
    reads as absence, and absence reads as a negative result. This command exists
    so the gaps are the first thing printed rather than the thing nobody reads.
    """
    import json as _json
    from saleha.core.skills.evidence import report_gaps
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    context: dict = {}
    for item in param:
        key, _, value = item.partition('=')
        if not key:
            continue
        try:
            context[key] = _json.loads(value)
        except (ValueError, TypeError):
            context[key] = value
    result = skill_catalog.execute_skill(
        skill_name, {'task': task, 'model': model, 'verify': True, 'context': context})
    report = report_gaps(result)
    console.print(Panel(report['text'], title=f'Coverage: {skill_name}',
                        border_style='cyan'))
    gaps = report.get('not_determined') or []
    if gaps:
        console.print(f"[bold yellow]{len(gaps)} gap(s) recorded. "
                      f"An item absent from `found` may be absent from this skill "
                      f"entirely -- these are what it could not establish.[/bold yellow]")
        for gap in gaps[:12]:
            console.print(f"  - {gap}  [dim]{report.get('reasons', {}).get(gap, '')}[/dim]")
    else:
        console.print("[bold green]Nothing undetermined for this run.[/bold green]")

@skill_group.command(name='export')
@click.argument('skill_name')
@click.option('--out', '-o', default='.saleha/skills-export',
              help='Directory to write the standard skill folder into')
def skill_export_cmd(skill_name: str, out: str) -> None:
    """Write a skill as a standard Agent Skills directory (SKILL.md + scripts/).

    Agent Skills is an open standard now, so a Saleha skill with a tested handler
    can leave this repository: SKILL.md carries the what-and-when, scripts/
    carries the proven code. A skill whose name or description violates the spec
    is not written; the violations are reported instead.
    """
    import inspect
    import sys
    from pathlib import Path
    from saleha.core.skills import skill_export as exporter
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    skill = skill_catalog.get_skill(skill_name)
    if not skill:
        console.print(f"[bold red]Skill '{skill_name}' not found.[/bold red]")
        return

    skill_catalog._load_deterministic_handlers()
    handler = skill_catalog._handlers.get(skill_name)
    mode = "handler" if handler is not None else "model"
    handler_source = None
    if handler is not None:
        module = sys.modules.get(handler.__module__)
        if module is not None and hasattr(module, "__file__"):
            try:
                handler_source = Path(module.__file__).read_text(encoding="utf-8")
                handler_source += f"\n\nHANDLER = {handler.__name__}\n"
            except OSError:
                handler_source = None

    result = exporter.export_skill(skill, mode, Path(out), handler_source=handler_source)
    if not result["written"]:
        console.print(f"[bold red]Skill '{skill_name}' does not meet the Agent Skills "
                      f"spec and was not exported:[/bold red]")
        for issue in result["issues"]:
            console.print(f"  - {issue}")
        return
    console.print(f"[bold green]Exported '{skill_name}' ({mode}) to "
                  f"{result['directory']}[/bold green]")
    for filename in result["files"]:
        console.print(f"  - {filename}")
def skill_stats_cmd() -> None:
    """Display the skill catalog's domain distribution."""
    from saleha.core.skills.skill_catalog import skill_catalog
    skill_catalog.load_personas()
    stats = skill_catalog.get_stats()
    table = Table(title='Saleha AgentSkills Domain Distribution', border_style='blue')
    table.add_column('Domain Name', style='bold cyan')
    table.add_column('Skills Count', style='green', justify='right')
    for domain, count in sorted(stats['domain_breakdown'].items(), key=lambda x: x[1], reverse=True):
        table.add_row(domain, str(count))
    console.print(table)
    console.print(f"[bold green]Total: {stats['total_skills']} skills across {stats['total_domains']} domains "
                  f"({stats['total_indexed_keywords']} indexed terms)\n"
                  f"{stats['skills_with_code_handler']} hold tested code, "
                  f"{stats['skills_run_by_model']} run as a work order via the model.[/bold green]")

