"""Lazy-loaded registry wiring all saleha/core/research engines into ENRI."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ResearchEngineSpec:
    """Metadata and lazy import target for a Saleha research engine."""

    key: str
    domain: str
    module_path: str
    class_name: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class ResearchProbeResult:
    """Physical import-probe result for a registered research engine."""

    key: str
    domain: str
    class_name: str
    loaded: bool
    error: str = ""


RESEARCH_ENGINE_CATALOG: tuple[ResearchEngineSpec, ...] = (
    ResearchEngineSpec(
        "deep_research",
        "research",
        "saleha.core.research.deep_research_engine",
        "DeepResearchEngine",
        ("research", "audit", "evidence"),
    ),
    ResearchEngineSpec(
        "sheaf_laplacian",
        "topology",
        "saleha.core.research.sheaf_laplacian_engine",
        "CellularSheafLaplacianEngine",
        ("sheaf", "consensus", "dissonance"),
    ),
    ResearchEngineSpec(
        "multi_reality",
        "simulation",
        "saleha.core.research.multi_reality_engine",
        "MultiRealityEngine",
        ("reality", "geometry", "euclidean", "fredkin"),
    ),
    ResearchEngineSpec(
        "silicon_rtl",
        "hardware",
        "saleha.core.research.silicon_rtl_compiler",
        "SiliconRTLCompiler",
        ("verilog", "rtl", "hardware", "fpga"),
    ),
    ResearchEngineSpec(
        "hardened_rtl",
        "hardware",
        "saleha.core.research.hardened_rtl_engine",
        "HardenedRTLEngine",
        ("hardened", "rtl", "asic", "handshake"),
    ),
    ResearchEngineSpec(
        "silicon_orchestrator",
        "hardware",
        "saleha.core.research.silicon_circuit_orchestrator",
        "SiliconCircuitOrchestrator",
        ("circuit", "silicon", "chip"),
    ),
    ResearchEngineSpec(
        "quantum_compiler",
        "hardware",
        "saleha.core.research.quantum_compiler",
        "QuantumCompiler",
        ("quantum", "qubit", "gate"),
    ),
    ResearchEngineSpec(
        "webgpu_accelerator",
        "hardware",
        "saleha.core.research.webgpu_accelerator",
        "WebGPUAccelerator",
        ("webgpu", "gpu", "shader", "tensor"),
    ),
    ResearchEngineSpec(
        "math_discovery",
        "math",
        "saleha.core.research.math_discovery_engine",
        "AutonomousMathDiscoveryEngine",
        ("conjecture", "theorem", "math", "algebra"),
    ),
    ResearchEngineSpec(
        "math_logic",
        "math",
        "saleha.core.research.math_logic",
        "MathLogicEngine",
        ("complexity", "logic", "kolmogorov"),
    ),
    ResearchEngineSpec(
        "topological_persistence",
        "topology",
        "saleha.core.research.topological_persistence_kernel",
        "PurePythonTopologicalSimulator",
        ("homology", "betti", "persistence"),
    ),
    ResearchEngineSpec(
        "hyperbolic",
        "topology",
        "saleha.core.research.hyperbolic_engine",
        "SAMHAttractorController",
        ("hyperbolic", "poincare", "attractor"),
    ),
    ResearchEngineSpec(
        "interaction_net",
        "compute",
        "saleha.core.research.interaction_net_engine",
        "LafontInteractionEngine",
        ("interaction", "lafont", "graph_rewrite"),
    ),
    ResearchEngineSpec(
        "aft_x",
        "cognitive",
        "saleha.core.research.aft_x_engine",
        "AFTXEngine",
        ("aft", "information_field", "temporal"),
    ),
    ResearchEngineSpec(
        "godel_utility",
        "self_ref",
        "saleha.core.research.godel_utility",
        "GodelUtilityEngine",
        ("godel", "utility", "self_modify"),
    ),
    ResearchEngineSpec(
        "mech_interp",
        "interpretability",
        "saleha.core.research.mech_interp",
        "CodeStructureEngine",
        ("interp", "mechanistic", "attribution"),
    ),
    ResearchEngineSpec(
        "neural_designer",
        "neural",
        "saleha.core.research.neural_designer",
        "NeuralDesigner",
        ("neural", "layer", "architecture"),
    ),
    ResearchEngineSpec(
        "project_genesis",
        "simulation",
        "saleha.core.research.project_genesis",
        "ProjectGenesisSimulator",
        ("genesis", "benchmark", "baseline"),
    ),
    ResearchEngineSpec(
        "spatial_coder",
        "simulation",
        "saleha.core.research.spatial_coder",
        "Spatial3DCoder",
        ("3d", "spatial", "scene"),
    ),
    ResearchEngineSpec(
        "planetary",
        "simulation",
        "saleha.core.research.planetary_engine",
        "PlanetaryEngine",
        ("orbit", "planetary", "geodesic"),
    ),
    ResearchEngineSpec(
        "omni_arena",
        "evaluation",
        "saleha.core.research.omni_arena_engine",
        "OmniArenaEngine",
        ("arena", "voice_arena", "video_arena"),
    ),
    ResearchEngineSpec(
        "minkowski_spacetime",
        "topology",
        "saleha.core.research.minkowski_spacetime_evolution",
        "PurePythonLorentzSimulator",
        ("minkowski", "lorentz", "spacetime", "geodesic"),
    ),
    ResearchEngineSpec(
        "sheaf_consensus",
        "topology",
        "saleha.core.research.sheaf_consensus",
        "SheafCohomologyConsensus",
        ("sheaf", "cohomology", "cech", "consensus"),
    ),
    ResearchEngineSpec(
        "unimax_v3",
        "hardware",
        "saleha.core.research.unimax_bridge",
        "UnimaxV3SuperScalarEngine",
        ("unimax", "rns", "ntt", "solinas", "z3"),
    ),
    ResearchEngineSpec(
        "doom_workspace",
        "workspace",
        "saleha.core.research.doom_workspace_engine",
        "DoomWorkspaceEngine",
        ("doom", "workspace", "self_heal", "gamma"),
    ),
)


class ENRIResearchRegistry:
    """Unified lazy registry over all Saleha research engines."""

    def __init__(self, catalog: tuple[ResearchEngineSpec, ...] = RESEARCH_ENGINE_CATALOG) -> None:
        self._by_key: dict[str, ResearchEngineSpec] = {spec.key: spec for spec in catalog}

    def list_engines(self) -> tuple[ResearchEngineSpec, ...]:
        """Return all registered research engine specifications."""
        return tuple(self._by_key.values())

    def match_for_goal(self, goal: str) -> tuple[ResearchEngineSpec, ...]:
        """Return research engines whose keywords match the given goal."""
        low = (goal or "").lower()
        return tuple(
            spec for spec in self._by_key.values() if any(kw in low for kw in spec.keywords)
        )

    def load_engine(self, key: str) -> Any:
        """Lazy-import and return the real class for the given engine key."""
        if key not in self._by_key:
            raise KeyError(f"Unknown research engine key: {key}")
        spec = self._by_key[key]
        mod = importlib.import_module(spec.module_path)
        return getattr(mod, spec.class_name)

    def probe_all(self) -> tuple[ResearchProbeResult, ...]:
        """Physically import-probe every registered engine and report real status."""
        results = []
        for spec in self._by_key.values():
            try:
                cls = self.load_engine(spec.key)
                results.append(
                    ResearchProbeResult(
                        key=spec.key,
                        domain=spec.domain,
                        class_name=cls.__name__,
                        loaded=True,
                    )
                )
            except Exception as exc:
                results.append(
                    ResearchProbeResult(
                        key=spec.key,
                        domain=spec.domain,
                        class_name=spec.class_name,
                        loaded=False,
                        error=str(exc),
                    )
                )
        return tuple(results)
