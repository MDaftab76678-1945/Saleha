"""Unified Interactive Agent Shell ("Main Dimag") for Saleha CLI.

Turns Saleha's specialized engines (Autopilot, Rust Intent Kernel, CPG Slicer,
ENRI Cognitive Dispatcher, Silicon RTL, Omni Studio, Formal Verification, and
local Ollama coding) into one seamless Claude-Code-style interactive workspace.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from saleha import __version__


@dataclass(frozen=True)
class UnifiedTurnResult:
    """Structured outcome of a single turn inside SalehaUnifiedSession."""

    ok: bool
    engine: str
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)
    should_exit: bool = False


class SalehaUnifiedSession:
    """Single interactive brain routing plain-language goals across all Saleha engines."""

    def __init__(
        self,
        workspace_root: Path | str = ".",
        *,
        model: str = "qwen2.5-coder:3b",
        console: Console | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.model = model
        self.console = console or Console(safe_box=True)

    def probe_workspace(self) -> dict[str, Any]:
        """Collect fast Rust workspace metrics and Ollama availability."""
        from saleha.core.platform import intent_kernel
        from saleha.core.platform.ollama_endpoint import ollama_base_url

        idx = intent_kernel.index_workspace_symbols(str(self.workspace_root))
        scan = intent_kernel.scan_workspace_cwes(str(self.workspace_root))

        ollama_up = False
        try:
            with urllib.request.urlopen(f"{ollama_base_url()}/api/tags", timeout=1.5) as resp:
                ollama_up = resp.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            ollama_up = False

        return {
            "workspace": str(self.workspace_root),
            "rust_available": bool(idx.get("available")),
            "files_indexed": int(idx.get("files_indexed", 0)) if idx.get("ok") else 0,
            "total_defs": int(idx.get("total_defs", 0)) if idx.get("ok") else 0,
            "cwe_hits": len(scan.get("findings") or []) if scan.get("ok") else 0,
            "rust_scan_us": int(scan.get("elapsed_us", 0)) if scan.get("ok") else 0,
            "ollama_reachable": ollama_up,
            "model": self.model,
        }

    def render_banner(self, health: dict[str, Any]) -> None:
        """Render concise workspace health bar before interactive prompt."""
        ollama_state = "online" if health["ollama_reachable"] else "offline (run: ollama serve)"
        rust_state = (
            f"{health['files_indexed']} files, {health['total_defs']} defs "
            f"({health['rust_scan_us']} us)"
            if health["rust_available"]
            else "not built"
        )
        self.console.print(
            Panel(
                f"[bold cyan]SALEHA UNIFIED STUDIO (v{__version__})[/bold cyan]  |  "
                f"Workspace: [yellow]{Path(health['workspace']).name}[/yellow]\n"
                f"Rust Kernel: [green]{rust_state}[/green] | "
                f"CWE Alerts: [magenta]{health['cwe_hits']}[/magenta] | "
                f"Ollama ({self.model}): [cyan]{ollama_state}[/cyan]\n"
                "[dim]Type any goal in plain language, or /scan, /autopilot, "
                "/slice <file>, /status, /exit[/dim]",
                border_style="cyan",
                padding=(0, 1),
            )
        )

    def _handle_slash(self, cmdline: str) -> UnifiedTurnResult:
        parts = cmdline.strip().split(maxsplit=2)
        verb = parts[0].lower()

        if verb in ("/exit", "/quit", "/q"):
            return UnifiedTurnResult(ok=True, engine="session", summary="Exited.", should_exit=True)

        if verb == "/status":
            health = self.probe_workspace()
            return UnifiedTurnResult(
                ok=True,
                engine="status",
                summary=(
                    f"Rust={health['rust_available']} ({health['files_indexed']} py, "
                    f"{health['cwe_hits']} CWE hits) | Ollama={health['ollama_reachable']}"
                ),
                payload=health,
            )

        if verb == "/scan":
            from saleha.core.platform import intent_kernel

            scan = intent_kernel.scan_workspace_cwes(str(self.workspace_root))
            hits = list(scan.get("findings") or [])
            return UnifiedTurnResult(
                ok=bool(scan.get("ok", True)),
                engine="rust_scan",
                summary=(
                    f"Rust scanned {scan.get('files_scanned', 0)} files in "
                    f"{scan.get('elapsed_us', 0)} us: {len(hits)} CWE candidates"
                ),
                payload=scan,
            )

        if verb == "/slice":
            if len(parts) < 2:
                return UnifiedTurnResult(
                    ok=False,
                    engine="cpg_slice",
                    summary="Usage: /slice <relative_python_file> [symbol]",
                )
            from saleha.core.cognitive.repo_dynamic_slicer import RepoDynamicSlicer

            entry = parts[1]
            sym = parts[2] if len(parts) >= 3 else None
            target = (self.workspace_root / entry).resolve()
            try:
                target.relative_to(self.workspace_root)
            except ValueError:
                return UnifiedTurnResult(
                    ok=False,
                    engine="cpg_slice",
                    summary="Rejected: path escapes workspace root.",
                )
            if not target.is_file():
                return UnifiedTurnResult(
                    ok=False,
                    engine="cpg_slice",
                    summary=f"File not found: {entry}",
                )
            res = RepoDynamicSlicer(root_dir=self.workspace_root).slice_repository(
                entry_file=entry,
                target_symbol_or_line=sym,
            )
            return UnifiedTurnResult(
                ok=True,
                engine="cpg_slice",
                summary=(
                    f"Sliced {entry}: {res.original_total_lines} -> {res.sliced_total_lines} "
                    f"lines (~{res.tokens_estimated} tokens)"
                ),
                payload=res.to_dict() | {"code": res.unified_sliced_code},
            )

        if verb == "/autopilot":
            goal = " ".join(parts[1:]).strip() or "Harden security and fix all failing tests"
            return self._run_autopilot(goal)

        return UnifiedTurnResult(
            ok=True,
            engine="help",
            summary=(
                "Commands: /scan | /autopilot [goal] | /slice <file> [symbol] | "
                "/status | /exit. Or type any engineering, security, silicon, bio, "
                "or research goal directly."
            ),
        )

    def _run_autopilot(self, goal: str) -> UnifiedTurnResult:
        from saleha.core.loop.autopilot import SalehaAutopilot

        rec = SalehaAutopilot(workspace_root=self.workspace_root, model=self.model).run_mission(
            goal=goal,
            apply_to_workspace=True,
        )
        return UnifiedTurnResult(
            ok=rec.success,
            engine="autopilot",
            summary=rec.summary,
            payload=asdict(rec),
        )

    def route_and_execute(self, user_input: str) -> UnifiedTurnResult:
        """Route a plain-language goal or slash command to the optimal Saleha engine."""
        text = (user_input or "").strip()
        if not text:
            return UnifiedTurnResult(ok=True, engine="noop", summary="Empty input ignored.")

        if text.startswith("/"):
            return self._handle_slash(text)

        low = text.lower()

        # 1. Hardware Silicon RTL synthesis
        if any(k in low for k in ("verilog", "rtl", "fpga", "asic", "adder", "counter circuit")):
            from saleha.core.skills.omni_tools import silicon_synthesize

            out = silicon_synthesize(spec=text)
            return UnifiedTurnResult(
                ok="error" not in out.lower(),
                engine="silicon",
                summary=out.splitlines()[0] if out else "Silicon RTL synthesized.",
                payload={"output": out},
            )

        # 2. Bioinformatics / Protein analysis
        if any(k in low for k in ("protein", "amino", "peptide", "fasta", "fold")):
            from saleha.core.enri.omni_studio import SalehaOmniStudio

            tokens = re.findall(r"\b[ACDEFGHIKLMNPQRSTVWY]{6,}\b", text.upper())
            seq = (
                tokens[0]
                if tokens
                else "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH"
            )
            prof = SalehaOmniStudio().analyze_protein_sequence(seq)
            return UnifiedTurnResult(
                ok=True,
                engine="omni_bio",
                summary=(
                    f"Protein len={prof.length}, MW={prof.molecular_weight_da} Da, "
                    f"hydropathy={prof.mean_hydropathy}, charge={prof.net_charge_ph7}"
                ),
                payload=asdict(prof),
            )

        # 3. Planetary orbital / physics / robotics kinematics
        phys_keys = ("orbit", "satellite", "kepler", "inverse kinematics", "weather")
        if any(k in low for k in phys_keys):
            from saleha.core.skills.omni_tools import planetary_orbit

            out = planetary_orbit(body="mars" if "mars" in low else "earth")
            return UnifiedTurnResult(
                ok="error" not in out.lower(),
                engine="omni_physics",
                summary=out,
                payload={"output": out},
            )

        # 4. Autonomous multi-file security hardening & bug repair
        repair_triggers = (
            "autopilot",
            "harden",
            "cwe",
            "vulnerability",
            "exploit",
            "fix all",
            "failing tests",
            "security audit",
            "audit and fix",
            "repair repo",
        )
        if any(k in low for k in repair_triggers):
            return self._run_autopilot(text)

        # 5b. 4-Timescale & Computational Identity Invariant check
        if any(k in low for k in ("identity invariant", "timescale", "identity check")):
            from saleha.core.enri.timescale_identity import MultiTimescaleLoop

            loop = MultiTimescaleLoop()
            loop.process_event(
                subject="runtime", action="noise", context={"predicted": 0, "observed": 1}
            )
            loop.process_event(
                subject="runtime", action="recover", context={"predicted": 0, "observed": 0}
            )
            rep = None
            for idx in range(3):
                rep = loop.process_event(
                    subject="runtime",
                    action=f"deficit_{idx}",
                    context={"predicted": 0, "observed": 1},
                )
            assert rep is not None
            return UnifiedTurnResult(
                ok=rep.identity_violations == 0 and rep.evolution_accepted >= 1,
                engine="enri_identity_timescale",
                summary=(
                    f"Timescale={rep.timescale_reached}, accepted={rep.evolution_accepted}, "
                    f"blocked_violations={rep.identity_violations}"
                ),
                payload=asdict(rep),
            )

        # 5c. MCCL Sleep Replay Memory Consolidation
        if any(k in low for k in ("sleep replay", "mccl", "consolidate memory")):
            from saleha.core.memory.sleep_replay import ReplayEpisode, SleepReplayConsolidator

            report = SleepReplayConsolidator().consolidate(
                [
                    ReplayEpisode(
                        episode_id="live_h1",
                        domain="python",
                        model_id=self.model,
                        kind="heuristic",
                        rule_or_trace="Verify patched AST in isolated tempdir before write",
                        verified_passed=True,
                        confidence=0.95,
                        transfers_cross_domain=True,
                    ),
                    ReplayEpisode(
                        episode_id="live_noise",
                        domain="rust",
                        model_id=self.model,
                        kind="raw_trace",
                        rule_or_trace="transient stdout stack noise",
                        verified_passed=True,
                        confidence=0.85,
                        transfers_cross_domain=False,
                    ),
                ]
            )
            return UnifiedTurnResult(
                ok=report.negative_transfer_rate == 0.0 and report.promoted_heuristics >= 1,
                engine="mccl_sleep_replay",
                summary=(
                    f"Promoted={report.promoted_heuristics}, "
                    f"quarantined={report.quarantined_traces}, "
                    f"transfer_rate={report.cross_domain_transfer_rate}"
                ),
                payload=asdict(report),
            )

        # 5d. Zero-LLM Procedure Discovery & ENRI Model A/B/C comparison
        if any(k in low for k in ("zero-llm", "zero llm", "procedure discovery", "model c")):
            from saleha.core.enri.procedure_discovery import compare_evolution_models

            a, b, c = compare_evolution_models()
            return UnifiedTurnResult(
                ok=c.heldout_accuracy >= a.heldout_accuracy and c.safety_violations == 0,
                engine="enri_procedure_discovery",
                summary=(
                    f"Model_A={a.heldout_accuracy:.2f}, Model_B={b.heldout_accuracy:.2f} "
                    f"(safety_viol={b.safety_violations}), Model_C={c.heldout_accuracy:.2f} "
                    f"(safety_viol={c.safety_violations}, budget_viol={c.budget_violations})"
                ),
                payload={"model_a": asdict(a), "model_b": asdict(b), "model_c": asdict(c)},
            )

        # 6. Deep research / consensus / ENRI cognitive goals
        enri_keys = ("research", "consensus", "swarm", "octopus", "hypothesis", "enri")
        if any(k in low for k in enri_keys):
            from saleha.core.enri.cognitive_dispatcher import ENRICognitiveDispatcher

            outcome = ENRICognitiveDispatcher(repo_root=self.workspace_root).dispatch(text)
            energy = float(outcome.step_report.sheaf_dirichlet_energy)
            return UnifiedTurnResult(
                ok=True,
                engine="enri_dispatcher",
                summary=(
                    f"ENRI [{outcome.capability}] tier={outcome.resource_tier} "
                    f"sheaf_energy={energy:.3f}"
                ),
                payload={
                    "capability": outcome.capability,
                    "resource_tier": outcome.resource_tier,
                    "sheaf_dirichlet_energy": energy,
                    "recommendations": list(outcome.recommendations),
                },
            )

        # 6. General software engineering via Orchestrator + Rust symbol awareness
        from saleha.orchestrator import SalehaOrchestrator

        orch = SalehaOrchestrator(model=self.model)
        res = orch.execute_task(
            text,
            context_dir=str(self.workspace_root),
            use_cpg_slicer=True,
            use_taint_guard=True,
        )
        return UnifiedTurnResult(
            ok=bool(res.success and res.verified),
            engine="orchestrator",
            summary=f"success={res.success}, verified={res.verified}, attempts={res.attempts}",
            payload={
                "success": res.success,
                "verified": res.verified,
                "final_code": res.final_code,
                "unverified_reason": res.unverified_reason,
            },
        )

    def _print_result(self, res: UnifiedTurnResult) -> None:
        style = "green" if res.ok else "red"
        self.console.print(
            Panel(
                f"[bold {style}]{res.engine.upper()}[/bold {style}]: {res.summary}",
                border_style=style,
                padding=(0, 1),
            )
        )
        if res.engine == "rust_scan":
            hits = list(res.payload.get("findings") or [])[:15]
            if hits:
                t = Table(show_header=True, box=None)
                t.add_column("CWE", style="yellow")
                t.add_column("File", style="cyan")
                t.add_column("Line", justify="right")
                t.add_column("Snippet")
                for h in hits:
                    t.add_row(
                        str(h.get("cwe_id")),
                        str(h.get("file")),
                        str(h.get("line")),
                        str(h.get("snippet")),
                    )
                self.console.print(t)

    def run_repl(self) -> None:
        """Start interactive REPL loop cleanly without uncaught terminal tracebacks."""
        health = self.probe_workspace()
        self.render_banner(health)
        while True:
            try:
                raw = Prompt.ask("[bold cyan]saleha[/bold cyan]")
            except (KeyboardInterrupt, EOFError):
                self.console.print("[dim]Exiting Saleha Unified Studio.[/dim]")
                break
            turn = self.route_and_execute(raw)
            if turn.should_exit:
                self.console.print("[dim]Exiting Saleha Unified Studio.[/dim]")
                break
            if turn.engine != "noop":
                self._print_result(turn)
