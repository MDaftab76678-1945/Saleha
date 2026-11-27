"""Auto-extracted from the former monolithic saleha/cli/commands.py.

Imports `cli` to register commands against the same Click group, and `_cmds`
(the package module itself) so any reference to a lazily-imported name (see
_LAZY_IMPORT_MAP in __init__.py) or a shared helper resolves through the
original module -- this keeps mock.patch("saleha.cli.commands.X") working
for tests that patch those names, and preserves the PEP 562 lazy-loading
behavior for whatever this file's commands use.
"""
from __future__ import annotations

import json
from typing import Optional

import click
from rich.panel import Panel
from rich.table import Table

from saleha.cli import commands as _cmds
from saleha.cli.commands import cli, console


@cli.group(name='mcp')
def mcp_group() -> None:
    """Universal Model Context Protocol (MCP) Multi-Platform Hub."""
    pass

@mcp_group.command(name='list')
@click.option('--category', '-c', help='Filter MCP servers by category')
def mcp_list_cmd(category: Optional[str]) -> None:
    """List all 30+ pre-configured MCP servers."""
    from saleha.core.platform.mcp_hub import mcp_hub
    servers = mcp_hub.list_servers(category=category)
    table = Table(title='Universal Model Context Protocol (MCP) Server Hub', border_style='cyan')
    table.add_column('Server Name', style='bold cyan')
    table.add_column('Category', style='magenta')
    table.add_column('Transport', style='yellow')
    table.add_column('Description', style='white')
    for s in servers:
        table.add_row(s.name, s.category, s.transport, s.description)
    console.print(table)
    console.print(f"[dim]Total: {len(servers)} pre-configured servers. Export configs using 'saleha mcp export <platform>'.[/dim]")

@mcp_group.command(name='export')
@click.argument('platform', type=click.Choice(['cursor', 'claude', 'gemini', 'vscode', 'windsurf', 'zed', 'jetbrains', 'universal'], case_sensitive=False))
@click.option('--output', '-o', help='Optional custom output file path')
def mcp_export_cmd(platform: str, output: Optional[str]) -> None:
    """Export tailored MCP configuration for Cursor, Claude, VS Code, Windsurf, Zed, or JetBrains."""
    from saleha.core.platform.mcp_hub import mcp_hub
    target_file, config_data = mcp_hub.export_config(platform, output_path=output)
    console.print(f'[bold green]Exported {platform.upper()} MCP configuration to: [underline]{target_file}[/underline][/bold green]')
    console.print(Panel(json.dumps(config_data, indent=2)[:400] + '\n  ...', title=f'{platform.upper()} Configuration Snippet', border_style='cyan'))

@mcp_group.command(name='connect')
@click.argument('server_name')
def mcp_connect_cmd(server_name: str) -> None:
    """Test connection to an MCP server."""
    from saleha.core.platform.mcp_hub import mcp_hub
    res = mcp_hub.connect_server(server_name)
    if res.get('success'):
        console.print(f"[bold green]{res['message']}[/bold green]")
    else:
        console.print(f"[bold red]Connection failed: {res.get('error')}[/bold red]")

@mcp_group.command(name='serve')
def mcp_serve_cmd() -> None:
    """Start Saleha's standard JSON-RPC 2.0 stdio MCP server."""
    server = _cmds.MCPServer()
    console.print('[bold green]Saleha MCP Server running over stdio (JSON-RPC 2.0)...[/bold green]')
    server.run_stdio_loop()     # was run_stdio(), which MCPServer never had


@mcp_group.group(name='notebooklm')
def mcp_notebooklm_group() -> None:
    """Google NotebookLM source utilization, querying, and context ingestion."""
    pass


@mcp_notebooklm_group.command(name='list')
@click.option('--max-results', '-n', default=100, help='Maximum notebooks to list')
def mcp_notebooklm_list(max_results: int) -> None:
    """List Google NotebookLM notebooks."""
    from saleha.core.platform.notebooklm_source_util import notebooklm_client
    try:
        notebooks = notebooklm_client.list_notebooks(max_results=max_results)
        table = Table(title="Google NotebookLM Notebooks", border_style="cyan")
        table.add_column("Notebook ID", style="bold cyan")
        table.add_column("Title", style="white")
        table.add_column("Sources", style="magenta")
        for nb in notebooks:
            table.add_row(
                str(nb.get("id", "")),
                str(nb.get("title", "")),
                str(nb.get("source_count", 0)),
            )
        console.print(table)
        console.print(f"[dim]Total: {len(notebooks)} notebook(s)[/dim]")
    except Exception as exc:
        console.print(f"[bold red]Error listing notebooks: {exc}[/bold red]")


@mcp_notebooklm_group.command(name='sources')
@click.argument('notebook_id')
def mcp_notebooklm_sources(notebook_id: str) -> None:
    """List indexed sources inside a NotebookLM notebook."""
    from saleha.core.platform.notebooklm_source_util import notebooklm_client
    try:
        sources = notebooklm_client.list_sources(notebook_id)
        table = Table(title=f"NotebookLM Sources ({notebook_id})", border_style="cyan")
        table.add_column("Source ID", style="bold cyan")
        table.add_column("Title", style="white")
        table.add_column("Type", style="magenta")
        for s in sources:
            table.add_row(
                str(s.get("id", "")),
                str(s.get("title", "")),
                str(s.get("type") or s.get("source_type") or ""),
            )
        console.print(table)
        console.print(f"[dim]Total: {len(sources)} source(s)[/dim]")
    except Exception as exc:
        console.print(f"[bold red]Error listing sources: {exc}[/bold red]")


@mcp_notebooklm_group.command(name='content')
@click.argument('source_id')
@click.option('--output', '-o', help='Optional file path to save content')
def mcp_notebooklm_content(source_id: str, output: Optional[str]) -> None:
    """Read extracted text content from an indexed source."""
    from saleha.core.platform.notebooklm_source_util import notebooklm_client
    try:
        data = notebooklm_client.get_source_content(source_id)
        content = data.get("content", "")
        title = data.get("title", "Untitled Source")
        char_count = data.get("char_count", len(content))
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(content)
            console.print(f"[bold green]Saved {char_count} characters to {output}[/bold green]")
        else:
            console.print(Panel(content[:2000] + ("\n... [Content Truncated]" if len(content) > 2000 else ""), title=f"Source: {title} ({char_count} chars)", border_style="cyan"))
    except Exception as exc:
        console.print(f"[bold red]Error reading source content: {exc}[/bold red]")


@mcp_notebooklm_group.command(name='query')
@click.argument('notebook_id')
@click.argument('question')
@click.option('--timeout', '-t', default=120.0, help='Query timeout in seconds')
def mcp_notebooklm_query(notebook_id: str, question: str, timeout: float) -> None:
    """Ask a grounded question against indexed notebook sources."""
    from saleha.core.platform.notebooklm_source_util import notebooklm_client
    try:
        res = notebooklm_client.query_notebook(notebook_id, question, timeout=timeout)
        answer = res.get("answer", str(res))
        console.print(Panel(answer, title=f"NotebookLM Answer ({notebook_id})", border_style="green"))
    except Exception as exc:
        console.print(f"[bold red]Query error: {exc}[/bold red]")


@mcp_notebooklm_group.command(name='ingest')
@click.argument('notebook_id')
@click.option('--max-chars', default=8000, help='Max characters per source')
@click.option('--output', '-o', help='Optional path to write markdown context')
def mcp_notebooklm_ingest(notebook_id: str, max_chars: int, output: Optional[str]) -> None:
    """Ingest notebook sources and compile into structured context."""
    from saleha.core.platform.notebooklm_source_util import notebooklm_reader
    try:
        ctx = notebooklm_reader.get_notebook_context(notebook_id, max_chars_per_source=max_chars)
        if output:
            with open(output, "w", encoding="utf-8") as f:
                f.write(ctx)
            console.print(f"[bold green]Ingested context written to {output}[/bold green]")
        else:
            console.print(Panel(ctx[:2000] + ("\n... [Truncated]" if len(ctx) > 2000 else ""), title=f"Ingested Context ({len(ctx)} chars)", border_style="cyan"))
    except Exception as exc:
        console.print(f"[bold red]Error ingesting context: {exc}[/bold red]")


@mcp_group.command(name="manifest")
@click.option("--write", is_flag=True, help="Write MCP Registry server.json manifest to disk.")
@click.option("--output", "-o", default="server.json", help="Destination manifest path.")
@click.option("--json", "as_json", is_flag=True, help="Print manifest JSON.")
def mcp_manifest_cmd(write: bool, output: str, as_json: bool) -> None:
    """Inspect or export Saleha's MCP Registry server.json manifest."""
    from saleha.core.platform.mcp_server import SalehaMCPServer

    server = SalehaMCPServer()
    manifest = server.server_manifest()
    if write:
        written = server.export_server_json(output)
        manifest = {**manifest, "written_path": str(written)}
    if as_json or not write:
        click.echo(json.dumps(manifest, indent=2))
        return
    console.print(f"Wrote MCP Registry manifest to {output} ({len(manifest['tools'])} tools).")
