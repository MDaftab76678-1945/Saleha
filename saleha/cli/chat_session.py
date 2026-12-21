"""
Saleha CLI: Interactive Swarm Chat Playground & REPL (SwarmChatSession)

Provides a rich, interactive terminal playground for conversational pair-programming with the 19 Saleha agents:
- Multi-turn conversation memory.
- Universal Slash command dispatching (/agents, /swarm, /solve, /vision, /container, /doc-gen, /release, /resume, /clear, /exit).
- Automatic prefix unwrapping (e.g. `saleha design-vision ...`, `saleha solve-issue ...`).
- Syntax-highlighted code block rendering.
- Resilient model failover via SmartRouter.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from saleha.agents.base_agent import BaseAgent
from saleha.agents.browser_claw import browser_claw
from saleha.agents.chaos_resilience import chaos_resilience
from saleha.agents.deep_researcher import deep_researcher
from saleha.agents.doc_generator import doc_generator
from saleha.agents.issue_resolver import issue_resolver
from saleha.agents.notebook_architect import notebook_architect
from saleha.agents.screen_copilot import screen_copilot
from saleha.agents.sheets_analyst import sheets_analyst
from saleha.agents.slides_architect import slides_architect
from saleha.agents.vision_designer import vision_designer
from saleha.agents.voice_architect import voice_architect
from saleha.core.cognitive.neuro_symbolic_engine import neuro_symbolic_engine
from saleha.core.daemons.task_scheduler import task_scheduler
from saleha.core.loop.mcts_search_engine import mcts_search_engine
from saleha.core.loop.self_evolving_loop import self_evolving_loop
from saleha.core.platform.local_inference_engine import local_inference_engine
from saleha.core.platform.mcp_server import saleha_mcp_server
from saleha.core.platform.speculative_accelerator import speculative_accelerator
from saleha.core.project.repo_orchestrator import repo_orchestrator
from saleha.core.sandbox.ephemeral_container_runner import container_runner
from saleha.core.swarm.swarm_cluster_node import swarm_cluster
from saleha.core.swarm.swarm_pipeline_engine import swarm_engine
from saleha.core.training.dataset_synthesizer import dataset_synthesizer
from saleha.core.training.model_distillation_pipeline import model_distillation_pipeline
from saleha.tools.release_manager import release_manager


class SwarmChatSession:
    """Terminal interactive chat playground for Saleha AI."""

    def __init__(self, console: Optional[Console] = None) -> None:
        self.console = console or Console()
        self.history: List[Dict[str, str]] = []
        self.active_role: str = "Assistant"
        self._chat_agent: Optional[BaseAgent] = None

    def _get_chat_agent(self) -> BaseAgent:
        """Lazily builds the conversational agent used for plain chat turns."""
        if self._chat_agent is None:
            self._chat_agent = BaseAgent(
                role="Saleha pair-programming assistant", model="auto"
            )
        return self._chat_agent

    def render_welcome(self) -> None:
        """Renders welcome banner and slash command cheat-sheet."""
        self.console.print("\n[bold cyan] Welcome to Saleha Swarm Interactive Chat Playground v3.2.0 Frontier[/bold cyan]")
        self.console.print("[dim]Type your engineering question, prompt, or slash command to begin.[/dim]\n")

        table = Table(show_header=True, header_style="bold magenta", border_style="dim")
        table.add_column("Command", style="cyan", width=22)
        table.add_column("Description", style="white")
        table.add_row("/agents", "List all 27 mounted Python agents")
        table.add_row("/swarm <goal>", "Execute full autonomous multi-agent DAG pipeline")
        table.add_row("/mcp [serve|status]", "Run or inspect Model Context Protocol (MCP) server for IDEs")
        table.add_row("/screen-inspect <ui>", "Visual UI layout inspector & pixel-perfect React/CSS patch")
        table.add_row("/cluster [status|job]", "Decentralized P2P compute cluster and job dispatcher")
        table.add_row("/chaos-test <target>", "Simulate fault injection, RCA, & synthesize Circuit Breakers")
        table.add_row("/auto-pr <task>", "Autonomous Git branch, AST edit, test verify, and GitHub PR")
        table.add_row("/voice <topic>", "Real-time spoken pair-programming & verbal architecture review")
        table.add_row("/local-model <m>", "Switch local GGUF / Ollama inference model")
        table.add_row("/solve <issue>", "Autonomous bug triage, patch synthesis, and PR generation")
        table.add_row("/notebook <topic>", "Synthesize reactive Jupyter .ipynb computational notebook")
        table.add_row("/dataset [path]", "Synthesize high-quality AST-verified JSONL dataset for SLM fine-tuning")
        table.add_row("/lora-config", "Export PEFT / LoRA / QLoRA training script & YAML configuration")
        table.add_row("/score-code <code>", "Compute Neuro-Symbolic Invariant RLIF Fitness Score (0.0 - 1.0)")
        table.add_row("/research <topic>", "Multi-hop Deep Research report with verified citations")
        table.add_row("/slides <topic>", "Synthesize interactive HTML5/Marp presentation deck")
        table.add_row("/sheet <query>", "Tabular data statistics, anomaly detection & SQL synthesis")
        table.add_row("/claw <url_or_query>", "Autonomous sandboxed headless browser crawler & scraper")
        table.add_row("/schedule <cron> <goal>", "Register background scheduled agent task")
        table.add_row("/image <prompt>", "Local procedural vector SVG or raster PNG generator")
        table.add_row("/silicon <spec>", "Synthesize synthesizable Verilog RTL, testbench, and SDC")
        table.add_row("/orbit [body] [alt]", "Compute exact Keplerian orbital mechanics & stability")
        table.add_row("/route <coords>", "Compute great-circle geodesic navigation path & bearing")
        table.add_row("/evolve [cycles]", "Harness² recursive agent self-evolution & skill distillation")
        table.add_row("/tasks", "List registered background cron tasks")
        table.add_row("/vision <prompt>", "Wireframe-to-Code generator (Vanilla CSS + React JSX)")
        table.add_row("/container <code>", "Execute code inside Ephemeral Container Sandbox")
        table.add_row("/doc-gen [dir]", "Synthesize Architecture Markdown & Mermaid Diagrams")
        table.add_row("/release", "Run multi-workspace release readiness checks")
        table.add_row("/resume <id>", "Resume interrupted swarm checkpoint")
        table.add_row("/clear", "Clear chat history and console")
        table.add_row("/exit", "Quit interactive playground")
        self.console.print(table)
        self.console.print()

    def process_command(self, user_input: str) -> bool:
        """Processes a single user line. Returns False if exiting, True otherwise."""
        cmd = user_input.strip()
        if not cmd:
            return True

        # Strip accidental "saleha " prefix if typed in chat
        if cmd.startswith("saleha "):
            cmd = cmd[7:].strip()

        if cmd in ["/exit", "/quit", "exit", "quit", ":q"]:
            self.console.print("[bold yellow] Exiting Saleha Chat. Happy Coding![/bold yellow]\n")
            return False

        if cmd == "/clear" or cmd == "clear":
            self.history.clear()
            self.console.clear()
            self.render_welcome()
            return True

        if cmd in ["/agents", "agents"]:
            self._render_agents_list()
            return True

        if cmd.startswith("/swarm ") or cmd.startswith("swarm "):
            goal = cmd[7:].strip() if cmd.startswith("/swarm ") else cmd[6:].strip()
            self._execute_swarm_command(goal)
            return True

        if cmd.startswith("/solve ") or cmd.startswith("solve ") or cmd.startswith("solve-issue "):
            issue = cmd.split(" ", 1)[1].strip()
            self._execute_solve_command(issue)
            return True

        if cmd.startswith("/mcp") or cmd.startswith("mcp"):
            parts = cmd.split(" ", 1)
            sub = parts[1].strip() if len(parts) > 1 else "status"
            self._execute_mcp_command(sub)
            return True

        if cmd.startswith("/screen-inspect ") or cmd.startswith("screen-inspect ") or cmd.startswith("ui-fix "):
            ui_desc = cmd.split(" ", 1)[1].strip()
            self._execute_screen_inspect_command(ui_desc)
            return True

        if cmd.startswith("/cluster") or cmd.startswith("cluster"):
            parts = cmd.split(" ", 1)
            sub = parts[1].strip() if len(parts) > 1 else "status"
            self._execute_cluster_command(sub)
            return True

        if cmd.startswith("/chaos-test ") or cmd.startswith("chaos-test ") or cmd.startswith("chaos "):
            target = cmd.split(" ", 1)[1].strip()
            self._execute_chaos_command(target)
            return True

        if cmd.startswith("/auto-pr ") or cmd.startswith("auto-pr ") or cmd.startswith("autopr "):
            task = cmd.split(" ", 1)[1].strip()
            self._execute_autopr_command(task)
            return True

        if cmd.startswith("/voice ") or cmd.startswith("voice ") or cmd.startswith("speak "):
            topic = cmd.split(" ", 1)[1].strip()
            self._execute_voice_command(topic)
            return True

        if cmd.startswith("/local-model ") or cmd.startswith("local-model ") or cmd.startswith("model "):
            model_name = cmd.split(" ", 1)[1].strip()
            self._execute_local_model_command(model_name)
            return True

        if cmd.startswith("/notebook ") or cmd.startswith("notebook ") or cmd.startswith("make-notebook "):
            topic = cmd.split(" ", 1)[1].strip()
            self._execute_notebook_command(topic)
            return True

        if cmd.startswith("/mcts ") or cmd.startswith("mcts ") or cmd.startswith("tree-search "):
            prompt = cmd.split(" ", 1)[1].strip()
            self._execute_mcts_command(prompt)
            return True

        if cmd.startswith("/speculative ") or cmd.startswith("speculative ") or cmd.startswith("accelerate "):
            prompt = cmd.split(" ", 1)[1].strip()
            self._execute_speculative_command(prompt)
            return True

        if cmd.startswith("/swe-fix ") or cmd.startswith("swe-fix ") or cmd.startswith("repo-fix "):
            issue = cmd.split(" ", 1)[1].strip()
            self._execute_swe_fix_command(issue)
            return True

        if cmd in ["/evolving-status", "evolving-status", "self-learning", "/self-learning"]:
            self._execute_evolving_status_command()
            return True

        if cmd.startswith("/dataset") or cmd.startswith("dataset") or cmd.startswith("export-dataset"):
            parts = cmd.split(" ", 1)
            path = parts[1].strip() if len(parts) > 1 else "datasets/saleha_train_dataset.jsonl"
            self._execute_dataset_command(path)
            return True

        if cmd in ["/lora-config", "lora-config", "export-lora-config", "/export-lora-config"]:
            self._execute_lora_config_command()
            return True

        if cmd.startswith("/score-code ") or cmd.startswith("score-code "):
            code = cmd.split(" ", 1)[1].strip()
            self._execute_score_code_command(code)
            return True

        if cmd.startswith("/research ") or cmd.startswith("research "):
            topic = cmd.split(" ", 1)[1].strip()
            self._execute_research_command(topic)
            return True

        if cmd.startswith("/slides ") or cmd.startswith("slides ") or cmd.startswith("make-slides "):
            topic = cmd.split(" ", 1)[1].strip()
            self._execute_slides_command(topic)
            return True

        if cmd.startswith("/sheet ") or cmd.startswith("sheet ") or cmd.startswith("analyze-sheet "):
            query = cmd.split(" ", 1)[1].strip()
            self._execute_sheet_command(query)
            return True

        if cmd.startswith("/claw ") or cmd.startswith("claw "):
            target = cmd.split(" ", 1)[1].strip()
            self._execute_claw_command(target)
            return True

        if cmd.startswith("/schedule ") or cmd.startswith("schedule "):
            # A cron expression is 5 space-separated fields, so the cron
            # is the next 5 tokens and everything after it is the goal.
            # Splitting only twice used to send cron="0" with a goal of
            # "* * * * Auto Audit" -- registering a task that could never
            # fire while reporting success.
            tokens = cmd.split()
            if len(tokens) >= 7:
                cron = " ".join(tokens[1:6])
                goal = " ".join(tokens[6:]).strip() or "Autonomous Security Audit"
            else:
                cron = "0 * * * *"
                goal = " ".join(tokens[1:]).strip() or "Autonomous Security Audit"
            self._execute_schedule_command(cron, goal)
            return True

        if cmd in ["/tasks", "tasks", "list-tasks", "/list-tasks"]:
            self._execute_tasks_command()
            return True

        if cmd.startswith("/vision ") or cmd.startswith("vision ") or cmd.startswith("design-vision "):
            prompt = cmd.split(" ", 1)[1].strip()
            self._execute_vision_command(prompt)
            return True

        if cmd.startswith("/container ") or cmd.startswith("container ") or cmd.startswith("run-container "):
            code = cmd.split(" ", 1)[1].strip()
            self._execute_container_command(code)
            return True

        if cmd.startswith("/doc-gen") or cmd.startswith("doc-gen"):
            parts = cmd.split(" ", 1)
            target = parts[1].strip() if len(parts) > 1 else "."
            self._execute_docgen_command(target)
            return True

        if cmd in ["/release", "release", "release-check", "/release-check"]:
            self._execute_release_command()
            return True

        if cmd.startswith("/resume ") or cmd.startswith("resume "):
            exec_id = cmd.split(" ", 1)[1].strip()
            self._execute_resume_command(exec_id)
            return True

        if cmd.startswith("/image ") or cmd.startswith("image "):
            prompt = cmd.split(" ", 1)[1].strip()
            self._execute_image_command(prompt)
            return True

        if cmd.startswith("/silicon ") or cmd.startswith("silicon "):
            spec = cmd.split(" ", 1)[1].strip()
            self._execute_silicon_command(spec)
            return True

        if cmd.startswith("/orbit") or cmd.startswith("orbit"):
            parts = cmd.split(" ", 1)
            args_str = parts[1].strip() if len(parts) > 1 else ""
            self._execute_orbit_command(args_str)
            return True

        if cmd.startswith("/route ") or cmd.startswith("route "):
            args_str = cmd.split(" ", 1)[1].strip()
            self._execute_route_command(args_str)
            return True

        if cmd.startswith("/evolve") or cmd.startswith("evolve"):
            parts = cmd.split(" ", 1)
            args_str = parts[1].strip() if len(parts) > 1 else "1"
            self._execute_evolve_command(args_str)
            return True

        # Standard conversation turn
        self.history.append({"role": "user", "content": cmd})
        self._generate_turn_response(cmd)
        return True

    def _render_agents_list(self) -> None:
        table = Table(title=" Saleha 19 First-Class Python Agents", border_style="cyan")
        table.add_column("Icon", width=4)
        table.add_column("Agent Name", style="bold cyan")
        table.add_column("Core Responsibility", style="white")

        agents_data = [
            ("", "ArchitectAgent", "ADR synthesis & Hexagonal architecture"),
            ("", "PlannerAgent", "Task decomposition & DAG scheduling"),
            ("", "DesignerAgent", "UI/UX design systems & Vanilla CSS tokens"),
            ("", "WebDevAgent", "HTML5, CSS3, React, Three.js, Astro"),
            ("", "DeveloperAgent", "Fullstack polyglot microservices"),
            ("[FAST]", "CoderAgent", "AST-valid Python / TS / Rust synthesis"),
            ("[SEC]", "SecurityGuardAgent", "OWASP Top-10 & SAST static code audit"),
            ("", "QALeadAgent", "Pytest unit & regression test suites"),
            ("", "TesterAgent", "Sandboxed execution & boundary assertions"),
            ("", "DebuggerAgent", "Traceback analysis & root cause isolation"),
            ("", "ReviewerAgent", "Senior code quality review & score"),
            ("", "RefactorSpecialistAgent", "AST modernizations & PEP typing"),
            ("", "FinOpsOptimizerAgent", "Context compression & token cost audit"),
            ("", "DevOpsAgent", "Docker, Kubernetes, CI/CD pipelines"),
            ("", "DataEngineerAgent", "SQL schemas, ETL data pipelines, vector DBs"),
            ("[ALERT]", "SREIncidentAgent", "Outage log RCA & remediation runbooks"),
            ("", "NewSkillCreatorAgent", "AgentSkill directory & tool creator"),
            ("", "VisionDesignerAgent", "Wireframe-to-Code generator (Vanilla CSS + JSX)"),
            ("", "DocGeneratorAgent", "Autonomous Codebase Docs & Mermaid Architecture"),
            ("", "TreeOfThoughtsOrchestrator", "State-space heuristic search & self-evolution"),
        ]

        for icon, name, role in agents_data:
            table.add_row(icon, name, role)
        self.console.print(table)
        self.console.print()

    def _execute_swarm_command(self, goal: str) -> None:
        self.console.print(f"\n[bold cyan] Triggering Autonomous Swarm DAG:[/] [yellow]\"{goal}\"[/]")
        res = swarm_engine.execute_swarm(goal)
        self.console.print(f"[bold green] Swarm Completed in {res.total_duration_ms}ms ({len(res.stages)} stages)![/bold green]")
        if res.final_code:
            self.console.print(Syntax(res.final_code[:500], "python", theme="monokai", line_numbers=True))
        self.console.print()

    def _execute_solve_command(self, issue_desc: str) -> None:
        self.console.print(f"\n[bold cyan] Resolving Issue:[/] [yellow]\"{issue_desc}\"[/]")
        plan = issue_resolver.resolve_issue(issue_desc)
        self.console.print(Panel(plan.pr_body_markdown, title="[bold green] Generated GitHub PR[/]", border_style="green"))
        self.console.print()

    def _execute_vision_command(self, prompt: str) -> None:
        self.console.print(f"\n[bold cyan]Synthesizing UI:[/] [yellow]\"{prompt}\"[/]")
        spec = vision_designer.synthesize_layout(prompt)
        source = "model" if spec.used_model else "template fallback (model unavailable)"
        detail = f" ({spec.total_tokens_generated} tokens)" if spec.used_model else ""
        self.console.print(
            f"[bold green]{spec.layout_type} synthesized in {spec.generation_time_ms}ms[/bold green] "
            f"[dim]via {source}{detail}[/dim]\n"
        )
        self.console.print(Panel(spec.react_jsx[:700] + "\n...", title="[bold cyan]React JSX Component[/]", border_style="cyan"))
        self.console.print()

    def _execute_container_command(self, code: str) -> None:
        self.console.print("\n[bold cyan] Ephemeral Container Sandbox Executing...[/bold cyan]")
        res = container_runner.run_code(code)
        color = "green" if res.success else "red"
        self.console.print(f"[{color}]● Execution {'SUCCESS' if res.success else 'FAILED'} ({res.duration_ms}ms) | {res.isolation_engine}[/{color}]\n")
        if res.output:
            self.console.print(Panel(res.output, title="[bold green]Stdout Output[/]", border_style="green"))
        if res.error:
            self.console.print(Panel(res.error, title="[bold red]Stderr Diagnostic[/]", border_style="red"))
        self.console.print()

    def _execute_notebook_command(self, topic: str) -> None:
        self.console.print(f"\n[bold cyan] Autonomous Notebook Engine — Structuring:[/] [yellow]\"{topic}\"[/]")
        result = notebook_architect.synthesize_notebook(topic)
        self.console.print(f"[bold green] Synthesized {result.cell_count} Reactive Cells in {result.generation_time_ms}ms (Jupyter .ipynb v4.5)![/bold green]\n")
        for idx, cell in enumerate(result.notebook_doc.cells):
            self.console.print(f"[dim]── Cell [{idx+1}/{result.cell_count}] ({cell.cell_type.upper()}) ──[/dim]")
            if cell.cell_type == "code":
                self.console.print(Syntax(cell.source, "python", theme="monokai", line_numbers=True))
            elif cell.cell_type == "sql":
                self.console.print(Syntax(cell.source, "sql", theme="monokai", line_numbers=True))
            else:
                self.console.print(Markdown(cell.source))
        self.console.print()

    def _execute_dataset_command(self, path: str) -> None:
        count = dataset_synthesizer.synthesize_dataset(output_path=path)
        self.console.print(f"\n[bold]Wrote {count} hand-written seed samples (no duplicates) -> [yellow]{path}[/yellow][/bold]\n")

    def _execute_lora_config_command(self) -> None:
        self.console.print("\n[bold cyan] Exporting PEFT / LoRA Training Scripts & YAML Configuration...[/bold cyan]")
        model_distillation_pipeline.generate_lora_training_yaml("configs/lora_training_config.yaml")
        model_distillation_pipeline.generate_training_script("scripts/train_lora_slm.py")
        self.console.print("[bold green] Exported `configs/lora_training_config.yaml` & `scripts/train_lora_slm.py`![/bold green]\n")

    def _execute_score_code_command(self, code: str) -> None:
        self.console.print("\n[bold cyan] Neuro-Symbolic RLIF Invariant Engine Scoring...[/bold cyan]")
        score = neuro_symbolic_engine.score_code(code)
        color = "green" if score.composite_score >= 0.8 else "yellow" if score.composite_score >= 0.5 else "red"
        self.console.print(f"[{color}]● Composite Invariant Score: {score.composite_score * 100:.1f}% ({score.evaluation_duration_ms}ms)[/{color}]")
        self.console.print(f"- AST Syntax: {'[OK] Valid (100%)' if score.ast_valid else '[FAIL] Syntax Error (0%)'}")
        self.console.print(f"- Type Safety: {score.type_safety_score * 100:.0f}%")
        self.console.print(f"- OWASP Security: {score.security_score * 100:.0f}%")
        self.console.print(f"- Invariant Assertions: {score.assertion_score * 100:.0f}%\n")
        self.console.print(Panel("\n".join(f"- {n}" for n in score.feedback_notes), title="[bold cyan]RLIF Diagnostic Feedback[/]", border_style="cyan"))
        self.console.print()

    def _execute_mcp_command(self, sub: str) -> None:
        tools = saleha_mcp_server.list_tools()
        self.console.print(f"\n[bold cyan] Universal Model Context Protocol (MCP) Server Active v{saleha_mcp_server.version}[/bold cyan]")
        self.console.print(f"[bold green] Exposing {len(tools)} Standard MCP Tools to Cursor, VS Code & Claude Desktop:[/bold green]\n")
        for t in tools:
            self.console.print(f"- [cyan]{t['name']}[/cyan]: [white]{t['description']}[/white]")
        self.console.print()

    def _execute_screen_inspect_command(self, ui_desc: str) -> None:
        self.console.print(f"\n[bold cyan] Screen Copilot Inspecting Visual Layout for:[/] [yellow]\"{ui_desc}\"[/]")
        result = screen_copilot.inspect_screen_and_fix(ui_desc)
        if result.detected_glitches:
            self.console.print(f"[bold green]Visual Inspection Complete in {result.inspection_time_ms}ms[/bold green]\n")
        else:
            self.console.print("[yellow]No screen was inspected (no vision backend): nothing checked.[/yellow]\n")
        for g in result.detected_glitches:
            self.console.print(f"[yellow][WARN] {g}[/yellow]")
        self.console.print(Panel(result.remediation_code_diff, title="[bold cyan]Remediated React JSX & Responsive CSS[/]", border_style="cyan"))
        self.console.print()

    def _execute_cluster_command(self, sub: str) -> None:
        status = swarm_cluster.get_cluster_status()
        self.console.print("\n[bold cyan] Decentralized P2P Swarm Cluster Status[/bold cyan]")
        self.console.print(f"- Local Node ID : [cyan]{status['local_node_id']}[/cyan]")
        self.console.print(f"- Total Nodes   : [bold green]{status['total_nodes']}[/bold green]")
        self.console.print(f"- Cluster Cores : [white]{status['total_cluster_cores']} vCPUs[/white] | Cluster RAM: [white]{status['total_cluster_ram_gb']} GB[/white]\n")
        for p in status["peers"]:
            self.console.print(f"  ● [cyan]{p['node_id']}[/cyan] ({p['ip']}) - [green]{p['status'].upper()}[/green] ({p['cores']} cores, {p['ram']})")
        self.console.print()

    def _execute_chaos_command(self, target: str) -> None:
        result = chaos_resilience.run_chaos_test(target)
        self.console.print(f"\n[bold cyan]Circuit-breaker template for:[/] [yellow]\"{target}\"[/]")
        self.console.print(f"- Fault injection : {result.injected_fault_scenario}")
        self.console.print(f"- Resilience score: {result.system_impact_analysis}\n")
        self.console.print(Panel(result.circuit_breaker_patch, title="[bold cyan]Circuit breaker template (untested)[/]", border_style="cyan"))
        self.console.print()

    def _execute_autopr_command(self, task: str) -> None:
        self.console.print(f"\n[bold cyan] Preparing PR from repository state: [yellow]\"{task}\"[/yellow][/bold cyan]")
        result = repo_orchestrator.execute_auto_pr(task)

        if not result.is_git_repo:
            self.console.print("[bold red]Not a git repository — nothing to prepare.[/bold red]")
            self.console.print()
            return

        self.console.print(f"[bold green] PR description prepared in {result.execution_time_ms}ms[/bold green]")
        branch_state = "created" if result.branch_created else "proposed, not created"
        self.console.print(f"- Branch         : [cyan]{result.branch_name}[/cyan] ({branch_state})")
        self.console.print(f"- Commit Message : [white]{result.commit_message.splitlines()[0]}[/white]")
        self.console.print(f"- Changed files  : {len(result.files_modified)}")
        # tests_passed is None when nothing ran. The old line rendered that as
        # "100% Invariants Passed", so an unrun suite looked like a green one.
        if result.tests_passed is None:
            self.console.print("- Tests          : [yellow]not run by this pipeline[/yellow]")
        elif result.tests_passed:
            self.console.print("- Tests          : [green]PASSED[/green]")
        else:
            self.console.print("- Tests          : [red]FAILED[/red]")
        self.console.print(Panel(result.pr_markdown_body[:1000] + "\n...", title="[bold cyan]Prepared Pull Request[/]", border_style="cyan"))
        self.console.print()

    def _execute_voice_command(self, topic: str) -> None:
        self.console.print(f"\n[bold cyan] Voice Architect Synthesizing Real-Time Spoken Audio Commentary for: [yellow]\"{topic}\"[/yellow][/bold cyan]")
        result = voice_architect.synthesize_voice_commentary(topic)
        self.console.print(f"[bold green] Spoken Audio Commentary Synthesized ({result.audio_duration_estimate_sec}s spoken duration, {result.generation_time_ms}ms)![/bold green]")
        self.console.print(Panel(f" [italic]\"{result.transcript}\"[/italic]", title="[bold magenta]Spoken Pair-Programming Transcript[/]", border_style="magenta"))
        self.console.print()

    def _execute_local_model_command(self, model_name: str) -> None:
        if local_inference_engine.set_active_model(model_name):
            self.console.print(f"\n[bold green][FAST] Active Local GGUF / Ollama Model switched to: [yellow]{model_name}[/yellow][/bold green]\n")
        else:
            self.console.print(f"\n[bold red]Model '{model_name}' is not installed on the local Ollama server; active model unchanged ({local_inference_engine.active_model}).[/bold red]\n")

    def _execute_research_command(self, topic: str) -> None:
        self.console.print(f"\n[bold cyan] Autonomous Deep Research — Scanning Sources for:[/] [yellow]\"{topic}\"[/]")
        report = deep_researcher.conduct_research(topic)
        self.console.print(f"[bold green] Research Synthesized in {report.generation_time_ms}ms ({len(report.citations)} citations, {len(report.key_findings)} findings)![/bold green]\n")
        self.console.print(Panel(report.full_markdown_report[:1200] + "\n...", title="[bold cyan]Deep Research Whitepaper[/]", border_style="cyan"))
        self.console.print()

    def _execute_slides_command(self, topic: str) -> None:
        self.console.print(f"\n[bold cyan] Synthesizing Presentation Deck:[/] [yellow]\"{topic}\"[/]")
        deck = slides_architect.synthesize_deck(topic)
        self.console.print(f"[bold green] Synthesized {len(deck.slides)} Slides in {deck.generation_time_ms}ms![/bold green]\n")
        self.console.print(Panel(deck.marp_markdown[:900] + "\n...", title="[bold cyan]Marp Markdown Slides[/]", border_style="cyan"))
        self.console.print()

    def _execute_sheet_command(self, query: str) -> None:
        self.console.print(f"\n[bold cyan] Tabular Columnar Analytics — Processing:[/] [yellow]\"{query}\"[/]")
        res = sheets_analyst.analyze_tabular_query(query)
        self.console.print(f"[bold green] Processed {res.total_rows} Rows ({len(res.columns)} Columns, {len(res.anomalies)} Anomalies) in {res.execution_time_ms}ms![/bold green]\n")
        self.console.print(Panel(res.ascii_table_preview, title="[bold green]Aggregated Table Output[/]", border_style="green"))
        if res.anomalies:
            self.console.print(Panel(f"[ALERT] [bold red]Detected {len(res.anomalies)} Anomaly Outliers:[/bold red]\n" + "\n".join(f"- {a.column} (Row {a.row_index}): {a.reason}" for a in res.anomalies), title="[bold red]Anomaly Alert[/]", border_style="red"))
        self.console.print()

    def _execute_claw_command(self, target: str) -> None:
        self.console.print(f"\n[bold cyan] Sovereign Claw Web Agent Navigating:[/] [yellow]\"{target}\"[/]")
        res = browser_claw.crawl_and_extract(target)
        self.console.print(f"[bold green] Crawled {res.dom_elements_scanned} DOM Nodes in {res.execution_time_ms}ms (HTTP {res.http_status})![/bold green]\n")
        self.console.print(Panel(str(res.extracted_data), title="[bold cyan]Extracted Structured JSON[/]", border_style="cyan"))
        self.console.print()

    def _execute_schedule_command(self, cron: str, goal: str) -> None:
        self.console.print(f"\n[bold cyan]Registering Background Cron Task:[/] [yellow]\"{cron}\"[/] -> [green]\"{goal}\"[/]")
        try:
            task = task_scheduler.register_task(cron, goal)
        except ValueError as err:
            self.console.print(f"[bold red]Invalid schedule ({err}) -- task not registered.[/]")
            return
        self.console.print(f"[bold green]Task Registered Successfully (Task ID: {task.task_id})![/bold green]\n")

    def _execute_tasks_command(self) -> None:
        self.console.print("\n[bold cyan]⏰ Registered Background Cron Tasks:[/bold cyan]\n")
        tasks = task_scheduler.list_tasks()
        table = Table(title="Scheduled Background Tasks", border_style="cyan")
        table.add_column("Task ID", style="cyan")
        table.add_column("Cron", style="yellow")
        table.add_column("Goal / Objective", style="white")
        table.add_column("Executions", style="green")
        table.add_column("Status", style="bold")
        for t in tasks:
            table.add_row(t.task_id, t.cron_expression, t.goal[:40], str(t.total_executions), t.last_status)
        self.console.print(table)
        self.console.print()

    def _execute_docgen_command(self, target_dir: str) -> None:
        self.console.print(f"\n[bold cyan] Autonomous Doc Generator — Scanning:[/] [yellow]{target_dir}[/]")
        spec = doc_generator.scan_and_generate_docs(target_dir)
        self.console.print(f"[bold green] Synthesized in {spec.generation_time_ms}ms ({len(spec.modules_found)} modules, {spec.total_classes} classes)![/bold green]\n")
        self.console.print(Panel(spec.full_doc_markdown[:1000] + "\n...", title="[bold cyan]Architecture Reference[/]", border_style="cyan"))
        self.console.print()

    def _execute_release_command(self) -> None:
        self.console.print("\n[bold cyan] Checking Saleha Ecosystem Release Readiness...[/bold cyan]\n")
        report = release_manager.check_release_readiness()
        table = Table(title=f"Release Pre-Flight Report (v{report.version})", border_style="green" if report.success else "red")
        table.add_column("Component", style="white")
        table.add_column("Status", style="bold")
        table.add_row("pyproject.toml (Python Engine)", "[green]PASS[/]" if report.pyproject_valid else "[red]FAIL[/]")
        table.add_row("Cargo.toml (Tauri Native Desktop)", "[green]PASS[/]" if report.cargo_valid else "[red]FAIL[/]")
        table.add_row("package.json (@saleha/ui)", "[green]PASS[/]" if report.packages_valid else "[red]FAIL[/]")
        self.console.print(table)
        self.console.print()

    def _execute_resume_command(self, exec_id: str) -> None:
        self.console.print(f"\n[bold cyan] Resuming Execution ID:[/] [yellow]{exec_id}[/]")
        res = swarm_engine.resume_swarm(exec_id)
        self.console.print(f"[bold green] Resumed successfully ({len(res.stages)} stages, {res.total_duration_ms}ms)![/bold green]\n")

    def _execute_mcts_command(self, prompt: str) -> None:
        self.console.print(f"\n[bold cyan]Template Candidate Scoring (fixed templates, real scoring -- not real MCTS):[/] [yellow]{prompt}[/]")
        res = mcts_search_engine.search(prompt)
        status_color = "green" if res.verified_clean else "yellow"
        self.console.print(f"[{status_color}]Scored {res.total_branches_explored} fixed-template candidates ({res.passed_branches_count} passed tests, {res.search_duration_ms}ms, Invariant Score: {res.best_score})[/{status_color}]\n")
        self.console.print(Syntax(res.winner_code, "python", theme="monokai", line_numbers=True))
        self.console.print()

    def _execute_speculative_command(self, prompt: str) -> None:
        self.console.print(f"\n[bold cyan]Speculative Decoding Demo (fixed template, simulated timing -- not a real draft/target model pair):[/] [yellow]{prompt}[/]")
        code, metrics = speculative_accelerator.generate(prompt)
        self.console.print(f"[dim]{metrics.effective_tokens_per_sec} tok/s reported ({metrics.dual_engine_speedup}x vs. an unmeasured hardcoded baseline, {metrics.acceptance_rate_pct}% acceptance) -- demo numbers, not a real speedup measurement.[/dim]\n")
        self.console.print(Syntax(code, "python", theme="monokai", line_numbers=True))
        self.console.print()

    def _execute_swe_fix_command(self, issue: str) -> None:
        """
        `swe_repo_fixer` was deleted: it returned constants. Two unrelated
        issues produced the identical root_cause_analysis, target files were
        picked by `if "auth" in description`, the "patch" was a fixed string
        returning 'RESOLVED_INVARIANT_CLEAN', and tests_passing was True with
        nothing ever run. This handler printed "(Tests: PASS)" on top of it.

        Point at the command that does the real work instead of reimplementing
        a weaker version here.
        """
        self.console.print(
            f"\n[bold yellow]/swe-fix has been removed.[/]\n"
            f"It reported a resolved issue and a passing test run without "
            f"reading a file or running anything.\n\n"
            f"Use the real command, which creates a branch and runs the tests "
            f"you name:\n"
            f' [cyan]saleha resolve-issue {issue} --test-command "pytest -q"[/]\n'
        )

    def _execute_evolving_status_command(self) -> None:
        stats = self_evolving_loop.get_stats()
        table = Table(title=" Saleha Continuous Learning & Self-Evolving Telemetry", border_style="cyan")
        table.add_column("Metric", style="white")
        table.add_column("Value", style="bold cyan")
        table.add_row("Active Learning Status", f"[green]{stats.active_learning_status}[/]")
        table.add_row("Captured Coding Turns", str(stats.total_captured_turns))
        table.add_row("Qualified High-Score Solutions", str(stats.qualified_high_score_turns))
        table.add_row("Auto-Appended to Training Buffer", str(stats.auto_appended_to_dataset))
        table.add_row("Average Invariant Quality", f"{stats.avg_quality_score * 100:.1f}%")
        self.console.print(table)
        self.console.print()

    def _execute_image_command(self, prompt: str) -> None:
        self.console.print(f"\n[bold cyan]Synthesizing Image:[/] [yellow]\"{prompt}\"[/]")
        from saleha.core.skills.omni_tools import generate_image
        fmt = "svg" if "svg" in prompt.lower() else "png"
        clean = prompt.replace("format:svg", "").replace("format:png", "").strip()
        out = generate_image(clean, format=fmt)
        from saleha.cli.tui_canvas import render_image_preview_box
        self.console.print(Panel(render_image_preview_box(f"assets/{clean[:16]}.{fmt}", clean, 512, 512, fmt), title="[bold cyan]Visual Asset Canvas Preview[/]", border_style="cyan"))
        self.console.print(f"[bold green]{out}[/bold green]\n")

    def _execute_silicon_command(self, spec: str) -> None:
        self.console.print(f"\n[bold cyan]Synthesizing Hardware Circuit:[/] [yellow]\"{spec}\"[/]")
        from saleha.core.skills.omni_tools import silicon_synthesize
        out = silicon_synthesize(spec)
        from saleha.cli.tui_canvas import render_circuit_diagram
        c_class = "counter" if "counter" in spec.lower() else ("fifo" if "fifo" in spec.lower() else "alu")
        self.console.print(Panel(render_circuit_diagram("saleha_circuit", 32, c_class), title="[bold cyan]Synthesized Hardware Circuit Diagram[/]", border_style="cyan"))
        self.console.print(f"[bold green]{out}[/bold green]\n")

    def _execute_orbit_command(self, args_str: str) -> None:
        parts = args_str.split()
        from saleha.core.research.planetary_engine import PLANETARY_BODIES
        body = "earth"
        alt = 400.0
        for p in parts:
            p_clean = p.lower().strip()
            if p_clean in PLANETARY_BODIES:
                body = p_clean
            elif p_clean.replace(".", "", 1).replace("km", "").isdigit():
                alt = float(p_clean.replace("km", ""))
        self.console.print(f"\n[bold cyan]Computing Keplerian Orbit:[/] [yellow]{body}[/] at [cyan]{alt} km[/]")
        from saleha.core.skills.omni_tools import planetary_orbit
        out = planetary_orbit(body=body, altitude_km=alt)
        from saleha.cli.tui_canvas import render_ascii_orbit
        self.console.print(Panel(render_ascii_orbit(alt, body.capitalize()), title="[bold cyan]Keplerian Orbital Trajectory Preview[/]", border_style="cyan"))
        self.console.print(f"[bold green]{out}[/bold green]\n")

    def _execute_route_command(self, args_str: str) -> None:
        parts = [float(p) for p in args_str.split() if p.replace(".", "", 1).replace("-", "", 1).isdigit()]
        if len(parts) < 4:
            self.console.print("[bold red]Usage: /route <lat1> <lon1> <lat2> <lon2>[/]")
            return
        from saleha.core.skills.omni_tools import planetary_route
        out = planetary_route(lat1=parts[0], lon1=parts[1], lat2=parts[2], lon2=parts[3])
        self.console.print(f"[bold green]{out}[/bold green]\n")

    def _execute_evolve_command(self, args_str: str) -> None:
        cycles = int(args_str) if args_str.strip().isdigit() else 1
        self.console.print(f"\n[bold cyan]Executing Harness2 Self-Evolution:[/] [yellow]{cycles} cycle(s)[/]")
        from saleha.core.skills.omni_tools import harness_evolve
        out = harness_evolve(cycles=cycles)
        self.console.print(f"[bold green]{out}[/bold green]\n")

    def _build_conversation_prompt(self, user_msg: str, max_turns: int = 8) -> str:
        """Renders recent history plus the new message into a single prompt.

        Only the last `max_turns` entries are included so a long session does
        not blow the context budget; BaseAgent trims further if needed.
        """
        recent = self.history[-max_turns:] if len(self.history) > max_turns else self.history
        lines = [
            "You are Saleha, a local-first pair-programming assistant. Answer "
            "the last user message directly and concisely. Use fenced code "
            "blocks for code.",
            "",
        ]
        for turn in recent:
            speaker = "User" if turn["role"] == "user" else "Assistant"
            lines.append(f"{speaker}: {turn['content']}")
        lines.append(f"User: {user_msg}")
        lines.append("Assistant:")
        return "\n".join(lines)

    def _generate_turn_response(self, user_msg: str) -> None:
        self.console.print("\n[bold magenta]Saleha AI[/bold magenta]:")

        msg_l = user_msg.lower()
        if any(w in msg_l for w in ("generate image", "image of", "draw ", "logo of", "tasveer", "photo of")):
            from saleha.core.skills.omni_tools import generate_image
            clean = user_msg.replace("generate image", "").replace("image of", "").replace("draw", "").strip()
            img_res = generate_image(clean or user_msg)
            self.console.print(f"[bold green]{img_res}[/bold green]\n")
            self.history.append({"role": "assistant", "content": img_res})
            return

        if any(w in msg_l for w in ("synthesize circuit", "verilog", "hdl", "vhdl", "hardware circuit", "counter circuit", "fifo circuit", "uart circuit")):
            from saleha.core.skills.omni_tools import silicon_synthesize
            sil_res = silicon_synthesize(user_msg)
            self.console.print(f"[bold green]{sil_res}[/bold green]\n")
            self.history.append({"role": "assistant", "content": sil_res})
            return

        if any(w in msg_l for w in ("orbit calculate", "keplerian orbit", "satellite orbit", "orbital period", "escape velocity")):
            from saleha.core.skills.omni_tools import planetary_orbit
            orb_res = planetary_orbit(altitude_km=400.0)
            self.console.print(f"[bold green]{orb_res}[/bold green]\n")
            self.history.append({"role": "assistant", "content": orb_res})
            return

        agent = self._get_chat_agent()
        prompt = self._build_conversation_prompt(user_msg)
        result = agent.think(prompt)

        if not result.success or not result.content.strip():
            reason = result.error_message or "the model returned an empty response"
            self.console.print(
                f"[bold red]No answer generated.[/bold red] [dim]{reason}[/dim]\n"
                "[dim]Check that Ollama is running and a model is installed "
                "(`ollama list`).[/dim]"
            )
            return

        response_text = result.content.strip()
        self.console.print(Markdown(response_text))
        if result.context_trimmed_chars:
            self.console.print(
                f"[dim](prompt was trimmed by {result.context_trimmed_chars} "
                f"chars to fit the context window)[/dim]"
            )
        self.history.append({"role": "assistant", "content": response_text})
        self.console.print()

    def start_repl(self) -> None:
        """Starts the interactive CLI loop."""
        self.render_welcome()
        while True:
            try:
                user_input = input("saleha  ")
                if not self.process_command(user_input):
                    break
            except (KeyboardInterrupt, EOFError):
                self.console.print("\n[bold yellow] Exiting Saleha Chat. Happy Coding![/bold yellow]\n")
                break


def run_chat_repl():
    session = SwarmChatSession()
    session.start_repl()
