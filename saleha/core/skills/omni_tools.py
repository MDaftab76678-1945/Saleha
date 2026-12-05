"""
Saleha Core: Omni-Domain Toolset (2026 Frontier Standard)

Provides dynamic tool definitions for:
- Local SVG and raster image generation (generate_image)
- Silicon hardware EDA architecture synthesis (silicon_synthesize)
- Keplerian astrodynamics and planetary mechanics (planetary_orbit, planetary_route)
- Harness² recursive agent self-evolution (harness_evolve)
"""

from __future__ import annotations

import json
from typing import Any, Dict


def generate_image(
    prompt: str,
    width: int = 512,
    height: int = 512,
    format: str = "png",
    seed: int = 42,
) -> str:
    """Generate visual SVG vector or raster images (PNG/WebP) locally."""
    from saleha.core.vision.image_generator import image_generator

    res = image_generator.generate(
        prompt=prompt,
        width=width,
        height=height,
        format=format,
        seed=seed,
    )
    if res.success:
        return (
            f"Image generated successfully at {res.output_path} "
            f"({res.width}x{res.height}, format: {res.format}, {res.bytes_written} bytes)."
        )
    return f"Image generation error: {res.error}"


def silicon_synthesize(
    spec: str,
    target_freq_mhz: float = 250.0,
    bit_width: int = 8,
) -> str:
    """Synthesize synthesizable Verilog RTL, testbench, and SDC timing constraints."""
    from saleha.core.research.silicon_circuit_orchestrator import SiliconCircuitOrchestrator

    orch = SiliconCircuitOrchestrator()
    enriched_spec = f"{spec} {bit_width}-bit target frequency {target_freq_mhz} MHz"
    des = orch.synthesize_hardware_circuit(spec_goal=enriched_spec)
    rtl_len = len(des.verilog_rtl)
    tb_len = len(des.testbench_sv)
    return (
        f"Silicon circuit '{des.module_name}' synthesized successfully "
        f"({des.data_width}-bit, {des.sdc_target_freq_mhz} MHz target, class: {des.circuit_class}). "
        f"Generated {rtl_len} chars RTL and {tb_len} chars testbench."
    )


def planetary_orbit(
    body: str = "earth",
    altitude_km: float = 400.0,
    eccentricity: float = 0.0,
) -> str:
    """Compute exact Keplerian orbital mechanics and trajectory stability."""
    from saleha.core.research.planetary_engine import planetary_engine

    try:
        orbit = planetary_engine.compute_keplerian_orbit(
            body_name=body,
            altitude_km=altitude_km,
            eccentricity=eccentricity,
        )
        status_str = "STABLE CLOSED ORBIT" if orbit.is_stable else "DECAYING / UNSTABLE"
        notes_str = f" Notes: {'; '.join(orbit.notes)}" if orbit.notes else ""
        return (
            f"Planetary orbit solution for {orbit.body}: altitude {orbit.altitude_km} km, "
            f"semi-major axis {orbit.semi_major_axis_km} km, eccentricity {orbit.eccentricity:.4f}, "
            f"period {orbit.period_minutes:.2f} min ({orbit.period_minutes / 60.0:.2f} hrs), "
            f"orbital velocity {orbit.velocity_km_s:.3f} km/s, escape velocity {orbit.escape_velocity_km_s:.3f} km/s. "
            f"Status: {status_str}.{notes_str}"
        )
    except Exception as exc:
        return f"Planetary orbit calculation error: {exc}"


def planetary_route(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    body: str = "earth",
) -> str:
    """Compute great-circle geodesic navigation path between two coordinates."""
    from saleha.core.research.planetary_engine import planetary_engine

    try:
        route = planetary_engine.compute_great_circle_route(lat1, lon1, lat2, lon2, body_name=body)
        return (
            f"Great-circle route on {route.body}: from ({lat1}, {lon1}) to ({lat2}, {lon2}) "
            f"has surface distance of {route.surface_distance_km:,.2f} km "
            f"with initial bearing of {route.initial_bearing_deg:.2f} degrees."
        )
    except Exception as exc:
        return f"Geodesic routing error: {exc}"


def harness_evolve(cycles: int = 1) -> str:
    """Execute Harness² recursive outer-loop agent reflection and self-evolution."""
    from saleha.core.loop.harness_squared_engine import harness_squared_engine

    results = []
    for c in range(1, max(1, cycles) + 1):
        res = harness_squared_engine.reflect_and_evolve_outer_loop()
        accepted_str = "ACCEPTED" if res.evolution_accepted else "STABLE (NO DELTA)"
        results.append(
            f"Cycle {c}: Gen {res.previous_generation} -> Gen {res.new_generation}, "
            f"Mutations: {len(res.mutations_applied)}, Skills Distilled: {res.skills_distilled}, "
            f"Pass Rate: {res.benchmark_pass_rate_before * 100:.1f}% -> {res.benchmark_pass_rate_after * 100:.1f}%, "
            f"Status: {accepted_str}"
        )
    return "\n".join(results)


def lst_query_refactor(code: str, query: str = "function_definition") -> str:
    """Parse code into Lossless Semantic Tree (LST) and query structural elements with comments preserved."""
    try:
        from saleha.core.cognitive.lossless_semantic_tree import LSTParser
        tree = LSTParser.parse(code)
        if "@" in query or "(" in query:
            results = tree.query(query)
        else:
            q_norm = "function_definition" if query in ("FunctionDef", "def", "function") else query
            results = tree.find_by_type(q_norm)
        total_nodes = len(tree._node_registry)
        return (
            f"LST Parse Success: {len(tree.root.children)} top-level nodes, {total_nodes} total nodes with whitespace/comments preserved. "
            f"Structural query '{query}' matched {len(results)} nodes."
        )
    except Exception as exc:
        return f"LST Parse Error: {exc}"


def scg_graph_analyze(code: str) -> str:
    """Construct 3-way hybrid Syntax Code Graph (AST + CFG Next-Token + Data-flow def-use) from code."""
    try:
        from saleha.core.cognitive.syntax_code_graph import SCGParser
        graph = SCGParser.build_graph(code)
        tensor_data = graph.to_tensor_data()
        edge_types: Dict[str, int] = {}
        for e in graph.edges:
            edge_types[e.edge_type] = edge_types.get(e.edge_type, 0) + 1
        return (
            f"Syntax Code Graph built: {graph.num_nodes} nodes, {graph.num_edges} edges ({edge_types}). "
            f"Feature dim: {tensor_data['feature_dim']}."
        )
    except Exception as exc:
        return f"SCG Analysis Error: {exc}"


def smt_verify_bounds(indices: str, array_len: int, lower_bound: int = 0) -> str:
    """Verify array access safety with continuous soft-hinge SMT loss function."""
    try:
        import json

        from saleha.core.verification.differentiable_smt_verifier import PurePythonSMTSimulator
        verifier = PurePythonSMTSimulator()
        if isinstance(indices, str):
            try:
                idx_list = json.loads(indices)
            except Exception:
                idx_list = [float(x.strip()) for x in indices.split(",") if x.strip()]
        else:
            idx_list = list(indices)
        min_idx = min(idx_list) if idx_list else 0.0
        max_idx = max(idx_list) if idx_list else 0.0
        res = verifier.verify_bounds([(min_idx, max_idx)], [float(array_len)])
        status = "COMPLIANT (Safe)" if res.is_compliant else f"VIOLATION (Penalty: {res.total_penalty:.4f})"
        return (
            f"SMT Continuous Bounds Check: {status}, penalty: {res.total_penalty:.4f}. "
            f"Diagnostics: {'; '.join(res.diagnostics) if res.diagnostics else 'None'}"
        )
    except Exception as exc:
        return f"SMT Verification Error: {exc}"


def tda_code_topology(points_csv: str) -> str:
    """Compute persistent topological features and Betti numbers (beta_0, beta_1) of latent code manifold."""
    try:
        import json

        from saleha.core.research.topological_persistence_kernel import (
            PurePythonTopologicalSimulator,
        )
        try:
            pts = json.loads(points_csv)
        except Exception:
            pts = [[float(v) for v in row.split(",") if v.strip()] for row in points_csv.strip().split("\n") if row.strip()]
        sim = PurePythonTopologicalSimulator()
        sig = sim.extract_topological_signature(pts)
        return (
            f"TDA Persistent Homology: {len(pts)} points analyzed. "
            f"Betti numbers: beta_0={sig.betti_0_count} (components), beta_1={sig.betti_1_cycles} (cycles), "
            f"entropy={sig.topological_entropy:.4f}."
        )
    except Exception as exc:
        return f"TDA Topology Error: {exc}"


def minkowski_trajectory(initial_coords: str, target_coords: str, steps: int = 5) -> str:
    """Compute relativistic Lorentz Hyperboloid geodesic trajectory between code state coordinates."""
    try:
        import json

        from saleha.core.research.minkowski_spacetime_evolution import PurePythonLorentzSimulator
        sim = PurePythonLorentzSimulator()
        try:
            p1 = json.loads(initial_coords)
            p2 = json.loads(target_coords)
        except Exception:
            p1 = [float(x) for x in initial_coords.split(",") if x.strip()]
            p2 = [float(x) for x in target_coords.split(",") if x.strip()]
        u = p1 if len(p1) > 3 else sim.project_to_hyperboloid(p1)
        v = p2 if len(p2) > 3 else sim.project_to_hyperboloid(p2)
        inner = sim.minkowski_inner_product(u, v)
        dist = sim.geodesic_distance(u, v)
        interval_type = "Time-like" if inner < 0 else "Space-like"
        return (
            f"Minkowski Spacetime Trajectory: Geodesic distance {dist:.4f}. "
            f"Lorentz interval (inner product) = {inner:.4f} ({interval_type})."
        )
    except Exception as exc:
        return f"Minkowski Trajectory Error: {exc}"


def repo_map(root_dir: str = ".", goal: str = "", max_chars: int = 2400) -> str:
    """Generates a compressed, goal-ranked repository dependency map."""
    try:
        from saleha.tools.repo_mapper import build_repo_map

        res = build_repo_map(root_dir=root_dir, goal=goal, max_chars=int(max_chars))
        return json.dumps({
            "files_count": res.get("files_count", 0),
            "ranked_files": res.get("ranked_files", []),
            "rendered_map": res.get("rendered_map", ""),
        })
    except Exception as exc:
        return json.dumps({"error": str(exc)})


def repo_graph_importers(target: str, root_dir: str = ".") -> str:
    """Finds static cross-file importers of a module or file using RepoGraph."""
    try:
        from saleha.core.graph.repo_graph import RepoGraph, graphify_available

        if not graphify_available():
            return json.dumps({"error": "graphifyy package is not installed"})
        graph = RepoGraph(root_dir)
        graph.load_or_build()
        importers = graph.importers_of(target)
        return json.dumps({"target": target, "importers": importers, "count": len(importers)})
    except Exception as exc:
        return json.dumps({"target": target, "error": str(exc)})


OMNI_TOOLS = (
    "generate_image",
    "silicon_synthesize",
    "planetary_orbit",
    "planetary_route",
    "harness_evolve",
    "lst_query_refactor",
    "scg_graph_analyze",
    "smt_verify_bounds",
    "tda_code_topology",
    "minkowski_trajectory",
    "repo_map",
    "repo_graph_importers",
)


def register_omni_tools(registry: Any) -> None:
    """Registers Omni-Domain tools into Saleha's central ToolRegistry."""
    from saleha.core.skills.tool_calling import ToolDefinition, ToolParameter

    registry.register(ToolDefinition(
        name="generate_image",
        description="Generates visual SVG vector or raster images (PNG/WebP) locally without cloud dependencies.",
        parameters=[
            ToolParameter("prompt", "string", "Visual text prompt describing the image to generate.", required=True),
            ToolParameter("width", "integer", "Image width in pixels (default: 512).", required=False, default=512),
            ToolParameter("height", "integer", "Image height in pixels (default: 512).", required=False, default=512),
            ToolParameter("format", "string", "Output format: 'png', 'svg', or 'webp' (default: 'png').", required=False, default="png"),
            ToolParameter("seed", "integer", "Deterministic random seed for consistent palette.", required=False, default=42),
        ],
        handler=lambda prompt, width=512, height=512, format="png", seed=42: generate_image(prompt, width, height, format, seed),
    ))

    registry.register(ToolDefinition(
        name="silicon_synthesize",
        description="Synthesizes synthesizable Verilog/VHDL RTL, testbenches, and SDC constraints for hardware circuits.",
        parameters=[
            ToolParameter("spec", "string", "Hardware spec description (e.g. '16-bit counter' or 'UART transmitter').", required=True),
            ToolParameter("target_freq_mhz", "number", "Target clock frequency in MHz (default: 250.0).", required=False, default=250.0),
            ToolParameter("bit_width", "integer", "Data bus bit-width (default: 8).", required=False, default=8),
        ],
        handler=lambda spec, target_freq_mhz=250.0, bit_width=8: silicon_synthesize(spec, target_freq_mhz, bit_width),
    ))

    registry.register(ToolDefinition(
        name="planetary_orbit",
        description="Computes exact Keplerian orbital mechanics, period, velocity, and stability for satellites.",
        parameters=[
            ToolParameter("body", "string", "Planetary body: 'earth', 'mars', 'moon', 'jupiter', 'sun'.", required=False, default="earth"),
            ToolParameter("altitude_km", "number", "Orbital altitude in km (default: 400.0).", required=False, default=400.0),
            ToolParameter("eccentricity", "number", "Orbital eccentricity in range [0.0, 1.0).", required=False, default=0.0),
        ],
        handler=lambda body="earth", altitude_km=400.0, eccentricity=0.0: planetary_orbit(body, altitude_km, eccentricity),
    ))

    registry.register(ToolDefinition(
        name="planetary_route",
        description="Computes great-circle geodesic navigation path, spherical surface distance, and initial bearing.",
        parameters=[
            ToolParameter("lat1", "number", "Origin latitude in degrees.", required=True),
            ToolParameter("lon1", "number", "Origin longitude in degrees.", required=True),
            ToolParameter("lat2", "number", "Destination latitude in degrees.", required=True),
            ToolParameter("lon2", "number", "Destination longitude in degrees.", required=True),
            ToolParameter("body", "string", "Planetary body name (default: 'earth').", required=False, default="earth"),
        ],
        handler=lambda lat1, lon1, lat2, lon2, body="earth": planetary_route(lat1, lon1, lat2, lon2, body),
    ))

    registry.register(ToolDefinition(
        name="harness_evolve",
        description="Executes Harness² recursive outer-loop agent self-evolution across execution traces.",
        parameters=[
            ToolParameter("cycles", "integer", "Number of reflection cycles to execute (default: 1).", required=False, default=1),
        ],
        handler=lambda cycles=1: harness_evolve(cycles),
    ))

    registry.register(ToolDefinition(
        name="lst_query_refactor",
        description="Parses code into a Lossless Semantic Tree (LST) and queries structural entities while preserving all comments and indentation.",
        parameters=[
            ToolParameter("code", "string", "Python source code to parse losslessly.", required=True),
            ToolParameter("query", "string", "Node query selector (e.g. 'FunctionDef', 'ClassDef', 'Call', 'Import', or 'all').", required=False, default="FunctionDef"),
        ],
        handler=lambda code, query="FunctionDef": lst_query_refactor(code, query),
    ))

    registry.register(ToolDefinition(
        name="scg_graph_analyze",
        description="Builds a 3-way hybrid Syntax Code Graph (AST hierarchy + CFG Next-Token + Data-flow def-use chains) with PyTorch tensor export.",
        parameters=[
            ToolParameter("code", "string", "Source code to analyze into hybrid graph.", required=True),
        ],
        handler=lambda code: scg_graph_analyze(code),
    ))

    registry.register(ToolDefinition(
        name="smt_verify_bounds",
        description="Verifies array access safety and computes continuous soft-hinge SMT loss with gradient penalties.",
        parameters=[
            ToolParameter("indices", "string", "JSON array or comma-separated list of index values to verify (e.g. '[0, 2, 4]').", required=True),
            ToolParameter("array_len", "integer", "Length of the target array/buffer.", required=True),
            ToolParameter("lower_bound", "integer", "Minimum legal index (default: 0).", required=False, default=0),
        ],
        handler=lambda indices, array_len, lower_bound=0: smt_verify_bounds(indices, array_len, lower_bound),
    ))

    registry.register(ToolDefinition(
        name="tda_code_topology",
        description="Computes topological persistence diagrams, Vietoris-Rips filtration, and Betti numbers (beta_0, beta_1) of code vectors.",
        parameters=[
            ToolParameter("points_csv", "string", "JSON 2D array or CSV string of latent points.", required=True),
        ],
        handler=lambda points_csv: tda_code_topology(points_csv),
    ))

    registry.register(ToolDefinition(
        name="minkowski_trajectory",
        description="Computes relativistic Lorentz Hyperboloid geodesic trajectory and Minkowski interval between code states.",
        parameters=[
            ToolParameter("initial_coords", "string", "Initial coordinates as JSON list or comma-separated string.", required=True),
            ToolParameter("target_coords", "string", "Target coordinates as JSON list or comma-separated string.", required=True),
            ToolParameter("steps", "integer", "Number of geodesic waypoints (default: 5).", required=False, default=5),
        ],
        handler=lambda initial_coords, target_coords, steps=5: minkowski_trajectory(initial_coords, target_coords, steps),
    ))

    registry.register(ToolDefinition(
        name="repo_map",
        description="Builds a compressed, goal-ranked repository dependency map across workspace symbols and imports.",
        parameters=[
            ToolParameter("root_dir", "string", "Workspace root directory (default: '.').", required=False, default="."),
            ToolParameter("goal", "string", "Optional task or query for relevance ranking.", required=False, default=""),
            ToolParameter("max_chars", "integer", "Maximum character budget for rendered map (default: 2400).", required=False, default=2400),
        ],
        handler=lambda root_dir=".", goal="", max_chars=2400: repo_map(root_dir, goal, max_chars),
    ))

    registry.register(ToolDefinition(
        name="repo_graph_importers",
        description="Finds cross-file static importers of a target file or module via the 37-language tree-sitter RepoGraph.",
        parameters=[
            ToolParameter("target", "string", "Target file path or module name (e.g. 'saleha/core/loop/agentic_loop.py').", required=True),
            ToolParameter("root_dir", "string", "Workspace root directory (default: '.').", required=False, default="."),
        ],
        handler=lambda target, root_dir=".": repo_graph_importers(target, root_dir),
    ))


__all__ = [
    "OMNI_TOOLS",
    "generate_image",
    "harness_evolve",
    "lst_query_refactor",
    "minkowski_trajectory",
    "planetary_orbit",
    "planetary_route",
    "register_omni_tools",
    "repo_graph_importers",
    "repo_map",
    "scg_graph_analyze",
    "silicon_synthesize",
    "smt_verify_bounds",
    "tda_code_topology",
]
