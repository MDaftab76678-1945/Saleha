"""
Saleha Core: Dual MCP (Model Context Protocol) Engine

Provides a standard MCP Server (JSON-RPC 2.0 over stdio/HTTP) exposing Saleha's
swarm delivery, DAG task execution, AST security scanning, sandboxing, and vector memory,
as well as an MCP Client to consume tools from external MCP servers.
"""

import json
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from saleha import __version__
from saleha.core.harness.sandbox_runner import SandboxRunner
from saleha.core.memory.memory_store import memory_store
from saleha.core.swarm.team_orchestrator import TeamOrchestrator
from saleha.core.verification.security_scanner import ASTSecurityScanner
from saleha.core.workflow.dag_engine import TaskDAG


@dataclass
class MCPToolDefinition:
    name: str
    description: str
    inputSchema: Dict[str, Any]
    handler: Callable[[Dict[str, Any]], Dict[str, Any]]


class MCPServer:
    """Standard Model Context Protocol Server (JSON-RPC 2.0)."""

    def __init__(self, server_name: str = "saleha-ai-server"):
        self.server_name = server_name
        self.server_version = __version__
        self.tools: Dict[str, MCPToolDefinition] = {}
        self._register_builtin_tools()

    def _register_builtin_tools(self):
        # 1. Team Swarm Delivery
        self.register_tool(
            name="saleha_team_swarm",
            description="Run full 5-stage autonomous multi-agent swarm delivery (PM -> Architect -> SDE -> Security -> QA).",
            inputSchema={
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "description": "High-level software goal or feature request"},
                    "debate": {"type": "boolean", "description": "Enable multi-agent deliberation debate"}
                },
                "required": ["goal"]
            },
            handler=self._handle_team_swarm
        )

        # 2. Parallel DAG Execution
        self.register_tool(
            name="saleha_dag_execute",
            description="Execute complex engineering goals using a parallel Directed Acyclic Graph (DAG) of agents.",
            inputSchema={
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "description": "Goal to decompose and execute in DAG"}
                },
                "required": ["goal"]
            },
            handler=self._handle_dag_execute
        )

        # 3. Deep AST Security SAST Scanner
        self.register_tool(
            name="saleha_sast_scan",
            description="Scan codebase or file for SQL injection, hardcoded secrets, unsafe execution, and weak crypto.",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File or directory path to audit (default '.')", "default": "."},
                    "severity": {"type": "string", "enum": ["high", "medium", "low", "all"], "default": "all"}
                }
            },
            handler=self._handle_sast_scan
        )

        # 4. Isolated VirtualEnv Sandbox Execution
        self.register_tool(
            name="saleha_sandbox_run",
            description="Safely execute Python code inside an isolated ephemeral sandbox environment.",
            inputSchema={
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python source code to execute"},
                    "dependencies": {"type": "array", "items": {"type": "string"}, "description": "List of packages to install"}
                },
                "required": ["code"]
            },
            handler=self._handle_sandbox_run
        )

        # 5. Semantic Vector Memory Recall
        self.register_tool(
            name="saleha_memory_recall",
            description="Search verified architecture patterns and solutions in long-term memory via vector semantics.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Conceptual search query"}
                },
                "required": ["query"]
            },
            handler=self._handle_memory_recall
        )

        # 6. Local Omni-Domain Image Generation
        self.register_tool(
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
                "required": ["prompt"]
            },
            handler=self._handle_generate_image
        )

        # 7. Silicon EDA Circuit Synthesis
        self.register_tool(
            name="silicon_synthesize",
            description="Synthesizes synthesizable Verilog/VHDL RTL, testbenches, and SDC constraints for hardware circuits.",
            inputSchema={
                "type": "object",
                "properties": {
                    "spec": {"type": "string", "description": "Hardware specification or description."},
                    "target_freq_mhz": {"type": "number", "description": "Target clock frequency in MHz (default: 250.0).", "default": 250.0},
                    "bit_width": {"type": "integer", "description": "Data bus bit-width (default: 8).", "default": 8},
                },
                "required": ["spec"]
            },
            handler=self._handle_silicon_synthesize
        )

        # 8. Keplerian Planetary Orbital Telemetry
        self.register_tool(
            name="planetary_orbit",
            description="Computes exact Keplerian orbital mechanics, period, velocity, and stability for satellites.",
            inputSchema={
                "type": "object",
                "properties": {
                    "body": {"type": "string", "description": "Planetary body: 'earth', 'mars', 'moon', 'jupiter', 'sun'.", "default": "earth"},
                    "altitude_km": {"type": "number", "description": "Orbital altitude in km (default: 400.0).", "default": 400.0},
                    "eccentricity": {"type": "number", "description": "Orbital eccentricity in range [0.0, 1.0).", "default": 0.0},
                }
            },
            handler=self._handle_planetary_orbit
        )

        # 9. Great-Circle Planetary Navigation Routing
        self.register_tool(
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
                "required": ["lat1", "lon1", "lat2", "lon2"]
            },
            handler=self._handle_planetary_route
        )

        # 10. Harness Squared Recursive Agent Self-Evolution
        self.register_tool(
            name="harness_evolve",
            description="Executes Harness squared recursive outer-loop agent self-evolution across execution traces.",
            inputSchema={
                "type": "object",
                "properties": {
                    "cycles": {"type": "integer", "description": "Number of reflection cycles to execute (default: 1).", "default": 1}
                }
            },
            handler=self._handle_harness_evolve
        )

    def register_tool(self, name: str, description: str, inputSchema: Dict[str, Any], handler: Callable):
        self.tools[name] = MCPToolDefinition(name=name, description=description, inputSchema=inputSchema, handler=handler)

    def list_tools(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "inputSchema": t.inputSchema
            }
            for t in self.tools.values()
        ]

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        if name not in self.tools:
            return {"isError": True, "content": [{"type": "text", "text": f"Tool '{name}' not found."}]}
        try:
            res = self.tools[name].handler(arguments)
            return {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]}
        except Exception as e:
            # Real bug found auditing this module: catching only
            # (TypeError, ValueError, KeyError) let an AttributeError from a
            # handler (confirmed by direct probe) propagate all the way out
            # of call_tool and crash the whole MCP server process -- an
            # isolated tool call failing must not take down the long-running
            # server an IDE has a live connection to.
            return {"isError": True, "content": [{"type": "text", "text": f"Tool execution failed: {str(e)}"}]}

    def handle_json_rpc(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Handles incoming JSON-RPC 2.0 MCP request."""
        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params", {})

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": self.server_name, "version": self.server_version},
                    "capabilities": {"tools": {}}
                }
            }

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.list_tools()}
            }

        if method == "tools/call":
            tool_name = params.get("name")
            tool_args = params.get("arguments", {})
            result = self.call_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": result
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method '{method}' not found."}
        }

    # Tool Handlers
    def _handle_team_swarm(self, args: Dict[str, Any]) -> Dict[str, Any]:
        goal = args.get("goal", "")
        debate = args.get("debate", False)
        res = TeamOrchestrator().run_team_workflow(goal=goal, debate=debate)
        return {
            "success": res.success,
            "goal": res.goal,
            "stages_completed": res.stages_completed,
            "solution_code": res.code,
            "test_code": res.test_code,
            "security_report": res.security_report
        }

    def _handle_dag_execute(self, args: Dict[str, Any]) -> Dict[str, Any]:
        goal = args.get("goal", "")
        dag = TaskDAG.build_default_dag_for_goal(goal=goal)
        res = dag.execute_parallel(max_workers=4)
        return {
            "success": res.success,
            "goal": res.goal,
            "total_tasks": res.total_tasks,
            "completed_tasks": res.completed_tasks,
            "total_time": res.total_time,
            "mermaid_graph": res.mermaid_graph
        }

    def _handle_sast_scan(self, args: Dict[str, Any]) -> Dict[str, Any]:
        path = args.get("path", ".")
        scanner = ASTSecurityScanner()
        report = scanner.scan_directory(path)
        return {
            "total_files": report.total_files_scanned,
            "total_vulnerabilities": report.total_vulnerabilities,
            "high": report.high_count,
            "medium": report.medium_count,
            "low": report.low_count,
            "vulnerabilities": [
                {
                    "rule_id": v.rule_id,
                    "severity": v.severity,
                    "file": v.file_path,
                    "line": v.line_number,
                    "description": v.description,
                    "remediation": v.remediation
                }
                for v in report.vulnerabilities
            ]
        }

    def _handle_sandbox_run(self, args: Dict[str, Any]) -> Dict[str, Any]:
        code = args.get("code", "")
        deps = args.get("dependencies", [])
        runner = SandboxRunner()
        res = runner.run_in_sandbox(code, dependencies=deps)
        return {
            "success": res.success,
            "output": res.output,
            "error": res.error,
            "exit_code": res.exit_code,
            "execution_time": res.execution_time
        }

    def _handle_memory_recall(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = args.get("query", "")
        results = memory_store.semantic_search(query, top_k=3)
        return {
            "query": query,
            "results": [
                {
                    "id": entry.id,
                    "goal": entry.goal,
                    "score": score,
                    "code_preview": entry.code[:150],
                    "tags": entry.tags
                }
                for entry, score in results
            ]
        }

    def _handle_generate_image(self, args: Dict[str, Any]) -> Dict[str, Any]:
        from saleha.core.skills.omni_tools import generate_image
        prompt = str(args.get("prompt", ""))
        width = int(args.get("width", 512))
        height = int(args.get("height", 512))
        fmt = str(args.get("format", "png"))
        seed = int(args.get("seed", 42))
        out = generate_image(prompt=prompt, width=width, height=height, format=fmt, seed=seed)
        return {"result": out}

    def _handle_silicon_synthesize(self, args: Dict[str, Any]) -> Dict[str, Any]:
        from saleha.core.skills.omni_tools import silicon_synthesize
        spec = str(args.get("spec", ""))
        freq = float(args.get("target_freq_mhz", 250.0))
        width = int(args.get("bit_width", 8))
        out = silicon_synthesize(spec=spec, target_freq_mhz=freq, bit_width=width)
        return {"result": out}

    def _handle_planetary_orbit(self, args: Dict[str, Any]) -> Dict[str, Any]:
        from saleha.core.skills.omni_tools import planetary_orbit
        body = str(args.get("body", "earth"))
        alt = float(args.get("altitude_km", 400.0))
        ecc = float(args.get("eccentricity", 0.0))
        out = planetary_orbit(body=body, altitude_km=alt, eccentricity=ecc)
        return {"result": out}

    def _handle_planetary_route(self, args: Dict[str, Any]) -> Dict[str, Any]:
        from saleha.core.skills.omni_tools import planetary_route
        lat1 = float(args.get("lat1", 0.0))
        lon1 = float(args.get("lon1", 0.0))
        lat2 = float(args.get("lat2", 0.0))
        lon2 = float(args.get("lon2", 0.0))
        body = str(args.get("body", "earth"))
        out = planetary_route(lat1, lon1, lat2, lon2, body=body)
        return {"result": out}

    def _handle_harness_evolve(self, args: Dict[str, Any]) -> Dict[str, Any]:
        from saleha.core.skills.omni_tools import harness_evolve
        cycles = int(args.get("cycles", 1))
        out = harness_evolve(cycles=cycles)
        return {"result": out}

    def run_stdio_loop(self):
        """Runs the standard MCP JSON-RPC loop over standard input/output."""
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                if req.get("id") is None:
                    # A notification (e.g. notifications/initialized): no reply.
                    try:
                        self.handle_json_rpc(req)
                    except Exception:
                        pass
                    continue
                resp = self.handle_json_rpc(req)
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            except Exception as e:
                # call_tool already narrows most tool failures to a clean
                # isError response; this outer catch is the last line of
                # defense against a malformed request line or an
                # unanticipated crash reaching handle_json_rpc itself,
                # which must not kill the whole stdio loop the IDE is
                # depending on for every future request in the session.
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {str(e)}"}
                }
                sys.stdout.write(json.dumps(err_resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()


class MCPClient:
    """Client for invoking external MCP servers via JSON-RPC over stdio."""

    def __init__(self, command: List[str]):
        self.command = command

    def execute_rpc(self, method: str, params: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {}
        }
        try:
            proc = subprocess.run(
                self.command,
                input=json.dumps(req) + "\n",
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15
            )
            if proc.returncode == 0 and proc.stdout:
                return json.loads(proc.stdout.strip())
        except Exception:
            return None
        return None


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point: `python -m saleha.core.platform.mcp_engine serve`."""
    args = list(argv if argv is not None else sys.argv[1:])
    if not args or args[0] != "serve":
        print("usage: python -m saleha.core.platform.mcp_engine serve", file=sys.stderr)
        return 2
    MCPServer().run_stdio_loop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

