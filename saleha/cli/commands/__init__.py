"""
Saleha CLI - Advanced Command Line Interface.

Provides a unified terminal interface for interacting with Saleha's autonomous
multi-agent subsystems, diagnostics, benchmarks, history, and Octopus coordination.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import click
from rich.console import Console

from saleha import __version__
from saleha.cli.ui_theme import SalehaRichGroup, commands_cmd

if sys.platform == "win32":
    try:
        reconfig_out = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfig_out):
            reconfig_out(encoding="utf-8", errors="replace")
        reconfig_err = getattr(sys.stderr, "reconfigure", None)
        if callable(reconfig_err):
            reconfig_err(encoding="utf-8", errors="replace")
    except Exception:
        pass

console = Console(safe_box=True)

from saleha.cli.dashboard import render_dashboard  # noqa: E402, F401

if TYPE_CHECKING:
    from saleha.agents.base_agent import BaseAgent as BaseAgent
    from saleha.agents.coder import CoderAgent as CoderAgent
    from saleha.agents.debugger import DebuggerAgent as DebuggerAgent
    from saleha.agents.planner import PlannerAgent as PlannerAgent
    from saleha.agents.tester import TesterAgent as TesterAgent
    from saleha.ci.bot import PRReviewBot as PRReviewBot
    from saleha.cli.dashboard import run_live_dashboard as run_live_dashboard
    from saleha.cli.repl import start_repl as start_repl
    from saleha.cli.tui_canvas import start_tui_canvas as start_tui_canvas
    from saleha.core.db.db_optimizer import db_optimizer as db_optimizer
    from saleha.core.devops.cloud_deployer import cloud_deployer as cloud_deployer
    from saleha.core.github.pr_generator import PRGenerator as PRGenerator
    from saleha.core.graph.codebase_indexer import CodebaseIndexer, SmartPatcher  # noqa: F401
    from saleha.core.harness.sandbox_runner import SandboxRunner as SandboxRunner
    from saleha.core.harness.swe_bench_harness import sandbox_self_check as sandbox_self_check
    from saleha.core.loop.agentic_loop import AgentLoop as AgentLoop
    from saleha.core.loop.deliberation_engine import DeliberationEngine as DeliberationEngine
    from saleha.core.memory.memory_store import memory_store as memory_store
    from saleha.core.platform.agent_profile_loader import profile_registry as profile_registry
    from saleha.core.platform.hybrid_gateway import gateway as hybrid_gateway  # noqa: F401
    from saleha.core.platform.lsp_engine import lsp_engine as lsp_engine
    from saleha.core.platform.mcp_engine import MCPServer as MCPServer
    from saleha.core.platform.smart_router import SmartRouter as SmartRouter
    from saleha.core.polyglot.polyglot_indexer import PolyglotIndexer as PolyglotIndexer
    from saleha.core.project.project_builder import ProjectBuilder as ProjectBuilder
    from saleha.core.sandbox.docker_sandbox import DockerSandboxRunner as DockerSandboxRunner
    from saleha.core.skills.skill_registry import load_builtin_skills as load_builtin_skills
    from saleha.core.skills.skill_registry import registry as skill_registry  # noqa: F401
    from saleha.core.skills.tool_calling import global_tool_registry as global_tool_registry
    from saleha.core.swarm.team_orchestrator import TeamOrchestrator as TeamOrchestrator
    from saleha.core.ui.repo_watcher import repo_watcher as repo_watcher
    from saleha.core.verification.security_scanner import ASTSecurityScanner as ASTSecurityScanner
    from saleha.core.workflow.dag_engine import TaskDAG, TaskNode  # noqa: F401
    from saleha.orchestrator import SalehaOrchestrator as SalehaOrchestrator
    from saleha.server.web_server import run_web_studio as run_web_studio

# ==============================================================================
# LAZY IMPORTS (PEP 562)
# Previously this file imported the entire codebase at the top level -- CLI startup
# was taking ~460ms. Heavy modules are now loaded only when a command
# actually uses them. Function bodies resolve these names through globals
# (call-time lookup), so `mock.patch("saleha.cli.commands.X")` continues
# to work as expected by overriding __getattr__.
# ==============================================================================

_LAZY_IMPORT_MAP = {
    # name -> (module, attribute)
    "SmartRouter": ("saleha.core.platform.smart_router", "SmartRouter"),
    "BaseAgent": ("saleha.agents.base_agent", "BaseAgent"),
    "PlannerAgent": ("saleha.agents.planner", "PlannerAgent"),
    "CoderAgent": ("saleha.agents.coder", "CoderAgent"),
    "TesterAgent": ("saleha.agents.tester", "TesterAgent"),
    "DebuggerAgent": ("saleha.agents.debugger", "DebuggerAgent"),
    "SalehaOrchestrator": ("saleha.orchestrator", "SalehaOrchestrator"),
    "ProjectBuilder": ("saleha.core.project.project_builder", "ProjectBuilder"),
    "TeamOrchestrator": ("saleha.core.swarm.team_orchestrator", "TeamOrchestrator"),
    "skill_registry": ("saleha.core.skills.skill_registry", "registry"),
    "load_builtin_skills": ("saleha.core.skills.skill_registry", "load_builtin_skills"),
    "profile_registry": ("saleha.core.platform.agent_profile_loader", "profile_registry"),
    "memory_store": ("saleha.core.memory.memory_store", "memory_store"),
    "CodebaseIndexer": ("saleha.core.graph.codebase_indexer", "CodebaseIndexer"),
    "SmartPatcher": ("saleha.core.graph.codebase_indexer", "SmartPatcher"),
    "DeliberationEngine": ("saleha.core.loop.deliberation_engine", "DeliberationEngine"),
    "global_tool_registry": ("saleha.core.skills.tool_calling", "global_tool_registry"),
    "SandboxRunner": ("saleha.core.harness.sandbox_runner", "SandboxRunner"),
    "DockerSandboxRunner": ("saleha.core.sandbox.docker_sandbox", "DockerSandboxRunner"),
    "PolyglotIndexer": ("saleha.core.polyglot.polyglot_indexer", "PolyglotIndexer"),
    "PRGenerator": ("saleha.core.github.pr_generator", "PRGenerator"),
    "ASTSecurityScanner": ("saleha.core.verification.security_scanner", "ASTSecurityScanner"),
    "TaskDAG": ("saleha.core.workflow.dag_engine", "TaskDAG"),
    "TaskNode": ("saleha.core.workflow.dag_engine", "TaskNode"),
    "MCPServer": ("saleha.core.platform.mcp_engine", "MCPServer"),
    "PRReviewBot": ("saleha.ci.bot", "PRReviewBot"),
    "hybrid_gateway": ("saleha.core.platform.hybrid_gateway", "gateway"),
    "run_web_studio": ("saleha.server.web_server", "run_web_studio"),
    "start_repl": ("saleha.cli.repl", "start_repl"),
    "start_tui_canvas": ("saleha.cli.tui_canvas", "start_tui_canvas"),
    "render_dashboard": ("saleha.cli.dashboard", "render_dashboard"),
    "run_live_dashboard": ("saleha.cli.dashboard", "run_live_dashboard"),
    "AgentLoop": ("saleha.core.loop.agentic_loop", "AgentLoop"),
    "repo_watcher": ("saleha.core.ui.repo_watcher", "repo_watcher"),
    "sandbox_self_check": ("saleha.core.harness.swe_bench_harness", "sandbox_self_check"),
    "lsp_engine": ("saleha.core.platform.lsp_engine", "lsp_engine"),
    "cloud_deployer": ("saleha.core.devops.cloud_deployer", "cloud_deployer"),
    "db_optimizer": ("saleha.core.db.db_optimizer", "db_optimizer"),
}


class _LazySymbol:
    """Module-global proxy that loads the real object on first use and then
    swaps itself into globals.

    Why it is needed: PEP 562 module __getattr__ only handles EXTERNAL attribute
    access. A global name lookup inside a function body does not go through it
    (which is why the first attempt raised NameError). With this proxy, command
    bodies run unchanged, and mock.patch("saleha.cli.commands.X") keeps working
    too, because patch's setattr simply overrides the proxy.
    """
    __slots__ = ("_module_name", "_attr_name", "_resolved")

    def __init__(self, module_name: str, attr_name: str):
        object.__setattr__(self, "_module_name", module_name)
        object.__setattr__(self, "_attr_name", attr_name)
        object.__setattr__(self, "_resolved", None)

    def _resolve(self):
        obj = object.__getattribute__(self, "_resolved")
        if obj is None:
            import importlib
            obj = getattr(
                importlib.import_module(object.__getattribute__(self, "_module_name")),
                object.__getattribute__(self, "_attr_name"),
            )
            object.__setattr__(self, "_resolved", obj)
            globals()[object.__getattribute__(self, "_attr_name")] = obj
        return obj

    def __call__(self, *args, **kwargs):
        return self._resolve()(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._resolve(), name)


for _name, (_module, _attr) in _LAZY_IMPORT_MAP.items():
    globals()[_name] = _LazySymbol(_module, _attr)
del _name, _module, _attr

# ==============================================================================
# CLI GROUP
# ==============================================================================

@click.group(cls=SalehaRichGroup, invoke_without_command=True)
@click.version_option(version=__version__, prog_name="Saleha")
@click.pass_context
def cli(ctx: click.Context) -> None:
    """
    Saleha - Self-Healing Multi-Agent AI Engineering Framework

    For others before itself.
    """
    if ctx.invoked_subcommand is None:
        if sys.stdin is not None and sys.stdin.isatty():
            from saleha.cli.unified_agent import SalehaUnifiedSession

            SalehaUnifiedSession(workspace_root=".", console=console).run_repl()
        else:
            click.echo(ctx.get_help())

# ==============================================================================
# RUN COMMAND - Full Self-Healing Pipeline
# ==============================================================================


# ==============================================================================
# AGENT COMMAND - Autonomous ReAct Loop with Surgical AST Tools
# ==============================================================================


# ==============================================================================
# PLAN COMMAND - Generate Plan Only
# ==============================================================================


# ==============================================================================
# CODE COMMAND - Generate Code Only
# ==============================================================================


# ============================================================================
# ASK COMMAND - One-shot assistant response
# ============================================================================


# ==============================================================================
# TEST COMMAND - Test Code
# ==============================================================================


# ============================================================================
# DEBUG COMMAND - Diagnose and repair code
# ============================================================================


# ==============================================================================
# MODELS COMMAND - Show Available Models
# ==============================================================================


# ============================================================================
# SKILLS COMMAND - Show registered local skills
# ============================================================================


# ============================================================================
# AGENTS COMMAND - Show loaded dynamic agent profiles
# ============================================================================


# ==============================================================================
# PROJECT COMMAND - Multi-file Project Builder (Naya)
# ==============================================================================


# ==============================================================================
# TEAM / SWARM COMMAND - Multi-Agent Collaborative Delivery Pipeline
# ==============================================================================


# ==============================================================================
# SCAN & REFACTOR COMMANDS - Codebase AST Intelligence & Smart Patching
# ==============================================================================


# ==============================================================================
# TOOLS & SANDBOX COMMANDS - Dynamic Tool Calling & VirtualEnv Sandbox Runner
# ==============================================================================


# ==============================================================================
# SERVE & PR COMMANDS - Web Studio Server & Autonomous Git PR Agent
# ==============================================================================


# ==============================================================================
# DOCTOR COMMAND - Diagnostic checklist (New -- built from real bugs this session)
# ==============================================================================


def shutil_which_check():
    import shutil as _shutil
    for candidate in ("python3", "python"):
        if _shutil.which(candidate):
            return candidate
    return None


def _check_ollama():
    try:
        import requests

        from saleha.core.platform.ollama_endpoint import ollama_base_url
        resp = requests.get(f"{ollama_base_url()}/api/tags", timeout=3)
        if resp.status_code == 200:
            models = [m["name"] for m in resp.json().get("models", [])]
            return True, f"{len(models)} model(s) available"
        return False, f"HTTP {resp.status_code}"
    except Exception as e:
        return False, f"Not reachable -- run 'ollama serve' ({e})"

# ==============================================================================
# STATS COMMAND - Show persistent StatsTracker data (Naya)
# ==============================================================================


# ============================================================================
# HISTORY COMMAND - Show recent task history (Naya)
# ============================================================================


# ==============================================================================
# AUDIT COMMAND - Show execution audit records
# ==============================================================================


# ==============================================================================
# SAST COMMAND - Deep AST Security Vulnerability Scanner
# ==============================================================================


# ==============================================================================
# DAG COMMAND - Parallel Directed Acyclic Graph Engine
# ==============================================================================


# ==============================================================================
# CHAT & REPL COMMANDS - Interactive Pair-Programming Shell
# ==============================================================================


# ==============================================================================
# AGENT COMMAND - Autonomous ReAct Tool-Use Loop (v1.1 keystone)
# ==============================================================================


def _one_line(text: str) -> str:
    text = (text or "").strip().replace("\n", " ")
    return text[:100] + ("..." if len(text) > 100 else "")


# ==============================================================================
# EDIT COMMAND - Multi-File Surgical Editor (C1)
# ==============================================================================


# ==============================================================================
# PROFILE COMMAND - Hardware Telemetry Profiler (v1.6)
# ==============================================================================


# ==============================================================================
# METRICS COMMAND - Structured Run Observability (B3)
# ==============================================================================


# ==============================================================================
# DASHBOARD / UI COMMAND - Live Operational Terminal Dashboard
# ==============================================================================


# ==============================================================================
# MEMORY COMMAND GROUP - Long-Term Knowledge Base & Solution Cache
# ==============================================================================


# STATUS COMMAND - Show System Status
# ==============================================================================


# ==============================================================================
# INTERACTIVE COMMAND - Interactive Shell
# ==============================================================================


# ==============================================================================
# MCP, CI/CD REVIEW, & TUI CANVAS COMMANDS
# ==============================================================================


# ==============================================================================
# ENCRYPTED SECRET VAULT COMMANDS
# ==============================================================================


# ==============================================================================
# BENCHMARK EVALUATOR COMMAND
# ==============================================================================


# ==============================================================================
# 6-HORIZON DEEP CAPABILITY COMMANDS
# ==============================================================================


# ==============================================================================
# APEX FRONTIER COMMANDS (REPL, PR REVIEW, VOICE, SWE-BENCH)
# ==============================================================================


# ==============================================================================
# SALEHA HARNESS COMMANDS (DEEPSEEK-STYLE EVALUATION HARNESS)
# ==============================================================================


# ==============================================================================
# NEXT-GEN AI SUPERPOWERS (VISION, FUZZ, RAG, AUTODOC, DB, WORKSPACE)
# ==============================================================================


# ==============================================================================
# ULTIMATE ENTERPRISE HORIZONS (DEPLOY, LOADTEST, SRE, SIDECAR)
# ==============================================================================


# ==============================================================================
# SALEHA V2.0 MAJOR SYSTEMS
# ==============================================================================


# ==============================================================================
# DOOM ENGINE & SALEHA SWARM CLI COMMANDS
# ==============================================================================


# ==============================================================================
# SALEHA v2.6: AGENTSKILLS 1,000+ CATALOG & UNIVERSAL MCP HUB COMMANDS
# ==============================================================================


# ==============================================================================
# SPECIALIZED ORCHESTRATOR CLI COMMANDS (v2.6.0)
# ==============================================================================


from saleha.cli.benchmark_cli import benchmark_cmd  # noqa: E402

# ==============================================================================
# Category modules: each import below runs that file's top-level
# @cli.command()/@cli.group() decorators, which is what actually registers
# those commands against the `cli` group defined above. Must run before the
# doom_group.add_command(...) calls just below, which need the real
# `doom_group` Click object -- imported explicitly from its own submodule
# (not via the generic `from saleha.cli.commands import doom_group` used for
# the others, which would bind this name to the submodule, not the group).
# ==============================================================================
from saleha.cli.commands import (  # noqa: E402
    agent_pc_cmd,  # noqa: F401
    alignment_cmd,  # noqa: F401
    app_cmd,  # noqa: F401
    autonomous_cmd,  # noqa: F401
    clone_cmd,  # noqa: F401
    cloud_cmd,  # noqa: F401
    composer_cmd,  # noqa: F401
    core_agentic,  # noqa: F401
    cyber_cmd,  # noqa: F401
    deploy_infra,  # noqa: F401
    desktop_web,  # noqa: F401
    docs,  # noqa: F401
    enri_cmd,  # noqa: F401
    eval_cmd,  # noqa: F401
    free_cmd,  # noqa: F401
    frontier_cmd,  # noqa: F401
    git_group,  # noqa: F401
    git_release,  # noqa: F401
    governance_cmd,  # noqa: F401
    harness_group,  # noqa: F401
    heartbeat_cmd,  # noqa: F401
    hook_group,  # noqa: F401
    hub_group,  # noqa: F401
    identity_cmd,  # noqa: F401
    indexing_graph,  # noqa: F401
    lang_cmd,  # noqa: F401
    mcp_group,  # noqa: F401
    memory_context,  # noqa: F401
    misc_tools,  # noqa: F401
    native_kernel_cmd,  # noqa: F401
    neural_cmd,  # noqa: F401
    octopus_cmd,  # noqa: F401
    quality_security,  # noqa: F401
    recurrent_depth_cmd,  # noqa: F401
    research_experimental,  # noqa: F401
    rsi_cmd,  # noqa: F401
    sandbox_exec,  # noqa: F401
    scaffold,  # noqa: F401
    scheduler,  # noqa: F401
    self_improve,  # noqa: F401
    sessions_cmd,  # noqa: F401
    skill_group,  # noqa: F401
    supremacy_cmd,  # noqa: F401
    swarm_team,  # noqa: F401
    tasks_cmd,  # noqa: F401
    testing_bench,  # noqa: F401
    tool_connect_cmd,  # noqa: F401
    tool_forge_cmd,  # noqa: F401
    user,  # noqa: F401
    vault_group,  # noqa: F401
    voice_vision,  # noqa: F401
    workflow_cmd,  # noqa: F401
)
from saleha.cli.commands.doom_group import doom_group  # noqa: E402
from saleha.cli.demo_cli import dogfood_cmd  # noqa: E402
from saleha.cli.info_cli import info_cmd  # noqa: E402
from saleha.cli.monorepo_cli import monorepo_group  # noqa: E402
from saleha.cli.release_cli import release_cmd  # noqa: E402
from saleha.cli.soul_cli import soul_group  # noqa: E402
from saleha.cli.start_cli import start_cmd  # noqa: E402

cli.add_command(monorepo_group)
cli.add_command(commands_cmd)
cli.add_command(dogfood_cmd)
cli.add_command(benchmark_cmd)
cli.add_command(info_cmd)
cli.add_command(start_cmd)
cli.add_command(release_cmd)
cli.add_command(soul_group)
doom_group.add_command(monorepo_group)
doom_group.add_command(dogfood_cmd)
doom_group.add_command(benchmark_cmd)
doom_group.add_command(info_cmd)
doom_group.add_command(start_cmd)
doom_group.add_command(release_cmd)
doom_group.add_command(soul_group)

# ==============================================================================
# MAIN ENTRY POINT
# ==============================================================================

if __name__ == '__main__':
    cli()