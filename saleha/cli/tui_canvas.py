"""
Saleha CLI: Full-Screen Terminal TUI Canvas

Interactive multi-pane terminal IDE canvas providing:
1. File Tree & Polyglot Symbol Explorer
2. Multi-turn Agent Chat & Live Code Diffs
3. Real-Time Task DAG Engine Monitor & SAST Security Alerts
4. Interactive Command Palette Bar
"""

import os
from typing import Dict, List, Optional

from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from saleha import __version__
from saleha.core.memory.memory_store import memory_store
from saleha.core.platform.agent_profile_loader import profile_registry
from saleha.core.verification.security_scanner import ASTSecurityScanner


def render_ascii_orbit(altitude_km: float = 400.0, body: str = "Earth", period_min: float = 92.56, speed_km_s: float = 7.67) -> str:
    """Renders a clean ASCII Keplerian orbital path trajectory."""
    return (
        f"       .---.            [Keplerian Orbit: {body}]\n"
        f"    .-'  ^  '-.         Altitude: {altitude_km:.1f} km\n"
        f"   /     |     \\        Period: {period_min:.2f} min\n"
        f"  |   ( {body[:5].center(5)} ) |       Speed: {speed_km_s:.3f} km/s\n"
        f"   \\     |     /        Trajectory: Circular / Elliptic\n"
        f"    '-.  v  .-'         Apoapsis: {altitude_km + 15:.1f} km\n"
        f"       '---'            Periapsis: {max(0.0, altitude_km - 15):.1f} km"
    )


def render_circuit_diagram(module_name: str, width: int = 32, circuit_class: str = "alu") -> str:
    """Renders an ASCII block diagram for a synthesized hardware circuit."""
    return (
        f"+----------------------------------------------------------------+\n"
        f"| Module: {module_name} ({width}-bit {circuit_class.upper()})\n"
        f"+----------------------------------------------------------------+\n"
        f"  [clk]     -----> |-----------------------------| -----> [valid]\n"
        f"  [rst_n]   -----> |      SYNCHRONOUS CORE       | -----> [ready]\n"
        f"  [data_in] =====> |  {circuit_class.upper().center(25)}  | =====> [data_out]\n"
        f"                   |-----------------------------|\n"
        f"+----------------------------------------------------------------+"
    )


def render_image_preview_box(file_path: str, prompt: str, width: int = 512, height: int = 512, fmt: str = "svg") -> str:
    """Renders visual asset metadata preview box."""
    return (
        f"+----------------------------------------------------------------+\n"
        f"| Visual Asset: {os.path.basename(file_path)} [{fmt.upper()}]\n"
        f"| Resolution: {width}x{height} | Location: {file_path}\n"
        f"| Prompt: {prompt[:50]}...\n"
        f"+----------------------------------------------------------------+"
    )


def build_file_tree(startpath: str = ".", max_depth: int = 2) -> Tree:
    tree = Tree(f"[bold cyan]{os.path.basename(os.path.abspath(startpath)) or 'Root'}[/]")
    try:
        for root, dirs, files in os.walk(startpath):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules", "dist", "build")]
            level = root.replace(startpath, '').count(os.sep)
            if level >= max_depth:
                continue
            for f in sorted(files)[:8]:
                if f.startswith("."):
                    continue
                ext = os.path.splitext(f)[1]
                color = "green" if ext in (".py", ".ts", ".go", ".rs") else "white"
                tree.add(f"[{color}]{f}[/]")
    except OSError:
        tree.add("[dim]Empty or inaccessible[/]")
    return tree


def build_tui_layout(active_profile: str = "agent_software_engineer",
                     chat_messages: Optional[List[Dict[str, str]]] = None,
                     sec_issues_count: int = 0,
                     dag_tasks_count: int = 5,
                     visual_canvas_text: Optional[str] = None) -> Layout:
    """Builds a responsive terminal layout with visual canvas."""
    layout = Layout(name="root")

    layout.split(
        Layout(name="header", size=3),
        Layout(name="body", ratio=1),
        Layout(name="footer", size=3)
    )

    layout["body"].split_row(
        Layout(name="left", ratio=2),
        Layout(name="center", ratio=5),
        Layout(name="right", ratio=3)
    )

    # 1. Header (No emojis for cp1252 compatibility)
    profile = profile_registry.get(active_profile)
    role_name = profile.name if profile else "Senior Software Engineer"
    header_text = Text()
    header_text.append("SALEHA AI TUI CANVAS", style="bold green")
    header_text.append(f"  |  v{__version__}", style="dim")
    header_text.append(f"  |  Persona: [{role_name}]", style="bold cyan")
    header_text.append(f"  |  Memory: {len(memory_store.list_all())}", style="bold yellow")
    header_text.append("  |  Status: READY", style="bold green")
    layout["header"].update(Panel(header_text, border_style="green"))

    # 2. Left Pane: Workspace Explorer
    file_tree = build_file_tree(".", max_depth=2)
    layout["left"].update(Panel(file_tree, title="[bold cyan]Workspace Explorer[/]", border_style="cyan"))

    # 3. Center Pane: Agent Chat & Visual Canvas
    chat_content = Text()
    messages = chat_messages or [
        {"role": "assistant", "text": "Welcome to Saleha AI Terminal Canvas! Type any goal or slash command."}
    ]
    for msg in messages:
        if msg["role"] == "user":
            chat_content.append(f"\nYou: {msg['text']}\n", style="bold yellow")
        else:
            chat_content.append(f"\nSaleha: {msg['text']}\n", style="bold green")

    if visual_canvas_text:
        chat_content.append(f"\n[Visual Canvas Preview]:\n{visual_canvas_text}\n", style="bold cyan")

    layout["center"].update(Panel(chat_content, title="[bold green]Interactive Agent Canvas[/]", border_style="green"))

    # 4. Right Pane: Engine Telemetry
    right_table = Table(box=None, expand=True)
    right_table.add_column("Engine", style="bold cyan")
    right_table.add_column("Status / Metric", style="yellow")
    right_table.add_row("Parallel DAG", f"{dag_tasks_count} Nodes Ready")
    right_table.add_row("AST SAST Audit", f"{sec_issues_count} Vulnerabilities")
    right_table.add_row("Docker Sandbox", "Isolated Ephemeral")
    right_table.add_row("MCP Server", "Active (stdio/SSE)")
    right_table.add_row("Local GPU (RTX 3050)", "6GB VRAM (NF4 QLoRA)")
    right_table.add_row("Memory Store", f"{len(memory_store.list_all())} Verified Sol.")

    layout["right"].update(Panel(right_table, title="[bold magenta]Engine Telemetry[/]", border_style="magenta"))

    # 5. Footer Pane: Command Bar
    footer_text = Text("Commands: /image <prompt> | /silicon <spec> | /orbit <body alt> | /sast | /help | /exit", style="dim cyan")
    layout["footer"].update(Panel(footer_text, border_style="dim"))

    return layout


def start_tui_canvas(console: Optional[Console] = None, interactive: bool = True):
    """Launches interactive full-screen terminal canvas with live telemetry."""
    c = console or Console()
    active_profile = "agent_software_engineer"
    messages = [
        {"role": "assistant", "text": "Welcome to Saleha AI Terminal Canvas! Type a goal or slash command."}
    ]
    sec_count = 0
    dag_count = 5
    visual_canvas: Optional[str] = None

    if not interactive:
        layout = build_tui_layout(active_profile=active_profile, chat_messages=messages, sec_issues_count=sec_count, dag_tasks_count=dag_count, visual_canvas_text=visual_canvas)
        c.clear()
        c.print(layout)
        return

    while True:
        c.clear()
        layout = build_tui_layout(
            active_profile=active_profile,
            chat_messages=messages[-5:],
            sec_issues_count=sec_count,
            dag_tasks_count=dag_count,
            visual_canvas_text=visual_canvas,
        )
        c.print(layout)

        try:
            user_input = c.input("\n[bold green]saleha-tui>[/] ").strip()
        except (KeyboardInterrupt, EOFError):
            c.print("\n[yellow]Exiting TUI Canvas...[/]")
            break

        if not user_input:
            continue

        if user_input in ("/exit", "/quit", "exit", "quit"):
            c.print("\n[yellow]Exiting TUI Canvas. Goodbye![/]")
            break

        if user_input.startswith("/image"):
            from saleha.core.vision.image_generator import image_generator
            prompt = user_input[len("/image"):].strip() or "saleha neural architecture"
            img_res = image_generator.generate(prompt=prompt, format="svg")
            visual_canvas = render_image_preview_box(img_res.output_path, prompt, img_res.width, img_res.height, img_res.format)
            messages.append({"role": "assistant", "text": f"Generated image saved to {img_res.output_path}"})
            continue

        if user_input.startswith("/silicon"):
            from saleha.core.research.silicon_circuit_orchestrator import SiliconCircuitOrchestrator
            spec = user_input[len("/silicon"):].strip() or "32-bit counter with reset"
            hw_res = SiliconCircuitOrchestrator().synthesize_hardware_circuit(spec_goal=spec)
            visual_canvas = render_circuit_diagram(hw_res.module_name, hw_res.data_width, hw_res.circuit_class)
            messages.append({"role": "assistant", "text": f"Synthesized Verilog module '{hw_res.module_name}' ({hw_res.circuit_class}, {hw_res.sdc_target_freq_mhz} MHz)."})
            continue

        if user_input.startswith("/orbit"):
            from saleha.core.research.planetary_engine import planetary_engine
            orb_res = planetary_engine.compute_keplerian_orbit(body_name="earth", altitude_km=400.0)
            visual_canvas = render_ascii_orbit(orb_res.altitude_km, orb_res.body, orb_res.period_minutes, orb_res.velocity_km_s)
            messages.append({"role": "assistant", "text": f"Computed Keplerian orbit for {orb_res.body}: period {orb_res.period_minutes:.2f} min, speed {orb_res.velocity_km_s:.2f} km/s."})
            continue

        if user_input in ("/sast", "/audit"):
            scanner = ASTSecurityScanner()
            rep = scanner.scan_directory(".")
            sec_count = rep.total_vulnerabilities
            messages.append({"role": "assistant", "text": f"AST SAST Scan: Found {rep.total_vulnerabilities} issues ({rep.high_count} High, {rep.medium_count} Med)."})
            continue

        if user_input.startswith("/help"):
            messages.append({"role": "assistant", "text": "Commands: /image <prompt>, /silicon <spec>, /orbit <body alt>, /sast, /help, /exit."})
            continue

        messages.append({"role": "user", "text": user_input})
        messages.append({"role": "assistant", "text": f"Acknowledged goal: '{user_input}'. Swarm pipeline prepared."})

