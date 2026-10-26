"""SalehaMCPServer: Universal JSON-RPC 2.0 Model Context Protocol (MCP) Server for IDE Integrations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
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
        }

    def list_tools(self) -> List[Dict[str, Any]]:
        """Returns the list of available MCP tools in standard format."""
        return [asdict(t) for t in self._tools.values()]

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Executes a tool call and returns standard MCP JSON response."""
        if tool_name not in self._tools:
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

        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Tool '{tool_name}' has no implementation."}],
        }

    def handle_jsonrpc_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        """Handles a standard JSON-RPC 2.0 protocol request."""
        req_id = req.get("id", 1)
        method = req.get("method", "")
        params = req.get("params", {})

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
