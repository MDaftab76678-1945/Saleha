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
import os
import time
from typing import Any, Dict, Optional

import click
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.syntax import Syntax
from rich.table import Table

from saleha.cli import commands as _cmds
from saleha.cli.commands import cli, console


@cli.command()
@click.argument('goal', required=False)
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--profile', '-p', default=None, help='Agent profile to adopt (e.g. security_engineer, sde)')
@click.option('--max-attempts', default=3, type=click.IntRange(1, 10), help='Maximum self-healing attempts')
@click.option('--verbose', '-v', is_flag=True, help='Show detailed logs')
@click.option('--execute', '-x', is_flag=True, help='Auto-execute generated code')
@click.option('--commit', '-c', is_flag=True, help='Create atomic conventional git commit upon success')
@click.option('--context-dir', '-cd', default=None, type=click.Path(exists=True, file_okay=False), help='Pack task-relevant repo context (Aider-style map) into the coder prompt')
@click.option('--tests', '-t', is_flag=True, help='Generate a unittest suite and use REAL test execution in the healing loop')
@click.option('--resume', '-r', is_flag=True, help='Resume the last interrupted session from its checkpoint')
@click.option('--stream', is_flag=True, help='Stream coder tokens live in the terminal')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
@click.option('--native', is_flag=True, help='Execute goal through the native Rust Intent Kernel')
@click.option('--octopus', is_flag=True, help='Enable 9-Brain Octopus GWT swarm consensus deliberation')
@click.option('--multi-reality', is_flag=True, help='Verify solution across 4 axiomatic geometries')
@click.option('--rtl', is_flag=True, help='Synthesize verified code into synthesizable Verilog-2001 RTL')
@click.option('--ttc', is_flag=True, help='Enable Test-Time Compute (TTC) CF-Beam search with PRM guidance')
@click.option('--full-consensus', is_flag=True, help='Require full 6/8 quorum across physical verifiers')
def run(goal: Optional[str], model: str, profile: Optional[str], max_attempts: int,
        verbose: bool, execute: bool, commit: bool, context_dir: Optional[str],
        tests: bool, resume: bool, stream: bool, as_json: bool, native: bool = False,
        octopus: bool = False, multi_reality: bool = False, rtl: bool = False,
        ttc: bool = False, full_consensus: bool = False) -> None:
    """
    Full self-healing pipeline: Plan -> Code -> Test -> Fix -> Execute
    
    Example: saleha run "Create a REST API"
    Example with native Rust engine: saleha run "Refactor state machine" --native
    Example with profile: saleha run "Implement distributed lock" -p sde
    Example with execution: saleha run -x "Create a function that prints hello"
    Example with git commit: saleha run -c "Build rate limiter"
    Example with repo context: saleha run "Add retry logic" --context-dir ./src
    Example with real tests: saleha run "Build roman numerals converter" --tests
    Resume after crash: saleha run --resume
    """
    from saleha.core.harness.code_executor import CodeExecutor
    if resume and goal:
        raise click.UsageError('--resume ke saath GOAL mat do -- saved session ka goal use hota hai.')
    if not goal and (not resume):
        raise click.UsageError('GOAL zaroori hai (ya --resume use karein).')
    if not goal:
        goal = ''

    if native:
        from saleha.core import intent_kernel
        if not intent_kernel.is_available():
            raise click.ClickException(f"Native intent kernel binary not found. Build with: {intent_kernel.BUILD_HINT}")
        if context_dir:
            from saleha.core.cognitive.cpg_context_slicer import cpg_context_slicer
            from saleha.core.rag.repo_context_packer import RepoContextPacker
            try:
                packer = RepoContextPacker(root_dir=context_dir)
                packed = packer.pack(goal)
                if packed and len(packed.splitlines()) > 40:
                    h_slice = cpg_context_slicer.slice_hierarchical(packed, max_tokens=2048)
                    goal = f"{goal}\n\n{h_slice.render_prompt_context()}"
                    console.print(
                        f"[bold cyan]CPG AST Slicer:[/] Compressed repository context by "
                        f"[bold green]{h_slice.compression_ratio}%[/bold green] ({h_slice.total_tokens_est} est tokens)"
                    )
            except Exception as slice_err:
                console.print(f"[dim]Context slicing skipped (non-fatal): {slice_err}[/dim]")
        console.print(f"[bold cyan]Dispatching to Rust Intent Kernel:[/] {goal[:120]}")
        res = intent_kernel.run_mission(goal)
        if res.get("returncode") == 0:
            console.print(Panel(str(res.get("stdout", "")), title="Native Kernel Mission Output", border_style="green"))
        else:
            err_msg = "\n".join(str(res.get(k)) for k in ("stdout", "stderr", "detail") if res.get(k)) or "kernel returned no output"
            console.print(Panel(err_msg, title="Native Kernel Error", border_style="red"))
            raise click.ClickException("Native execution failed.")
        return

    orchestrator = _cmds.SalehaOrchestrator(model=model, max_healing_attempts=max_attempts, profile=profile)
    if as_json:
        with contextlib.redirect_stdout(io.StringIO()):
            result = orchestrator.execute_task(
                goal, profile=profile, auto_commit=commit, context_dir=context_dir,
                generate_tests=tests, resume_session=resume,
                use_octopus=octopus, use_multi_reality=multi_reality, synthesize_rtl=rtl,
                use_ttc=ttc, full_consensus=full_consensus,
            )
    else:
        profile_info = f'\n[bold cyan] Profile:[/] {profile}' if profile else ''
        context_info = f'\n[bold cyan] Repo Context:[/] {context_dir}' if context_dir else ''
        tests_info = '\n[bold cyan] Real Tests:[/] enabled' if tests else ''
        resume_info = '\n[bold cyan]⏯️ Mode:[/] RESUME last checkpoint' if resume else ''
        octopus_info = '\n[bold cyan] Octopus Mesh:[/] enabled' if octopus else ''
        mr_info = '\n[bold cyan] Multi-Reality:[/] enabled' if multi_reality else ''
        rtl_info = '\n[bold cyan][FAST] Silicon RTL:[/] enabled' if rtl else ''
        console.print(Panel.fit(
            f"[bold cyan] Goal:[/] {goal or '(from checkpoint)'}\n"
            f"[bold cyan] Model:[/] {model}{profile_info}{context_info}{tests_info}{resume_info}{octopus_info}{mr_info}{rtl_info}\n"
            f"[bold cyan] Max Attempts:[/] {max_attempts}",
            title='[bold green]Saleha Orchestrator[/]',
            border_style='green',
        ))
        with Progress(SpinnerColumn(), TextColumn('[progress.description]{task.description}'), console=console, disable=stream) as progress:
            progress.add_task('[cyan]Processing...', total=None)
            _cb = None
            if stream:

                def _cb(token: str) -> None:
                    console.print(token, end='')
            result = orchestrator.execute_task(
                goal, profile=profile, auto_commit=commit, context_dir=context_dir,
                generate_tests=tests, resume_session=resume, on_token=_cb,
                use_octopus=octopus, use_multi_reality=multi_reality, synthesize_rtl=rtl,
                use_ttc=ttc, full_consensus=full_consensus,
            )
            if stream:
                console.print('\n[dim]── stream end ──[/]')
    if as_json:
        payload = {'success': result.success, 'final_code': result.final_code, 'attempts': result.attempts, 'profile_used': getattr(result, 'profile_used', ''), 'log': result.log,
                   'verified': getattr(result, 'verified', False),
                   'unverified_reason': getattr(result, 'unverified_reason', ''),
                   'genome_id': getattr(result, 'genome_id', ''),
                   'dna_error': getattr(result, 'dna_error', '')}
        click.echo(json.dumps(payload, ensure_ascii=True))
        if not result.success:
            raise click.exceptions.Exit(1)
        return
    console.print()
    _genome = getattr(result, 'genome_id', '')
    if _genome:
        console.print(f'[dim]identity: genome {_genome[:12]}[/]')
    elif getattr(result, 'dna_error', ''):
        console.print(f'[yellow]identity: not verified -- {result.dna_error}[/]')
    if result.success:
        console.print(Panel(f'[bold green][OK] SUCCESS[/] in {result.attempts} attempt(s)', border_style='green'))
        # `verified` is a stronger claim than `success`: it means the code was
        # actually executed and ran clean. A caveat must be shown, not implied.
        _reason = getattr(result, 'unverified_reason', '')
        if _reason:
            console.print(f'[yellow][WARN] {_reason}[/]')
        console.print('\n[bold cyan] Generated Code:[/]')
        syntax = Syntax(result.final_code, 'python', theme='monokai', line_numbers=True)
        console.print(syntax)
        if getattr(result, 'rtl_spec', None):
            console.print('\n[bold green][FAST] Direct Silicon Verilog RTL Synthesized:[/]')
            console.print(Syntax(result.rtl_spec.verilog_code, 'verilog', theme='monokai', line_numbers=True))
        if execute:
            console.print('\n[bold yellow] Executing Code...[/]')
            executor = CodeExecutor()
            exec_result = executor.execute(result.final_code)
            if exec_result.success:
                console.print(Panel('[bold green][OK] Execution Successful[/]', border_style='green'))
                if exec_result.output:
                    console.print('\n[bold cyan] Output:[/]')
                    console.print(exec_result.output)
            else:
                console.print(Panel('[bold red][FAIL] Execution Failed[/]', border_style='red'))
                if exec_result.error:
                    console.print(f'\n[red]Error:[/] {exec_result.error}')
    else:
        # A goal too vague to act on is a question, not a failure. Rendering it
        # as "[FAIL] FAILED after 0 attempt(s)" hid the one thing the user could do
        # about it -- the question itself only appeared under --verbose.
        if '' in (result.log or ''):
            ask = result.log[result.log.index(''):].strip()
            console.print(Panel(ask, title='[bold yellow]Need one detail[/]',
                                border_style='yellow'))
        else:
            console.print(Panel(f'[bold red][FAIL] FAILED[/] after {result.attempts} attempt(s)', border_style='red'))
    if verbose:
        console.print('\n[bold yellow] Execution Log:[/]')
        console.print(result.log)

@cli.command()
@click.argument('goal')
@click.option('--dir', 'root_dir', default='.', type=click.Path(exists=True, file_okay=False), help='Repository root the agent operates in')
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--max-steps', default=12, type=click.IntRange(1, 40), help='Maximum think-act steps')
@click.option('--write', is_flag=True, help='Allow write_file tool (still gated by SALEHA_APPROVAL)')
@click.option('--timeout', default=300, type=click.IntRange(30, 7200), show_default=True,
              help='Wall-clock budget for the whole run, in seconds. Raise it for larger '
                   'or reasoning models -- they spend far longer per turn.')
@click.option('--json', 'as_json', is_flag=True, help='Machine-readable transcript')
@click.option('--repo-graph', 'repo_graph', is_flag=True,
              help='Give the agent find_importers (who imports a file), backed by the '
                   'saved cross-file graph in <dir>/.saleha/. Off by default: its effect on '
                   'small models has not been measured.')
@click.option('--subagents', is_flag=True,
              help='Give the agent spawn_subagents so it can delegate independent '
                   'read-only tasks to parallel child agents. Off by default: costs extra '
                   'model calls.')
@click.option('--background-subagents', 'background_subagents', is_flag=True,
              help='Also give the agent spawn_background/check_task/cancel_task/list_tasks '
                   'so children keep running while the parent works. Enables --subagents.')
@click.option('--context-brain', 'context_brain', is_flag=True,
              help='Pre-load bounded repo-map context and remembered solutions into the '
                   'prompt. Off by default: costs prompt tokens on small models.')
@click.option('--policy', 'policy', default=None,
              type=click.Choice(['readonly', 'standard', 'trusted']),
              help='Tool policy profile applied before the run starts.')
@click.option('--audit-log', 'audit_log', default=None,
              help='Append every tool call and result as JSONL to this file.')
@click.option('--scope', 'scopes', multiple=True,
              help='Restrict file tools to this workspace-relative directory (repeatable).')
@click.option('--shell', 'enable_shell', is_flag=True,
              help='Give the agent run_command: policy-screened shell commands in the '
                   'workspace (nested shells, inline code, destructive/network/git-write '
                   'commands blocked; mutating commands need --write).')
@click.option('--aiep-native', 'enable_aiep_native', is_flag=True,
              help='Give the agent run_aiep_native_task: run one task lifecycle through '
                   'the compiled aiep-server Rust runtime over localhost HTTP.')
@click.option('--lean', 'lean_mode', is_flag=True,
              help='Use the minimal 5-tool shell-first coding loop with Ollama/local/cloud fallback.')
@click.option('--verify-cmd', 'verify_cmd', default=None,
              help='Shell command whose exit code 0 gates finish() in --lean or --octopus-arms mode.')
@click.option('--octopus-arms', 'octopus_arms', default=0, type=int,
              help='Run N diverse isolated parallel arms (requires --verify-cmd; implies --lean).')
@click.option('--dpo-out', 'dpo_out', default=None,
              help='JSONL path for SHA-256 deduplicated (chosen, rejected) DPO pairs from Octopus.')
@click.option('--auto-start-ollama', 'auto_start_ollama', is_flag=True,
              help='Auto-start installed ollama serve when running --lean and Ollama is stopped.')
def agent(goal: str, root_dir: str, model: str, max_steps: int, write: bool,
          timeout: int, as_json: bool, repo_graph: bool, subagents: bool,
          background_subagents: bool = False, context_brain: bool = False,
          policy: Optional[str] = None, audit_log: Optional[str] = None,
          scopes: tuple[str, ...] = (), enable_shell: bool = False,
          enable_aiep_native: bool = False, lean_mode: bool = False,
          verify_cmd: Optional[str] = None, octopus_arms: int = 0,
          dpo_out: Optional[str] = None, auto_start_ollama: bool = False) -> None:
    """Autonomous agent that thinks, uses tools, and investigates a repo.

    Example: saleha agent "find all API endpoints missing auth checks" --dir ./src
    """
    if lean_mode or octopus_arms > 0:
        from saleha.core.loop.minimal_coding_loop import MinimalCodingLoop
        from saleha.core.loop.octopus_minimal import (
            OctopusMinimalRunner,
            default_diverse_arms,
        )
        from saleha.core.platform.runtime_bootstrap import (
            ProviderLoopAdapter,
            build_resilient_provider,
        )

        target_model = 'qwen2.5-coder:3b' if model == 'auto' else model
        provider = build_resilient_provider(auto_start_ollama=auto_start_ollama)

        def _make_adapter() -> ProviderLoopAdapter:
            return ProviderLoopAdapter(provider, model=target_model)

        if octopus_arms > 0:
            if not verify_cmd:
                raise click.UsageError('--octopus-arms requires --verify-cmd for grounded judging.')
            arms = default_diverse_arms(_make_adapter, max_steps=max_steps)[: max(1, octopus_arms)]
            runner = OctopusMinimalRunner(root_dir, timeout_sec=float(timeout))
            o_res = runner.run(
                goal,
                verify_cmd,
                arms,
                apply_winner=write,
                dpo_path=dpo_out,
            )
            payload = {
                'success': o_res.solved,
                'verification': 'tests passed' if o_res.solved else 'NOT verified',
                'winner': o_res.winner_name,
                'diff_lines': o_res.winner_diff_lines,
                'applied_files': o_res.applied_files,
                'dpo_pair_written': o_res.dpo_pair_written,
                'seconds': o_res.seconds,
            }
            if as_json:
                click.echo(json.dumps(payload, ensure_ascii=True))
            else:
                border = 'green' if o_res.solved else 'red'
                console.print(Panel(
                    f"Winner: {o_res.winner_name or 'none'}\n"
                    f"Diff lines: {o_res.winner_diff_lines}\n"
                    f"Applied: {', '.join(o_res.applied_files) or 'none'}\n"
                    f"DPO written: {o_res.dpo_pair_written}\n"
                    f"Time: {o_res.seconds}s",
                    title=f'Octopus Minimal ({len(arms)} arms)',
                    border_style=border,
                ))
            if not o_res.solved:
                raise SystemExit(1)
            return

        loop_lean = MinimalCodingLoop(
            _make_adapter(),
            root_dir,
            max_steps=max_steps,
            verify_command=verify_cmd,
            allow_write=write,
            allow_shell=bool(enable_shell or verify_cmd),
            timeout_sec=float(timeout),
        )
        l_res = loop_lean.run(goal)
        payload = {
            'success': l_res.verified if verify_cmd else l_res.finished,
            'verified': l_res.verified,
            'finished': l_res.finished,
            'summary': l_res.summary,
            'stop_reason': l_res.stop_reason,
            'files_changed': l_res.files_changed,
            'verify_exit_code': l_res.verify_exit_code,
            'seconds': l_res.seconds,
        }
        if as_json:
            click.echo(json.dumps(payload, ensure_ascii=True))
        else:
            border = 'green' if payload['success'] else 'red'
            console.print(Panel(
                f"Summary: {l_res.summary or l_res.stop_reason}\n"
                f"Verified: {l_res.verified} (exit_code={l_res.verify_exit_code})\n"
                f"Changed: {', '.join(l_res.files_changed) or 'none'}\n"
                f"Time: {l_res.seconds}s",
                title='Saleha Lean Coding Loop',
                border_style=border,
            ))
        if not payload['success']:
            raise SystemExit(1)
        return

    # The calls go through _cmds (so tests can patch them), but the dependency
    # is real: these imports keep it visible to static import graphs
    # (repo_graph's importer lookup relies on them).
    from saleha.agents.base_agent import BaseAgent  # noqa: F401
    from saleha.core.loop.agentic_loop import AgentLoop  # noqa: F401
    # Fast path first. A folder whose tests import a local module is what the
    # tourist solver handles in 1-3 model calls instead of up to --max-steps
    # loop turns (measured on 30 such tasks: the loop averaged ~400 s each).
    # On failure it restores the file and the full agent below takes over.
    # SALEHA_TOURIST_FIRST=0 turns it off.
    if write and os.environ.get('SALEHA_TOURIST_FIRST', '1') != '0':
        import saleha.core.loop.tourist_solver as _ts
        if _ts.understand(root_dir, goal=goal)[0] is not None:
            # An explicit --model is used for every call; --timeout bounds
            # the fast path too, instead of it running on its own clock.
            explicit = None if model == 'auto' else model
            fast = _ts.solve(goal, root_dir, restore_on_failure=True,
                             fast_model=explicit, deep_model=explicit, time_budget=float(timeout),
                             on_event=None if as_json else (lambda m: console.print(f'[dim]fast path: {m}[/]')))
            if fast.success:
                message = f'DONE (fast path: {fast.model_calls} model call(s), {fast.seconds}s, tests pass)'
                if as_json:
                    click.echo(json.dumps({'success': True, 'verification': 'tests passed',
                                           'final_message': message, 'error': '', 'steps': []},
                                          ensure_ascii=True))
                else:
                    console.print(Panel(message, title='[green]Agent Finished - tests passed[/]',
                                        border_style='green'))
                return
            if not as_json:
                console.print(f'[yellow]fast path did not pass the tests ({fast.reason}); '
                              f'running the full agent[/]')
    # The tool list here was hardcoded and stale: it omitted get_file_outline,
    # find_symbols and -- most misleadingly -- patch_file, the tool a user has
    # to know about to ask for an actual fix. The loop's own dispatch table
    # has always had all eight, and the system prompt builds its list from
    # that table, so only this panel was wrong.
    read_tools = 'list_dir, read_file, get_file_outline, find_symbols, search_repo, run_code'
    tool_line = read_tools + (', patch_file, write_file' if write else '')
    if subagents or background_subagents:
        tool_line += ', spawn_subagents'
    if background_subagents:
        tool_line += ', spawn_background, check_task, cancel_task, list_tasks'
    if enable_shell:
        tool_line += ', run_command (shell)'
    if enable_aiep_native:
        tool_line += ', run_aiep_native_task (aiep-native)'
    console.print(Panel.fit(f"[bold cyan] Goal:[/] {goal}\n[bold cyan] Root:[/] {os.path.abspath(root_dir)}\n[bold cyan] Tools:[/] {tool_line}\n[bold cyan] Max Steps:[/] {max_steps}\n[bold cyan]⏱ Timeout:[/] {timeout}s", title='[bold green] Saleha Autonomous Agent[/]', border_style='green'))
    # timeout_sec was never passed, so every run silently took AgentLoop's
    # 300s default however big --max-steps was. Measured: a qwen3:8b control
    # run against a real repo bug was killed at step 5 by that ceiling while
    # it was still making genuine progress (it reached the outline in two
    # steps, where the 3B model needed a rejection first). The experiment had
    # measured a hardcoded limit rather than the model -- and a user picking a
    # larger model hits exactly the same wall with no flag to raise it.
    enable_subagents = bool(subagents or background_subagents)
    loop = _cmds.AgentLoop(
        agent=_cmds.BaseAgent(role='Agent', model=model), root_dir=root_dir,
        max_steps=max_steps, allow_write=write, timeout_sec=float(timeout),
        enable_repo_graph=repo_graph, enable_subagents=enable_subagents,
        enable_background_tasks=background_subagents,
        enable_context_brain=context_brain, policy_profile=policy,
        enable_shell=enable_shell,
        enable_aiep_native=enable_aiep_native,
        audit_log_path=audit_log, path_scopes=list(scopes) or None)
    result = loop.run(goal, on_event=lambda ev: None if as_json else console.print(f"[dim]step {ev.get('step')}[/] [cyan]{ev.get('action')}[/] -> {_cmds._one_line(ev.get('observation', ''))}"))
    if as_json:
        click.echo(json.dumps({'success': result.success, 'verification': result.verification, 'final_message': result.final_message, 'error': result.error, 'steps': [{'step': s.step, 'action': s.action, 'args': s.args_preview, 'observation': s.observation[:500]} for s in result.steps]}, ensure_ascii=True))
    else:
        # A success that changed files without passing tests is shown in
        # yellow with the reason, never under the same green as a verified one.
        if not result.success:
            title, style = '[red]Agent Stopped[/]', 'red'
        elif result.verification.startswith('NOT verified'):
            title, style = f'[yellow]Agent Finished - {result.verification}[/]', 'yellow'
        elif result.verification:
            title, style = f'[green]Agent Finished - {result.verification}[/]', 'green'
        else:
            title, style = '[green]Agent Finished - no files changed[/]', 'green'
        # Model text is data, not markup: "[x]" in an answer must print as-is.
        from rich.markup import escape
        console.print(Panel(escape(result.final_message or result.error), title=title, border_style=style))
        console.print(f'[dim]{len(result.steps)} step(s) used[/]')
    if not result.success:
        raise click.exceptions.Exit(1)

@cli.command(name='tourist')
@click.argument('goal')
@click.option('--dir', 'root_dir', default='.', type=click.Path(exists=True, file_okay=False),
              help='Folder whose tests must pass')
@click.option('--stress', is_flag=True, help='After the tests pass, stress-test against a brute force')
@click.option('--cloud', is_flag=True, help='Escalate hard cases to Claude (Claude Code CLI) instead of the local deep model')
@click.option('--json', 'as_json', is_flag=True, help='Machine-readable result')
def tourist_cmd(goal: str, root_dir: str, stress: bool, cloud: bool, as_json: bool) -> None:
    """
    Fast solver: read the tests, write once, run, repair -- few model calls.

    Everything that needs no model (finding the tests, the target file, the
    asserts; running the tests) is done by code. Succeeds only when the real
    tests pass. Example: saleha tourist "reverse a string" --dir ./task
    """
    from dataclasses import asdict

    import saleha.core.loop.tourist_solver as ts

    r = ts.solve(goal, root_dir, stress=stress, deep_model=ts.CLOUD_MODEL if cloud else None,
                 on_event=None if as_json else (lambda m: console.print(f'[dim]{m}[/]')))
    if as_json:
        click.echo(json.dumps({'success': r.success, 'final_message': 'DONE' if r.success else 'FAILED',
                               **asdict(r)}, ensure_ascii=True))
    else:
        colour = 'green' if r.success else ('yellow' if r.verdict == 'NOT_RUN' else 'red')
        from rich.markup import escape
        console.print(Panel(escape(r.reason) + f' -- {r.model_calls} model call(s), {r.seconds}s',
                            title=f'[{colour}]{r.verdict}[/]', border_style=colour))
    if not r.success:
        raise click.exceptions.Exit(1)


@cli.command()
@click.argument('goal')
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def plan(goal: str, model: str, as_json: bool) -> None:
    """
    Generate task plan only (no code generation)
    
    Example: saleha plan "Build a web scraper"
    """
    planner = _cmds.PlannerAgent(model=model)
    if as_json:
        with contextlib.redirect_stdout(io.StringIO()):
            result = planner.create_plan(goal)
    else:
        console.print(Panel.fit(f'[bold cyan] Goal:[/] {goal}', title='[bold green]Saleha Planner[/]', border_style='green'))
        with Progress(SpinnerColumn(), TextColumn('[progress.description]{task.description}'), console=console) as progress:
            progress.add_task('[cyan]Planning...', total=None)
            result = planner.create_plan(goal)
    if as_json:
        click.echo(json.dumps({'success': result.success, 'steps': result.steps, 'recommendation': result.recommendation, 'error': result.raw_response if not result.success else ''}, ensure_ascii=False))
        if not result.success:
            raise click.exceptions.Exit(1)
        return
    console.print()
    if result.success:
        console.print(Panel(f'[bold green][OK] Plan Generated[/] (Recommendation: {result.recommendation})', border_style='green'))
        console.print('\n[bold cyan] Plan Steps:[/]')
        for i, step in enumerate(result.steps, 1):
            console.print(f' [yellow]{i}.[/] {step}')
    else:
        console.print(Panel('[bold red][FAIL] Planning Failed[/]', border_style='red'))
        console.print(result.raw_response)

@cli.command()
@click.argument('task')
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
@click.option('--output', type=click.Path(dir_okay=False), help='Write generated code to a file')
def code(task: str, model: str, as_json: bool, output: Optional[str]) -> None:
    """
    Generate code for a specific task
    
    Example: saleha code "Create a function to sort a list"
    """
    coder = _cmds.CoderAgent(model=model)
    if as_json:
        with contextlib.redirect_stdout(io.StringIO()):
            result = coder.generate_code(task)
    else:
        console.print(Panel.fit(f'[bold cyan] Task:[/] {task}', title='[bold green]Saleha Coder[/]', border_style='green'))
        with Progress(SpinnerColumn(), TextColumn('[progress.description]{task.description}'), console=console) as progress:
            progress.add_task('[cyan]Generating code...', total=None)
            result = coder.generate_code(task)
    if as_json:
        saved_to = ''
        if output and result.success:
            validation = _cmds.TesterAgent().test_code(result.code)
            if validation.passed:
                with open(output, 'w', encoding='utf-8') as f:
                    f.write(result.code + '\n')
                saved_to = output
            else:
                result.success = False
                result.error = f'{validation.error_type}: {validation.error_message}'
        click.echo(json.dumps({'success': result.success, 'code': result.code, 'error': result.error, 'attempts': result.attempts, 'model_used': result.model_used, 'saved_to': saved_to}, ensure_ascii=False))
        if not result.success:
            raise click.exceptions.Exit(1)
        return
    console.print()
    if result.success:
        console.print(Panel(f'[bold green][OK] Code Generated[/] in {result.attempts} attempt(s)', border_style='green'))
        console.print('\n[bold cyan] Code:[/]')
        syntax = Syntax(result.code, 'python', theme='monokai', line_numbers=True)
        console.print(syntax)
        if output:
            validation = _cmds.TesterAgent().test_code(result.code)
            if validation.passed:
                with open(output, 'w', encoding='utf-8') as f:
                    f.write(result.code + '\n')
                console.print(f'\n[bold green][OK] Saved generated code to:[/] {output}')
            else:
                console.print(Panel(f'[bold red][FAIL] Save cancelled[/] - generated code failed validation\n{validation.error_type}: {validation.error_message}', border_style='red'))
    else:
        console.print(Panel('[bold red][FAIL] Code Generation Failed[/]', border_style='red'))
        console.print(result.error)

@cli.command()
@click.argument('question')
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def ask(question: str, model: str, as_json: bool) -> None:
    """Ask Saleha a normal question without starting the interactive shell."""
    agent = _cmds.BaseAgent(role='Assistant', model=model)
    result = agent.think(question)
    if as_json:
        payload = {'success': result.success, 'content': result.content, 'error': result.error_message, 'model_used': result.model_used, 'response_time': result.response_time}
        click.echo(json.dumps(payload, ensure_ascii=False))
        if not result.success:
            raise click.exceptions.Exit(1)
        return
    if result.success:
        console.print(result.content)
    else:
        console.print(f'[red]Error:[/] {result.error_message}')
        raise click.exceptions.Exit(1)

@cli.command()
@click.option('--json', 'as_json', is_flag=True, help='Print a machine-readable JSON response')
def agents(as_json: bool) -> None:
    """Show dynamic agent profiles loaded from saleha/skills/."""
    _cmds.profile_registry.reload()
    loaded_profiles = _cmds.profile_registry.list_profiles()
    if not loaded_profiles:
        if as_json:
            click.echo(json.dumps({'profiles': []}, ensure_ascii=False))
            return
        console.print('[yellow]No agent profiles are currently loaded.[/]')
        return
    if as_json:
        click.echo(json.dumps({'profiles': [{'id': p.id, 'name': p.name, 'version': p.version, 'goals': p.goals, 'tools': p.allowed_tools, 'source_file': os.path.basename(p.source_file)} for p in loaded_profiles]}, ensure_ascii=False))
        return
    table = Table(title=' Loaded Agent Profiles', show_header=True, header_style='bold magenta')
    table.add_column('ID', style='cyan')
    table.add_column('Role Name', style='green')
    table.add_column('Ver', justify='center', style='dim')
    table.add_column('Goals / Summary', style='yellow')
    table.add_column('File', style='dim')
    for p in sorted(loaded_profiles, key=lambda x: x.id):
        summary = p.goals[0] if p.goals else p.system_prompt[:50] + '...' if p.system_prompt else '-'
        table.add_row(p.id, p.name, p.version, summary[:60], os.path.basename(p.source_file))
    console.print(table)

@cli.command()
@click.option('--profile', '-p', default=None, help='Initial agent profile (e.g. architect, sde, security)')
@click.option('--model', '-m', default='auto', help='Model to use')
def chat(profile: Optional[str], model: str) -> None:
    """Start an interactive pair-programming shell with Saleha agents."""
    _cmds.start_repl(initial_profile=profile, model=model)

@cli.command()
@click.option('--profile', '-p', default=None, help='Initial agent profile (e.g. architect, sde, security)')
@click.option('--model', '-m', default='auto', help='Model to use')
def repl(profile: Optional[str], model: str) -> None:
    """Alias for 'saleha chat'."""
    _cmds.start_repl(initial_profile=profile, model=model)

@cli.command()
@click.argument('goal')
@click.option('--dir', 'root_dir', default='.', type=click.Path(exists=True, file_okay=False), help='Target repository root (default: current dir)')
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--apply', is_flag=True, help='Actually write changes (default: dry-run plan only)')
@click.option('--json', 'as_json', is_flag=True, help='Machine-readable edit plan')
def edit(goal: str, root_dir: str, model: str, apply: bool, as_json: bool) -> None:
    """Plan (and optionally apply) multi-file edits across an existing repo.

    Example dry-run:  saleha edit "add retry logic to API calls" --dir ./src
    Example apply:    saleha edit "rename helper.py to utils" --dir . --apply
    """
    from saleha.core.editing.multi_file_editor import MultiFileEditor
    coder = _cmds.CoderAgent(model=model)
    editor = MultiFileEditor(coder_agent=coder, root_dir=root_dir)
    mode_label = '[bold red]APPLY[/]' if apply else '[bold yellow]DRY-RUN[/]'
    console.print(Panel.fit(f'[bold cyan] Goal:[/] {goal}\n[bold cyan] Root:[/] {os.path.abspath(root_dir)}\n[bold cyan] Mode:[/] {mode_label}', title='[bold green] Saleha Multi-File Editor[/]', border_style='green'))
    result = editor.edit(goal, apply=apply)
    if as_json:
        click.echo(json.dumps({'success': result.success, 'applied': result.applied, 'rolled_back': result.rolled_back, 'errors': result.errors, 'edits': [{'path': e.path, 'action': e.action, 'lines': e.lines_changed} for e in result.edits]}, ensure_ascii=True))
        if not result.success:
            raise click.exceptions.Exit(1)
        return
    if result.edits:
        table = Table(title=f'Edit Plan ({len(result.edits)} file(s))')
        table.add_column('Action', style='yellow')
        table.add_column('Path', style='cyan')
        table.add_column('Lines', justify='right')
        for e in result.edits:
            table.add_row(e.action, e.path, str(e.lines_changed))
        console.print(table)
        from rich.syntax import Syntax as _Syntax
        for e in result.edits:
            if e.diff:
                console.print(f'\n[bold cyan] Diff: {e.path}[/]')
                console.print(_Syntax(e.diff, 'diff', theme='monokai'))
    if result.success and result.applied:
        console.print(f'[green][OK] {len(result.edits)} file(s) written atomically.[/]')
    elif result.success:
        console.print('[yellow]Dry-run only. Re-run with [bold]--apply[/] to write changes.[/]')
    else:
        for err in result.errors[:6]:
            console.print(f'[red]• {err}[/]')
        if result.rolled_back:
            console.print('[red]↩️ Changes rolled back -- disk untouched.[/]')
        raise click.exceptions.Exit(1)

@cli.command(name='profile')
@click.argument('code_snippet')
def profile_cmd(code_snippet: str) -> None:
    """
    Profile execution latency, memory footprint, and GC overhead.
    
    Example: saleha profile "sum([i**2 for i in range(100000)])"
    """
    from saleha.core.telemetry.performance_profiler import performance_profiler
    console.print(f'[bold cyan]⏱️ Profiling snippet:[/] [yellow]{code_snippet}[/]')

    def target_exec() -> None:
        exec(code_snippet, {})  # noqa: SEC002 -- saleha: allow-exec; profiling a user snippet IS this command's job
    _, m = performance_profiler.profile_callable(target_exec)
    if m.success:
        console.print('\n[bold green][OK] Execution Profile Completed:[/]')
        console.print(f'  • Duration: [cyan]{m.duration_ms} ms[/]')
        console.print(f'  • Peak Memory: [yellow]{m.peak_memory_mb} MB[/]')
        console.print(f'  • Current Memory: {m.current_memory_mb} MB')
        console.print(f'  • GC Collections: {m.gc_collections}\n')
    else:
        console.print(f'[bold red][FAIL] Execution failed:[/] {m.error}\n')

@cli.command()
@click.option('--live', is_flag=True, help='Run auto-refreshing live dashboard')
@click.option('--refresh', default=2.0, help='Refresh interval in seconds (for live mode)')
def dashboard(live: bool, refresh: float) -> None:
    """Render the Saleha multi-agent operations dashboard."""
    if live:
        _cmds.run_live_dashboard(refresh_seconds=refresh)
    else:
        _cmds.render_dashboard()

@cli.command()
@click.option('--live', is_flag=True, help='Run auto-refreshing live dashboard')
@click.option('--refresh', default=2.0, help='Refresh interval in seconds (for live mode)')
def ui(live: bool, refresh: float) -> None:
    """Alias for 'saleha dashboard'."""
    if live:
        _cmds.run_live_dashboard(refresh_seconds=refresh)
    else:
        _cmds.render_dashboard()

@cli.command()
def status() -> None:
    """
    Show Saleha system status
    """
    console.print(Panel.fit('[bold green]Saleha System Status[/]', border_style='green'))
    import urllib.request

    from saleha.core.platform.ollama_endpoint import ollama_base_url
    base_url = ollama_base_url()
    try:
        with urllib.request.urlopen(f'{base_url}/api/version', timeout=2) as resp:
            ollama_alive = resp.status == 200
    except OSError:
        ollama_alive = False
    if ollama_alive:
        from saleha.core.platform.smart_router import get_installed_ollama_models
        live_models = get_installed_ollama_models()
        if live_models:
            console.print(f'[green][OK] Ollama:[/] Connected ({len(live_models)} model(s) installed)')
            console.print(f"[green] Models:[/] {', '.join(sorted(live_models)[:8])}")
        else:
            console.print('[green][OK] Ollama:[/] Connected (koi model installed nahi mila)')
    else:
        console.print(f'[red][FAIL] Ollama:[/] Not reachable at {base_url}')
    router = _cmds.SmartRouter()
    stats = router.get_all_stats()
    total_uses = sum((s['uses'] for s in stats.values()))
    console.print(f'\n[cyan]Total Tasks Processed:[/] {total_uses}')
    console.print(f'[cyan]Models Available:[/] {len(router.models)}')

@cli.command()
@click.option('--model', '-m', default='auto', help='Model to use')
def interactive(model: str) -> None:
    """
    Start interactive Saleha shell
    
    Example: saleha interactive
    """
    console.print(Panel.fit("[bold green]Saleha Interactive Shell[/]\nType 'exit' or 'quit' to leave\nType 'help' for commands\nType 'code: <task>' for coding tasks", border_style='green'))
    orchestrator = _cmds.SalehaOrchestrator(model=model)
    while True:
        try:
            user_input = console.input('\n[bold cyan]Saleha>[/] ').strip()
            if not user_input:
                continue
            if user_input.lower() in ['exit', 'quit']:
                console.print('[yellow]Goodbye![/]')
                break
            if user_input.lower() == 'help':
                console.print('\n[bold]Commands:[/]')
                console.print(' [cyan]code: <task>[/] - Coding task')
                console.print(' [cyan]<question>[/] - Normal chat')
                console.print(' [cyan]exit[/] - Exit shell')
                console.print(' [cyan]help[/] - Show this help\n')
                continue
            is_coding = user_input.lower().startswith('code:')
            if is_coding:
                task = user_input[5:].strip()
                result = orchestrator.execute_task(task)
                if result.success:
                    console.print(f'\n[green][OK] Success![/] ({result.attempts} attempts)')
                    console.print('\n[bold]Code:[/]')
                    syntax = Syntax(result.final_code, 'python', theme='monokai', line_numbers=True)
                    console.print(syntax)
                else:
                    console.print(f'\n[red][FAIL] Failed![/] ({result.attempts} attempts)')
            else:
                agent = _cmds.BaseAgent(role='Assistant', model=model)
                response = agent.think(user_input)
                if response.success:
                    console.print(f'\n[green]Saleha:[/] {response.content}')
                else:
                    console.print(f'\n[red]Error:[/] {response.error_message}')
        except KeyboardInterrupt:
            console.print('\n[yellow]Interrupted![/]')
            break
        except EOFError:
            break

@cli.command()
def tui() -> None:
    """Launch full-screen interactive Terminal TUI Canvas IDE."""
    _cmds.start_tui_canvas(console)

@cli.command()
def canvas() -> None:
    """Alias for 'saleha tui'."""
    _cmds.start_tui_canvas(console)

@cli.command(name='stream')
@click.argument('prompt')
@click.option('--model', '-m', default='auto', help='Model to stream from')
def stream_cmd(prompt: str, model: str) -> None:
    """Stream generated tokens in real-time with typewriter syntax highlighting."""
    from saleha.core.ui.streaming_ui import streaming_ui
    streaming_ui.stream_to_terminal(model=model, prompt=prompt, title='Saleha Stream')

@cli.command(name='debug-repl')
def repl_cmd() -> None:
    """Start an interactive stateful Python AI REPL & live variable debugger.

    (Previously registered as 'repl', which silently overwrote the
    'saleha repl --profile' chat alias -- hence the rename.)
    """
    from saleha.core.loop.debugger_repl import repl
    repl.interactive_loop()

@cli.command(name='hud')
@click.option('--once', is_flag=True, help='Render a single static snapshot without live loop')
@click.option('--rate', default=1.0, help='Refresh interval in seconds')
def hud_cmd(once: bool, rate: float) -> None:
    """
    Live interactive Terminal Heads-Up Display (HUD) with real-time telemetry and hotkeys.
    
    Example: saleha hud
    """
    from saleha.cli.terminal_hud import terminal_hud
    if once:
        terminal_hud.render_once()
    else:
        terminal_hud.run_live(refresh_rate=rate)

@cli.command(name='dashboard')
def dashboard_cmd() -> None:
    """Launch terminal rich operations dashboard."""
    _cmds.render_dashboard()

@cli.command(name='ui')
def ui_cmd() -> None:
    """Launch terminal dashboard (alias)."""
    _cmds.render_dashboard()

@cli.command(name='watch-ai')
@click.argument('directory', default='.')
def watch_ai_cmd(directory: str) -> None:
    """
    Start Real-Time File Watcher with instant inline syntax & security hints.
    
    Example: saleha watch-ai .
    """
    from saleha.core.ui.realtime_watcher import RealtimeWatcher
    watcher = RealtimeWatcher(root_dir=directory)
    console.print(f'[bold green] Saleha Watch-AI is actively monitoring:[/] [cyan]{os.path.abspath(directory)}[/]')
    console.print('[dim]Edit any .py/.js/.ts file to see real-time suggestions. Press Ctrl+C to stop.[/]')

    def on_event(ev: Any) -> None:
        if ev.suggestions:
            console.print(f'\n[bold yellow][FAST] File changed:[/] {ev.path}')
            for s in ev.suggestions:
                console.print(f'  {s.format()}')
    watcher.on_change(on_event)
    watcher.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        watcher.stop()
        console.print('\n[yellow]Watch-AI stopped.[/]')

@cli.command(name='tui')
@click.option('--model', default='auto', help='Model to power the TUI session')
def tui_cmd(model: str) -> None:
    """
    Launch the full-screen interactive Terminal UI (Aider-style workspace).
    
    Example: saleha tui
    """
    from saleha.cli.tui_app import launch_tui
    launch_tui(model=model)

@cli.command('resume')
@click.argument('execution_id')
def resume_cli_cmd(execution_id: str) -> None:
    """Resume an interrupted swarm execution from its last saved checkpoint."""
    from saleha.cli.swarm_visualizer import visualizer
    from saleha.core.swarm.swarm_pipeline_engine import swarm_engine
    console.print(f'[bold cyan] Resuming Swarm Execution:[/] [yellow]{execution_id}[/]')
    try:
        res = swarm_engine.resume_swarm(execution_id)
        visualizer.render_execution_summary(res)
    except Exception as e:
        console.print(f'[bold red][FAIL] Failed to resume checkpoint:[/] {e}')

@cli.command('dev')
@click.option('--all', 'all_apps', is_flag=True, default=False, help='Launch backend server and frontend apps simultaneously')
@click.option('--port', default=8000, help='Backend server port')
def dev_cli_cmd(all_apps: bool, port: int) -> None:
    """Start local development server and client applications."""
    if all_apps:
        console.print('[bold cyan] Starting Saleha AI Multi-App Dev Ecosystem...[/bold cyan]')
        console.print('  • Backend Web Studio : http://127.0.0.1:8000')
        console.print('  • Next.js App Studio : http://localhost:3000')
        console.print('  • Astro Landing Page : http://localhost:4321')
        _cmds.run_web_studio(port=port, open_browser=True)
    else:
        _cmds.run_web_studio(port=port, open_browser=True)

@cli.command('chat')
def chat_cli_cmd() -> None:
    """Start interactive pair-programming chat playground."""
    from saleha.cli.chat_session import run_chat_repl
    run_chat_repl()

@cli.command('play')
def play_cli_cmd() -> None:
    """Alias for interactive chat playground."""
    from saleha.cli.chat_session import run_chat_repl
    run_chat_repl()

@cli.command('run-container')
@click.argument('code_or_file')
@click.option('--timeout', default=15.0, help='Hard timeout in seconds')
def run_container_cli_cmd(code_or_file: str, timeout: float) -> None:
    """Execute code inside isolated ephemeral Docker container with cgroup bounds."""
    from saleha.core.sandbox.ephemeral_container_runner import container_runner
    console.print('\n[bold cyan] Ephemeral Container Sandbox — Launching Execution...[/bold cyan]\n')
    res = container_runner.run_code(code_or_file, timeout_sec=timeout)
    status_color = 'green' if res.success else 'red'
    console.print(f"[{status_color}]● Execution {('SUCCESS' if res.success else 'FAILED')} ({res.duration_ms}ms)[/{status_color}]")
    console.print(f'  • Engine    : {res.isolation_engine}')
    console.print(f'  • Exit Code : {res.exit_code}\n')
    if res.output:
        console.print(Panel(res.output, title='[bold green]Stdout Output[/]', border_style='green'))
    if res.error:
        console.print(Panel(res.error, title='[bold red]Stderr / Diagnostic Output[/]', border_style='red'))

@cli.command('solve')
@click.argument('goal_or_issue')
@click.option('--dir', 'root_dir', default='.', type=click.Path(exists=True, file_okay=False), help='Target repository root directory')
@click.option('--model', '-m', default='auto', help='Model to use')
@click.option('--max-steps', default=15, type=click.IntRange(1, 50), help='Maximum agent steps')
@click.option('--branch', '-b', default=None, help='Custom fix branch name')
@click.option('--test-command', '-t', default=None, help='Verification command, e.g. "pytest -q"')
@click.option('--auto-pr', is_flag=True, help='Open a Pull Request on GitHub')
@click.option('--json', 'as_json', is_flag=True, help='Print machine-readable JSON response')
@click.option('--vdd', is_flag=True, help='Enforce Verification-Driven Development (Red -> Green -> Blast Radius)')
@click.option('--target-file', default=None, help='Target file to patch under VDD')
def solve_cmd(goal_or_issue: str, root_dir: str, model: str, max_steps: int,
              branch: Optional[str], test_command: Optional[str],
              auto_pr: bool, as_json: bool, vdd: bool = False,
              target_file: Optional[str] = None) -> None:
    """Autonomously investigate, patch, test, and resolve a software issue or task.

    Can take a numeric GitHub issue ('42'), issue URL, or natural language goal:
        saleha solve 42 --test-command "pytest -q"
        saleha solve "Fix division by zero in calc.py" --test-command "pytest tests/test_calc.py"
        saleha solve "Fix multiplication bug in calc.py" --vdd
    """
    import shlex

    test_argv = shlex.split(test_command) if test_command else None

    if vdd:
        from saleha.core.loop.vdd_orchestrator import VDDOrchestrator
        orchestrator = VDDOrchestrator(root_dir=root_dir)

        if not as_json:
            console.print(Panel.fit(
                f"[bold cyan] Task / Issue:[/] {goal_or_issue}\n"
                f"[bold cyan] Root:[/] {os.path.abspath(root_dir)}\n"
                f"[bold cyan][SEC] Mode:[/] [bold magenta]Verification-Driven Development (VDD)[/]\n"
                f"[bold cyan] Target File:[/] {target_file or '(auto-detect)'}\n"
                f"[bold cyan] Test Command:[/] {test_command or '(synthesize reproducer)'}",
                title="[bold green]Saleha VDD Autonomous Software Engineer[/]",
                border_style="magenta",
            ))

        def _on_vdd_event(ev: Dict[str, Any]) -> None:
            if not as_json:
                phase = ev.get("phase", "")
                msg = ev.get("message", "")
                console.print(f"[bold magenta][{phase}][/] {msg}")

        vdd_res = orchestrator.run(
            goal=goal_or_issue,
            target_file=target_file,
            test_command=test_argv,
            auto_commit=True,
            on_event=_on_vdd_event,
        )

        if as_json:
            payload = {
                "success": vdd_res.success,
                "phase_reached": vdd_res.phase_reached,
                "goal": vdd_res.goal,
                "target_file": vdd_res.target_file,
                "red_verified": vdd_res.red_verified,
                "red_exit_code": vdd_res.red_exit_code,
                "green_verified": vdd_res.green_verified,
                "green_exit_code": vdd_res.green_exit_code,
                "blast_radius_safe": vdd_res.blast_radius_safe,
                "importers_checked": vdd_res.importers_checked,
                "diff": {
                    "file_path": vdd_res.diff_result.file_path,
                    "change_summary": vdd_res.diff_result.change_summary,
                    "unified_diff": vdd_res.diff_result.unified_diff,
                } if vdd_res.diff_result else None,
                "audit_hash": vdd_res.audit_hash,
                "commit_hash": vdd_res.commit_hash,
                "summary": vdd_res.summary,
                "error": vdd_res.error,
            }
            click.echo(json.dumps(payload, ensure_ascii=True))
            if not vdd_res.success:
                raise click.exceptions.Exit(1)
            return

        colour = "green" if vdd_res.success else "red"
        console.print(Panel(
            f"[bold {colour}]{vdd_res.summary}[/]\n"
            f"  • Target File : [cyan]{vdd_res.target_file}[/]\n"
            f"  • Phase       : [yellow]{vdd_res.phase_reached}[/]\n"
            f"  • Red Phase   : [{'green' if vdd_res.red_verified else 'red'}]{'VERIFIED (failed before fix)' if vdd_res.red_verified else 'NOT VERIFIED'}[/]\n"
            f"  • Green Phase : [{'green' if vdd_res.green_verified else 'red'}]{'VERIFIED (passed post fix)' if vdd_res.green_verified else 'FAILED'}[/]\n"
            f"  • Blast Radius: [{'green' if vdd_res.blast_radius_safe else 'red'}]{'SAFE (0 broken dependants)' if vdd_res.blast_radius_safe else 'VIOLATION DETECTED'}[/]\n"
            f"  • Audit Hash  : [dim]{vdd_res.audit_hash}[/]"
            + (f"\n  • Commit Hash : [cyan]{vdd_res.commit_hash}[/]" if vdd_res.commit_hash else ""),
            title="[bold green][OK] VDD Resolution Verified[/]" if vdd_res.success else "[bold red][FAIL] VDD Verification Failed[/]",
            border_style=colour,
        ))

        if vdd_res.diff_result and vdd_res.diff_result.unified_diff:
            console.print("\n[bold cyan]Applied Unified Diff:[/]")
            console.print(Syntax(vdd_res.diff_result.unified_diff, "diff", theme="monokai"))

        if not vdd_res.success:
            raise click.exceptions.Exit(1)
        return

    from saleha.core.github.issue_resolver import IssueResolver

    test_argv = shlex.split(test_command) if test_command else None

    if not as_json:
        console.print(Panel.fit(
            f"[bold cyan] Task / Issue:[/] {goal_or_issue}\n"
            f"[bold cyan] Root:[/] {os.path.abspath(root_dir)}\n"
            f"[bold cyan] Model:[/] {model}\n"
            f"[bold cyan] Max Steps:[/] {max_steps}\n"
            f"[bold cyan] Test Command:[/] {test_command or '(none)'}",
            title="[bold green]Saleha Autonomous Software Engineer[/]",
            border_style="green",
        ))

    resolver = IssueResolver(cwd=root_dir)

    def _on_event(ev: Dict[str, Any]) -> None:
        if not as_json:
            step_num = ev.get("step", 0)
            action = ev.get("action", "")
            obs = _cmds._one_line(ev.get("observation", ""))
            console.print(f"[dim]step {step_num}[/] [cyan]{action}[/] -> {obs}")

    res = resolver.resolve_issue(
        issue_ref=goal_or_issue,
        branch_name=branch,
        auto_pr=auto_pr,
        test_command=test_argv,
        autonomous=True,
        model=model,
        max_steps=max_steps,
        on_event=_on_event,
    )

    if as_json:
        payload = {
            "success": res.success,
            "issue_number": res.issue.issue_number,
            "title": res.issue.title,
            "branch_name": res.branch_name,
            "diff": {
                "file_path": res.diff_result.file_path,
                "change_summary": res.diff_result.change_summary,
                "risk_score": res.diff_result.risk_score,
                "unified_diff": res.diff_result.unified_diff,
            } if res.diff_result else None,
            "tests_passed": res.tests_passed,
            "test_output": res.test_output,
            "summary": res.summary,
            "error": res.error,
            "pr_url": res.pr_result.pr_url if res.pr_result else "",
            "caveats": res.caveats,
        }
        click.echo(json.dumps(payload, ensure_ascii=True))
        if not res.success:
            raise click.exceptions.Exit(1)
        return

    console.print()
    colour = "green" if res.success else "red"
    console.print(Panel(
        f"[bold {colour}]{res.summary}[/]\n"
        f"  • Branch : [cyan]{res.branch_name}[/]\n"
        f"  • Tests  : [{'green' if res.tests_passed else ('red' if res.tests_passed is False else 'yellow')}]{'PASSED' if res.tests_passed else ('FAILED' if res.tests_passed is False else 'not run')}[/]"
        + (f"\n  • Changes: [yellow]{res.diff_result.change_summary}[/] (Risk: {res.diff_result.risk_score}/10)" if res.diff_result else "\n  • Changes: (none)"),
        title="[bold green][OK] Issue Resolution Result[/]" if res.success else "[bold red][FAIL] Resolution Incomplete[/]",
        border_style=colour,
    ))

    if res.diff_result and res.diff_result.unified_diff:
        console.print("\n[bold cyan] Applied Unified Diff:[/]")
        console.print(Syntax(res.diff_result.unified_diff, "diff", theme="monokai"))

    if res.pr_result and res.pr_result.pr_url:
        console.print(f"\n[bold blue] Pull Request Opened:[/] {res.pr_result.pr_url}")

    if res.caveats:
        console.print("\n[bold yellow]Not established by this run:[/]")
        for c in res.caveats:
            console.print(f"  - {c}")

    if not res.success:
        raise click.exceptions.Exit(1)


@cli.command(name="live")
@click.option(
    "--workspace",
    "-w",
    default=".",
    type=click.Path(exists=True, file_okay=False),
    help="Workspace directory to inspect and work inside.",
)
@click.option("--model", "-m", default="qwen2.5-coder:3b", help="Local Ollama model.")
@click.option("--once", default=None, help="Run one plain-language goal and exit.")
@click.option("--json", "as_json", is_flag=True, help="Print JSON output (with --once).")
def live_cmd(
    workspace: str,
    model: str,
    once: Optional[str],
    as_json: bool,
) -> None:
    """Launch unified interactive studio routing across all 194 Saleha engines."""
    from dataclasses import asdict

    from saleha.cli.unified_agent import SalehaUnifiedSession

    session = SalehaUnifiedSession(workspace_root=workspace, model=model, console=console)
    if once is not None:
        turn = session.route_and_execute(once)
        if as_json:
            click.echo(json.dumps(asdict(turn), indent=2, default=str))
        else:
            session._print_result(turn)
        if not turn.ok:
            raise click.exceptions.Exit(1)
        return
    session.run_repl()

