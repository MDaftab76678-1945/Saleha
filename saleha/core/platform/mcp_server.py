"""SalehaMCPServer: Universal JSON-RPC 2.0 Model Context Protocol (MCP) Server for IDE Integrations."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List

from saleha.core.cognitive.neuro_symbolic_engine import neuro_symbolic_engine
from saleha.core.sandbox.ephemeral_container_runner import container_runner
from saleha.core.ui.notebook_engine import notebook_engine


@dataclass
class MCPToolDefinition:
    """Represents an MCP Tool specification."""
    name: str
    description: str
    inputSchema: Dict[str, Any]


class SalehaMCPServer:
    """Standard Model Context Protocol (MCP) server exposing Saleha's autonomous agents,

    AST compiler, Ephemeral Sandbox, and Notebook Engine to Cursor, VS Code, and Claude Desktop.
    """

    def __init__(self):
        self.server_name = "saleha-mcp-server"
        self.version = "3.2.0"
        self._tools: Dict[str, MCPToolDefinition] = {
            "execute_swarm_dag": MCPToolDefinition(
                name="execute_swarm_dag",
                description="Executes a full 27-agent autonomous DAG pipeline for any software goal.",
                inputSchema={
                    "type": "object",
                    "properties": {"goal": {"type": "string", "description": "The engineering task or architecture goal"}},
                    "required": ["goal"],
                },
            ),
            "validate_ast_code": MCPToolDefinition(
                name="validate_ast_code",
                description="Validates Python code for deterministic AST syntax, PEP typing, and OWASP security.",
                inputSchema={
                    "type": "object",
                    "properties": {"code": {"type": "string", "description": "Python source code"}},
                    "required": ["code"],
                },
            ),
            "run_container_sandbox": MCPToolDefinition(
                name="run_container_sandbox",
                description="Executes arbitrary code in an isolated Ephemeral Container Sandbox (256MB RAM / 1.0 CPU).",
                inputSchema={
                    "type": "object",
                    "properties": {"code": {"type": "string", "description": "Code to execute in sandbox"}},
                    "required": ["code"],
                },
            ),
            "score_code_rlif": MCPToolDefinition(
                name="score_code_rlif",
                description="Computes Neuro-Symbolic Invariant RLIF Fitness Score (0.0 - 1.0) with detailed diagnostics.",
                inputSchema={
                    "type": "object",
                    "properties": {"code": {"type": "string", "description": "Python source code to score"}},
                    "required": ["code"],
                },
            ),
            "synthesize_notebook": MCPToolDefinition(
                name="synthesize_notebook",
                description="Generates an interactive Jupyter .ipynb computational notebook with AST invariants.",
                inputSchema={
                    "type": "object",
                    "properties": {"topic": {"type": "string", "description": "Topic or ML pipeline domain"}},
                    "required": ["topic"],
                },
            ),
            "generate_image": MCPToolDefinition(
                name="generate_image",
                description="Generates visual SVG vector or raster images (PNG/WebP) locally without cloud dependencies.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "prompt": {"type": "string", "description": "Visual text prompt describing the image to generate."},
                        "width": {"type": "integer", "description": "Image width in pixels (default: 512).", "default": 512},
                        "height": {"type": "integer", "description": "Image height in pixels (default: 512).", "default": 512},
                        "format": {"type": "string", "enum": ["png", "svg", "webp"], "description": "Output format (default: 'png').", "default": "png"},
                        "seed": {"type": "integer", "description": "Deterministic random seed (default: 42).", "default": 42},
                    },
                    "required": ["prompt"],
                },
            ),
            "silicon_synthesize": MCPToolDefinition(
                name="silicon_synthesize",
                description="Synthesizes synthesizable Verilog/VHDL RTL, testbenches, and SDC constraints for hardware circuits.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "spec": {"type": "string", "description": "Hardware specification or description."},
                        "target_freq_mhz": {"type": "number", "description": "Target clock frequency in MHz (default: 250.0).", "default": 250.0},
                        "bit_width": {"type": "integer", "description": "Data bus bit-width (default: 8).", "default": 8},
                    },
                    "required": ["spec"],
                },
            ),
            "planetary_orbit": MCPToolDefinition(
                name="planetary_orbit",
                description="Computes exact Keplerian orbital mechanics, period, velocity, and stability for satellites.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "body": {"type": "string", "description": "Planetary body: 'earth', 'mars', 'moon', 'jupiter', 'sun'.", "default": "earth"},
                        "altitude_km": {"type": "number", "description": "Orbital altitude in km (default: 400.0).", "default": 400.0},
                        "eccentricity": {"type": "number", "description": "Orbital eccentricity in range [0.0, 1.0).", "default": 0.0},
                    },
                },
            ),
            "planetary_route": MCPToolDefinition(
                name="planetary_route",
                description="Computes great-circle geodesic navigation path, spherical surface distance, and initial bearing.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "lat1": {"type": "number", "description": "Origin latitude in degrees."},
                        "lon1": {"type": "number", "description": "Origin longitude in degrees."},
                        "lat2": {"type": "number", "description": "Destination latitude in degrees."},
                        "lon2": {"type": "number", "description": "Destination longitude in degrees."},
                        "body": {"type": "string", "description": "Planetary body name (default: 'earth').", "default": "earth"},
                    },
                    "required": ["lat1", "lon1", "lat2", "lon2"],
                },
            ),
            "harness_evolve": MCPToolDefinition(
                name="harness_evolve",
                description="Executes Harness squared recursive outer-loop agent self-evolution across execution traces.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "cycles": {"type": "integer", "description": "Number of reflection cycles to execute (default: 1).", "default": 1},
                    },
                },
            ),
            "read_code_file": MCPToolDefinition(
                name="read_code_file",
                description="Safely reads the contents of a source code file within the Saleha workspace.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Relative file path within repository, e.g. 'saleha/orchestrator.py'"},
                    },
                    "required": ["path"],
                },
            ),
            "run_pytest_suite": MCPToolDefinition(
                name="run_pytest_suite",
                description="Executes a pytest test file and returns verified exit code, stdout, and stderr.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "test_path": {"type": "string", "description": "Path to test file, e.g. 'saleha/tests/core_cognitive/test_active_inference_controller.py'"},
                    },
                    "required": ["test_path"],
                },
            ),
            "cpg_repo_slice": MCPToolDefinition(
                name="cpg_repo_slice",
                description="Extracts a cross-file causal CPG AST slice under a tight token budget without dumping whole files.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "entry_file": {"type": "string", "description": "Relative Python file path inside workspace."},
                        "target_symbol": {"type": "string", "description": "Optional function/class symbol or line number."},
                        "max_depth": {"type": "integer", "default": 2},
                    },
                    "required": ["entry_file"],
                },
            ),
            "typed_compact_trace": MCPToolDefinition(
                name="typed_compact_trace",
                description="Category-aware context compaction pinning constraints, error traces, and test failures while trimming prose.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "items": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "kind": {"type": "string", "enum": ["constraint", "error_trace", "test_failure", "command", "prose"]},
                                    "text": {"type": "string"},
                                    "source": {"type": "string"},
                                },
                                "required": ["kind", "text"],
                            },
                        },
                        "token_budget": {"type": "integer", "default": 1200},
                    },
                    "required": ["items"],
                },
            ),
            "codemender_verify_patch": MCPToolDefinition(
                name="codemender_verify_patch",
                description="Offline safe-output patch verifier: proves PoC failure before patch, zero CWE sinks, and pytest pass in an isolated mirror without mutating workspace.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "target_relpath": {"type": "string"},
                        "patched_source": {"type": "string"},
                        "poc_script": {"type": "string"},
                        "regression_tests": {"type": "array", "items": {"type": "string"}, "default": []},
                    },
                    "required": ["target_relpath", "patched_source", "poc_script"],
                },
            ),
            "rust_repo_map": MCPToolDefinition(
                name="rust_repo_map",
                description="Builds a compiled-Rust workspace symbol & import map in milliseconds.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "root_dir": {"type": "string", "default": "."},
                        "limit": {"type": "integer", "default": 40},
                    },
                },
            ),
            "verify_identity_invariant": MCPToolDefinition(
                name="verify_identity_invariant",
                description="Audits a proposed Digital DNA transition against Computational Identity Invariants (provenance, capabilities, safety, budget).",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "candidate_modules": {"type": "array", "items": {"type": "string"}},
                        "candidate_capabilities": {"type": "array", "items": {"type": "string"}},
                        "candidate_safety": {"type": "number", "default": 0.9},
                        "max_compute_units": {"type": "number", "default": 100.0},
                    },
                    "required": ["candidate_modules"],
                },
            ),
            "sleep_replay_memory": MCPToolDefinition(
                name="sleep_replay_memory",
                description="Runs MCCL offline sleep consolidation: promotes verified validation heuristics while quarantining noisy raw traces.",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "episodes": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "episode_id": {"type": "string"},
                                    "domain": {"type": "string"},
                                    "model_id": {"type": "string"},
                                    "kind": {"type": "string", "enum": ["heuristic", "raw_trace", "poison_noise"]},
                                    "rule_or_trace": {"type": "string"},
                                    "verified_passed": {"type": "boolean"},
                                    "confidence": {"type": "number"},
                                    "transfers_cross_domain": {"type": "boolean"},
                                },
                                "required": ["episode_id", "domain", "kind", "rule_or_trace", "verified_passed", "confidence"],
                            },
                        },
                    },
                    "required": ["episodes"],
                },
            ),
        }

    def _dynamic_registry_tools(self) -> Dict[str, Any]:
        """Auto-discover BaseTool plugins from `saleha.tools` (Octomind runtime bridge)."""
        try:
            from saleha.tools import tool_registry

            tool_registry.auto_discover()
            return {
                t.name: t
                for t in tool_registry.list_tools()
                if t.name not in self._tools
            }
        except Exception:
            return {}

    def server_manifest(self) -> Dict[str, Any]:
        """Return MCP Registry compatible server.json metadata."""
        dynamic_names = sorted(self._dynamic_registry_tools().keys())
        return {
            "$schema": "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
            "name": self.server_name,
            "version": self.version,
            "protocolVersion": "2024-11-05",
            "description": "Local-first proof-carrying code slicing, AST/CWE/SMT verification, and ENRI memory consolidation server.",
            "transport": ["stdio"],
            "safe_outputs": True,
            "packages": [
                {
                    "registryType": "pypi",
                    "identifier": "saleha",
                    "version": self.version,
                    "transport": {"type": "stdio"},
                    "command": "saleha",
                    "args": ["mcp", "serve"],
                }
            ],
            "tools": [t.name for t in self._tools.values()] + dynamic_names,
        }

    def export_server_json(self, output_path: Path | str = "server.json") -> Path:
        """Write MCP Registry server.json manifest deterministically."""
        target = Path(output_path)
        target.write_text(json.dumps(self.server_manifest(), indent=2) + "\n", encoding="utf-8")
        return target

    def list_tools(self) -> List[Dict[str, Any]]:
        """Returns the list of available MCP tools (static + auto-discovered Saleha tools)."""
        items = [asdict(t) for t in self._tools.values()]
        for dyn in self._dynamic_registry_tools().values():
            defn = dyn.to_mcp_definition()
            items.append({
                "name": defn["name"],
                "description": defn["description"],
                "inputSchema": defn["inputSchema"],
            })
        return items

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Executes a tool call and returns standard MCP JSON response."""
        if tool_name not in self._tools:
            dyn_tool = self._dynamic_registry_tools().get(tool_name)
            if dyn_tool is not None:
                res = dyn_tool.safe_execute(**(arguments or {}))
                return {
                    "isError": not res.success,
                    "content": [{"type": "text", "text": json.dumps(res.to_dict(), indent=2, default=str)}],
                }
            return {"isError": True, "content": [{"type": "text", "text": f"Tool '{tool_name}' not found."}]}

        if tool_name == "validate_ast_code" or tool_name == "score_code_rlif":
            code = arguments.get("code", "")
            score = neuro_symbolic_engine.score_code(code)
            return {
                "isError": False,
                "content": [
                    {
                        "type": "text",
                        "text": f"AST Valid: {score.ast_valid} | Composite Score: {score.composite_score * 100:.1f}%\n"
                                + "\n".join(f"- {n}" for n in score.feedback_notes),
                    }
                ],
            }

        if tool_name == "run_container_sandbox":
            code = arguments.get("code", "")
            res = container_runner.run_code(code)
            return {
                "isError": not res.success,
                "content": [
                    {
                        "type": "text",
                        "text": f"Sandbox ExitCode: {res.exit_code} ({res.duration_ms}ms)\nOutput:\n{res.output}\nError:\n{res.error}",
                    }
                ],
            }

        if tool_name == "synthesize_notebook":
            topic = arguments.get("topic", "Data Science Pipeline")
            doc = notebook_engine.create_notebook(topic)
            ipynb_json = notebook_engine.export_to_ipynb(doc)
            return {
                "isError": False,
                "content": [{"type": "text", "text": f"Synthesized {len(doc.cells)} cells.\nJupyter JSON:\n{ipynb_json[:400]}..."}],
            }

        if tool_name == "execute_swarm_dag":
            # The real orchestrator (saleha/orchestrator.py::SalehaOrchestrator.execute_task)
            # is a heavyweight, potentially long-running, model-calling entry
            # point with no timeout/cancellation contract suitable for a
            # synchronous MCP tool call. Rather than either block an IDE's
            # request for an unbounded time or fabricate a "100% Invariants
            # Verified" result with zero agents actually run (the previous
            # behavior of this branch), this tool honestly reports that it
            # is not wired up yet instead of inventing a result.
            goal = arguments.get("goal", "Generic Task")
            return {
                "isError": True,
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"execute_swarm_dag is not implemented as a synchronous MCP "
                            f"tool call -- the real orchestrator "
                            f"(SalehaOrchestrator.execute_task) is a long-running, "
                            f"model-calling pipeline with no bounded-time contract. "
                            f"Run 'saleha build \"{goal}\"' from the CLI instead."
                        ),
                    }
                ],
            }

        if tool_name == "generate_image":
            from saleha.core.skills.omni_tools import generate_image
            prompt = str(arguments.get("prompt", ""))
            width = int(arguments.get("width", 512))
            height = int(arguments.get("height", 512))
            fmt = str(arguments.get("format", "png"))
            seed = int(arguments.get("seed", 42))
            res_str = generate_image(prompt=prompt, width=width, height=height, format=fmt, seed=seed)
            is_err = res_str.startswith("Image generation error:")
            return {"isError": is_err, "content": [{"type": "text", "text": res_str}]}

        if tool_name == "silicon_synthesize":
            from saleha.core.skills.omni_tools import silicon_synthesize
            spec = str(arguments.get("spec", ""))
            freq = float(arguments.get("target_freq_mhz", 250.0))
            width = int(arguments.get("bit_width", 8))
            res_str = silicon_synthesize(spec=spec, target_freq_mhz=freq, bit_width=width)
            return {"isError": False, "content": [{"type": "text", "text": res_str}]}

        if tool_name == "planetary_orbit":
            from saleha.core.skills.omni_tools import planetary_orbit
            body = str(arguments.get("body", "earth"))
            alt = float(arguments.get("altitude_km", 400.0))
            ecc = float(arguments.get("eccentricity", 0.0))
            res_str = planetary_orbit(body=body, altitude_km=alt, eccentricity=ecc)
            is_err = "error:" in res_str.lower()
            return {"isError": is_err, "content": [{"type": "text", "text": res_str}]}

        if tool_name == "planetary_route":
            from saleha.core.skills.omni_tools import planetary_route
            try:
                lat1 = float(arguments.get("lat1", 0.0))
                lon1 = float(arguments.get("lon1", 0.0))
                lat2 = float(arguments.get("lat2", 0.0))
                lon2 = float(arguments.get("lon2", 0.0))
                body = str(arguments.get("body", "earth"))
                res_str = planetary_route(lat1, lon1, lat2, lon2, body=body)
                is_err = "error:" in res_str.lower()
                return {"isError": is_err, "content": [{"type": "text", "text": res_str}]}
            except Exception as exc:
                return {"isError": True, "content": [{"type": "text", "text": f"Geodesic routing error: {exc}"}]}

        if tool_name == "harness_evolve":
            from saleha.core.skills.omni_tools import harness_evolve
            cycles = int(arguments.get("cycles", 1))
            res_str = harness_evolve(cycles=cycles)
            return {"isError": False, "content": [{"type": "text", "text": res_str}]}

        if tool_name == "read_code_file":
            rel_path = arguments.get("path", "")
            target = (Path.cwd() / rel_path).resolve()
            try:
                target.relative_to(Path.cwd().resolve())
                if not target.exists() or not target.is_file():
                    return {"isError": True, "content": [{"type": "text", "text": f"File not found: {rel_path}"}]}
                text = target.read_text(encoding="utf-8", errors="replace")
                return {"isError": False, "content": [{"type": "text", "text": text}]}
            except Exception as e:
                return {"isError": True, "content": [{"type": "text", "text": f"Error reading file: {e}"}]}

        if tool_name == "run_pytest_suite":
            test_path = arguments.get("test_path", "saleha/tests/")
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", test_path, "-q"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=60,
                )
                output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
                return {
                    "isError": proc.returncode != 0,
                    "content": [
                        {
                            "type": "text",
                            "text": f"Exit Code: {proc.returncode}\n\nOutput:\n{output}",
                        }
                    ],
                }
            except Exception as e:
                return {"isError": True, "content": [{"type": "text", "text": f"Test run failed: {e}"}]}

        if tool_name == "cpg_repo_slice":
            from saleha.core.cognitive.repo_dynamic_slicer import RepoDynamicSlicer

            entry = str(arguments.get("entry_file", ""))
            sym = arguments.get("target_symbol")
            max_depth = int(arguments.get("max_depth", 2))
            slicer = RepoDynamicSlicer(root_dir=Path.cwd())
            target = (Path.cwd() / entry).resolve()
            try:
                target.relative_to(Path.cwd().resolve())
            except ValueError:
                return {"isError": True, "content": [{"type": "text", "text": "Path escapes workspace."}]}
            if not target.is_file():
                return {"isError": True, "content": [{"type": "text", "text": f"File not found: {entry}"}]}
            res = slicer.slice_repository(
                entry_file=entry,
                target_symbol_or_line=str(sym) if sym is not None else None,
                max_dfi_width=max(1, min(30, max_depth * 5)),
            )
            return {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps(res.to_dict(), indent=2) + "\n\n" + res.unified_sliced_code}],
            }

        if tool_name == "typed_compact_trace":
            from saleha.core.verification.pdr_rtv_engine import TraceItem, TypedCompactor

            raw_items = arguments.get("items") or []
            budget = int(arguments.get("token_budget", 1200))
            allowed = {"constraint", "error_trace", "test_failure", "command", "prose"}
            typed_items = [
                TraceItem(
                    kind=it["kind"] if it.get("kind") in allowed else "prose",
                    text=str(it.get("text", "")),
                    source=str(it.get("source", "")),
                )
                for it in raw_items
                if isinstance(it, dict)
            ]
            rep = TypedCompactor().compact(typed_items, token_budget=budget)
            return {
                "isError": False,
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            {
                                "estimated_tokens": rep.estimated_tokens,
                                "retained_count": rep.retained_count,
                                "dropped_count": rep.dropped_count,
                                "pinned_constraints_kept": f"{rep.pinned_constraints_kept}/{rep.pinned_constraints_total}",
                                "constraints_manifest_sha256": rep.constraints_manifest_sha256,
                                "compacted_text": rep.compacted_text,
                            },
                            indent=2,
                        ),
                    }
                ],
            }

        if tool_name == "codemender_verify_patch":
            from dataclasses import asdict

            from saleha.core.verification.local_codemender import LocalCodeMender

            mender = LocalCodeMender(workspace_root=Path.cwd())
            receipt = mender.mend_and_prove(
                target_relpath=str(arguments.get("target_relpath", "")),
                patched_source=str(arguments.get("patched_source", "")),
                poc_script=str(arguments.get("poc_script", "")),
                regression_tests=list(arguments.get("regression_tests") or []),
                apply_to_workspace=False,  # Safe-output contract: never mutate workspace directly over MCP.
            )
            return {
                "isError": not receipt.success,
                "content": [{"type": "text", "text": json.dumps(asdict(receipt), indent=2)}],
            }

        if tool_name == "rust_repo_map":
            from saleha.core.platform.intent_kernel import index_workspace_symbols

            rel_root = str(arguments.get("root_dir", "."))
            limit = max(1, int(arguments.get("limit", 40)))
            target = (Path.cwd() / rel_root).resolve()
            try:
                target.relative_to(Path.cwd().resolve())
            except ValueError:
                return {"isError": True, "content": [{"type": "text", "text": "Path escapes workspace."}]}
            res = index_workspace_symbols(str(target))
            if not res.get("ok"):
                return {"isError": True, "content": [{"type": "text", "text": json.dumps(res, indent=2)}]}
            summary = {
                "files_indexed": res.get("files_indexed", 0),
                "total_defs": res.get("total_defs", 0),
                "total_classes": res.get("total_classes", 0),
                "elapsed_us": res.get("elapsed_us", 0),
                "entries": list(res.get("entries") or [])[:limit],
            }
            return {"isError": False, "content": [{"type": "text", "text": json.dumps(summary, indent=2)}]}

        if tool_name == "verify_identity_invariant":
            from dataclasses import asdict as _dc_asdict

            from saleha.core.enri.digital_dna import ENRIGenome
            from saleha.core.enri.enri_simulator import default_enri_genome
            from saleha.core.enri.timescale_identity import ComputationalIdentityChecker

            baseline = default_enri_genome()
            cand_mods = tuple(str(m) for m in (arguments.get("candidate_modules") or []))
            if not cand_mods:
                return {"isError": True, "content": [{"type": "text", "text": "candidate_modules must be non-empty"}]}
            cand_caps = tuple(
                str(c) for c in (arguments.get("candidate_capabilities") or baseline.capabilities)
            )
            cand_safety = float(arguments.get("candidate_safety", 0.9))
            cand_budget = float(arguments.get("max_compute_units", 100.0))
            candidate = ENRIGenome(
                modules=cand_mods,
                connections=baseline.connections,
                parameters=dict(baseline.parameters),
                capabilities=cand_caps,
                resource_limits={"max_compute_units": cand_budget},
                parent_hash=baseline.version_hash,
            )
            report = ComputationalIdentityChecker().audit_transition(
                baseline=baseline,
                candidate=candidate,
                candidate_safety=cand_safety,
            )
            return {
                "isError": not report.preserved,
                "content": [{"type": "text", "text": json.dumps(_dc_asdict(report), indent=2)}],
            }

        if tool_name == "sleep_replay_memory":
            from dataclasses import asdict as _dc_asdict

            from saleha.core.memory.sleep_replay import ReplayEpisode, SleepReplayConsolidator

            raw_eps = arguments.get("episodes") or []
            allowed_kinds = {"heuristic", "raw_trace", "poison_noise"}
            episodes = [
                ReplayEpisode(
                    episode_id=str(ep.get("episode_id", "")),
                    domain=str(ep.get("domain", "general")),
                    model_id=str(ep.get("model_id", "local")),
                    kind=ep["kind"] if ep.get("kind") in allowed_kinds else "raw_trace",
                    rule_or_trace=str(ep.get("rule_or_trace", "")),
                    verified_passed=bool(ep.get("verified_passed", False)),
                    confidence=float(ep.get("confidence", 0.0)),
                    transfers_cross_domain=bool(ep.get("transfers_cross_domain", False)),
                )
                for ep in raw_eps
                if isinstance(ep, dict)
            ]
            rep = SleepReplayConsolidator().consolidate(episodes)
            return {
                "isError": False,
                "content": [{"type": "text", "text": json.dumps(_dc_asdict(rep), indent=2)}],
            }

        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Tool '{tool_name}' has no implementation."}],
        }

    def handle_jsonrpc_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        """Handles a standard JSON-RPC 2.0 protocol request."""
        req_id = req.get("id", 1)
        method = req.get("method", "")
        params = req.get("params", {})

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                    "capabilities": {"tools": {}},
                    "serverInfo": {
                        "name": self.server_name,
                        "version": self.version,
                    },
                },
            }

        if method == "notifications/initialized":
            return {}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools()}}

        if method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments", {})
            result = self.call_tool(name, args)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method '{method}' not supported."},
        }


saleha_mcp_server = SalehaMCPServer()


def main() -> int:
    """Run standard stdio MCP JSON-RPC loop for Gemini, Claude, and IDE clients."""
    server = SalehaMCPServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            res = server.handle_jsonrpc_request(req)
            if res:
                sys.stdout.write(json.dumps(res) + "\n")
                sys.stdout.flush()
        except Exception as e:
            err_res = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {e}"},
            }
            sys.stdout.write(json.dumps(err_res) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
