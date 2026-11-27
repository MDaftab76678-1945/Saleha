"""Rich categorized CLI theme, fuzzy typo hints, and command explorer for Saleha."""

from __future__ import annotations

import difflib
import io
import json

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from saleha import __version__

COMMAND_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Core Coding & Repair",
        (
            "live", "autopilot", "run", "fix", "agent", "ask", "chat", "plan",
            "code", "edit", "refactor", "solve", "review",
        ),
    ),
    (
        "ENRI & Intelligence",
        ("enri", "deep-research", "dna", "twin", "soul", "silicon-build", "design-model", "vision"),
    ),
    (
        "Verification & Security",
        (
            "verify", "sast", "sandbox", "test",
            "check-concurrency", "doctor", "audit", "merkle-audit",
        ),
    ),
    (
        "Multi-Agent & Swarm",
        ("team", "swarm", "octopus", "council", "debate", "consensus", "dag", "doom"),
    ),
    (
        "Models, Tools & Runtime",
        ("models", "free", "cloud", "mcp", "skills", "tools", "vault", "lang", "tune"),
    ),
    (
        "Surfaces & Workspace",
        ("start", "tui", "serve", "desktop", "web", "dashboard", "status", "stats", "clone"),
    ),
)


def _short_help(cmd: click.Command) -> str:
    doc = (cmd.short_help or cmd.help or "").strip().splitlines()
    text = doc[0].strip() if doc else ""
    return text[:68] + ("..." if len(text) > 68 else "")


def render_categorized_help(group: click.Group, ctx: click.Context) -> str:
    """Render Saleha's categorized Rich CLI overview into an ASCII-safe string."""
    buf = io.StringIO()
    con = Console(file=buf, force_terminal=False, color_system=None, safe_box=True, width=100)

    header = Text()
    header.append(f"SALEHA AI v{__version__}", style="bold cyan")
    header.append("  |  Local-First Autonomous Engineering OS (ENRI + Rust + Ollama)\n")
    header.append("Usage: saleha [OPTIONS] COMMAND [ARGS]...", style="dim")
    con.print(Panel(header, border_style="cyan", padding=(0, 1)))

    all_cmds = group.commands
    shown = 0
    for cat_name, names in COMMAND_CATEGORIES:
        present = [(n, all_cmds[n]) for n in names if n in all_cmds]
        if not present:
            continue
        table = Table(
            title=cat_name,
            title_justify="left",
            show_header=False,
            box=None,
            padding=(0, 2),
            expand=False,
        )
        table.add_column("Command", style="bold", width=20, no_wrap=True)
        table.add_column("Summary", width=74)
        for name, cmd in present:
            table.add_row(name, _short_help(cmd))
            shown += 1
        con.print(table)
        con.print()

    extra_count = max(0, len(all_cmds) - shown)
    footer = Text()
    footer.append("Quickstart:\n", style="bold")
    footer.append('  saleha run "fix failing tests"       # Plan, code, test & self-heal\n')
    footer.append("  saleha enri bench                    # Run E1-E11 ENRI benchmarks\n")
    footer.append(
        "  saleha enri omni                     # Protein, robotics IK & weather physics\n"
    )
    footer.append("  saleha doctor                        # Check Ollama, Python, Rust & Git\n")
    footer.append(
        f"  saleha commands --all                # Browse all {len(all_cmds)} commands "
        f"(+{extra_count} specialized)"
    )
    con.print(Panel(footer, border_style="blue", padding=(0, 1)))
    return buf.getvalue()


class SalehaRichGroup(click.Group):
    """Click Group with categorized Rich help and fuzzy command suggestions."""

    def format_help(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        formatter.write(render_categorized_help(self, ctx))

    def resolve_command(
        self,
        ctx: click.Context,
        args: list[str],
    ) -> tuple[str | None, click.Command | None, list[str]]:
        try:
            return super().resolve_command(ctx, args)
        except click.UsageError as exc:
            if args:
                matches = difflib.get_close_matches(
                    args[0], list(self.commands.keys()), n=3, cutoff=0.5
                )
                if matches:
                    hint = ", ".join(matches)
                    raise click.UsageError(
                        f"{exc.message}\n\nDid you mean: {hint}?\n"
                        "Run `saleha commands --filter <word>` to search all commands.",
                        ctx=ctx,
                    ) from exc
            raise


@click.command(name="commands")
@click.option("--filter", "query", default="", help="Filter commands by name or description.")
@click.option("--all", "show_all", is_flag=True, help="Show all registered commands.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable command catalog.")
@click.pass_context
def commands_cmd(ctx: click.Context, query: str, show_all: bool, as_json: bool) -> None:
    """Browse or search all registered Saleha CLI commands."""
    root = ctx.parent.command if ctx.parent is not None else None
    if not isinstance(root, click.Group):
        click.echo("No parent command group.")
        return

    q = (query or "").strip().lower()
    rows: list[dict[str, str]] = []
    for name in sorted(root.commands):
        cmd = root.commands[name]
        summary = _short_help(cmd)
        if q and q not in name.lower() and q not in summary.lower():
            continue
        rows.append({"command": name, "summary": summary})

    if not show_all and not q and not as_json:
        rows = rows[:40]

    if as_json:
        click.echo(json.dumps(rows, indent=2))
        return

    con = Console(safe_box=True)
    table = Table(title=f"Saleha Commands ({len(rows)} shown / {len(root.commands)} total)")
    table.add_column("Command", style="bold cyan", no_wrap=True)
    table.add_column("Description")
    for r in rows:
        table.add_row(r["command"], r["summary"])
    con.print(table)
