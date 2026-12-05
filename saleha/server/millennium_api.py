"""
Saleha Server: REST API endpoints for Millennium Research OS & Autonomous Prover.

Provides JSON endpoints for:
- Listing Millennium problems, specs, and mathematical machinery
- Cross-domain structural isomorphism mapping
- Evolutionary hypothesis mutation cycles
- Counterexample-Guided Inductive Synthesis (CEGIS) with Z3 SMT
- Machine-checked Lean 4 theorem export and kernel soundness auditing
- End-to-end Autonomous Conjecture Proving campaigns
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any, Dict, List, Optional

from saleha.core.research.millennium_os.candidate_generator import CandidateHypothesisGenerator
from saleha.core.research.millennium_os.cegis_engine import MillenniumCegisEngine
from saleha.core.research.millennium_os.contracts import (
    MillenniumDomain,
    ResearchCandidate,
)
from saleha.core.research.millennium_os.cross_domain_mapper import CrossDomainIsomorphismMapper
from saleha.core.research.millennium_os.formal_exporter import FormalKernelExporter
from saleha.core.research.millennium_os.hypothesis_evolution import HypothesisEvolutionEngine
from saleha.core.research.millennium_os.millennium_registry import MillenniumRegistry
from saleha.core.research.millennium_os.research_director import MillenniumResearchDirector

_director: Optional[MillenniumResearchDirector] = None
_cached_evidence_graph_data: Optional[Dict[str, Any]] = None


def get_director() -> MillenniumResearchDirector:
    """Lazy singleton director instance for REST handlers."""
    global _director
    if _director is None:
        _director = MillenniumResearchDirector()
    return _director


def handle_get(handler: Any, path: str, parsed: urllib.parse.ParseResult) -> bool:
    """
    Handle GET requests to /api/research/millennium/* endpoints.
    Returns True if handled, False otherwise.
    """
    if not path.startswith("/api/research/millennium/"):
        return False

    if path == "/api/research/millennium/problems":
        problems = MillenniumRegistry.get_all_problems()
        handler._send_json(200, {
            "total_problems": len(problems),
            "problems": [p.to_dict() for p in problems.values()],
        })
        return True

    if path == "/api/research/millennium/isomorphisms":
        bridges = CrossDomainIsomorphismMapper.list_all_bridges()
        handler._send_json(200, {
            "total_bridges": len(bridges),
            "bridges": [b.to_dict() for b in bridges],
        })
        return True

    if path == "/api/research/millennium/cegis/specs":
        specs = MillenniumCegisEngine.get_supported_specs()
        handler._send_json(200, {
            "supported_specs": specs,
            "total_specs": len(specs),
            "solver": "Z3 QF_NRA / QF_LRA SMT",
            "exporter": "Lean 4 / Mathlib",
        })
        return True

    if path == "/api/research/millennium/status":
        handler._send_json(200, {
            "status": "online",
            "engine": "Millennium Research OS v0.2",
            "active_domains": [d.value for d in MillenniumDomain],
            "formal_verifiers": ["Z3 SMT", "Lean 4 Mathlib"],
        })
        return True

    if path == "/api/research/millennium/evidence-graph":
        global _cached_evidence_graph_data
        query = urllib.parse.parse_qs(parsed.query)
        force_refresh = query.get("refresh", ["0"])[0] in ("1", "true")
        if _cached_evidence_graph_data is None or force_refresh:
            from saleha.core.research.millennium_os.autonomous_prover import (
                AutonomousConjectureProver,
            )
            prover = AutonomousConjectureProver()
            rep = prover.run_conjecture_proving_campaign(target_domains=[MillenniumDomain.BIRCH_SWINNERTON_DYER], generations=1)
            _cached_evidence_graph_data = {
                "evidence_graph": rep.evidence_graph,
                "semantic_bridge_receipts": rep.semantic_bridge_receipts,
            }
        handler._send_json(200, _cached_evidence_graph_data)
        return True

    if path == "/api/research/millennium/topology-plan":
        from saleha.core.swarm.dynamic_topology_router import DynamicTopologyRouter
        router = DynamicTopologyRouter()
        plan = router.route_task("millennium_conjecture_discovery", task_type="formal_proof", complexity_hint=0.85)
        handler._send_json(200, plan.to_dict())
        return True

    if path == "/api/research/millennium/stream":
        query = urllib.parse.parse_qs(parsed.query)
        domain_str = (query.get("domain") or ["YANG_MILLS"])[0]

        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("Connection", "close")
        handler._send_cors_headers()
        handler.close_connection = True
        handler.end_headers()

        from saleha.core.research.millennium_os.autonomous_prover import AutonomousConjectureProver

        try:
            target = [MillenniumDomain(domain_str)]
        except ValueError:
            target = [MillenniumDomain.YANG_MILLS]

        prover = AutonomousConjectureProver()
        rep = prover.run_conjecture_proving_campaign(target_domains=target, generations=1)

        try:
            for step in rep.step_records:
                payload_str = json.dumps({"event": "step", "data": step.to_dict()})
                handler.wfile.write(f"data: {payload_str}\n\n".encode("utf-8"))
                handler.wfile.flush()

            for rec in rep.verified_receipts:
                payload_str = json.dumps({"event": "verified_theorem", "data": rec.to_dict()})
                handler.wfile.write(f"data: {payload_str}\n\n".encode("utf-8"))
                handler.wfile.flush()

            payload_str = json.dumps({
                "event": "complete",
                "theorems_proved": rep.theorems_proved,
                "total_duration_ms": rep.total_duration_ms,
            })
            handler.wfile.write(f"data: {payload_str}\n\n".encode("utf-8"))
            handler.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        return True

    return False


def handle_post(
    handler: Any, path: str, parsed: urllib.parse.ParseResult, payload: Dict[str, Any]
) -> bool:
    """
    Handle POST requests to /api/research/millennium/* endpoints.
    Returns True if handled, False otherwise.
    """
    if not path.startswith("/api/research/millennium/"):
        return False

    director = get_director()

    if path == "/api/research/millennium/cycle":
        domain_str = payload.get("domain", "")
        try:
            domain = MillenniumDomain(domain_str)
        except ValueError:
            handler._send_json(400, {"error": f"Invalid domain '{domain_str}'. Valid: {[d.value for d in MillenniumDomain]}"})
            return True

        cand_id = payload.get("id") or f"cand_{domain_str.lower()}_api"
        statement = payload.get("statement") or f"API candidate for {domain_str}"
        strategy = payload.get("strategy") or "standard_analysis"
        assumptions = payload.get("assumptions") or []

        candidate = ResearchCandidate(
            id=cand_id,
            domain=domain,
            statement=statement,
            strategy=strategy,
            assumptions=assumptions,
        )
        res = director.execute_research_cycle(candidate)
        handler._send_json(200, res.to_dict())
        return True

    if path == "/api/research/millennium/campaign":
        domain_str = payload.get("domain", "")
        try:
            domain = MillenniumDomain(domain_str)
        except ValueError:
            handler._send_json(400, {"error": f"Invalid domain '{domain_str}'."})
            return True

        max_cands = int(payload.get("max_candidates", 5))
        rep = director.run_automated_campaign(domain, max_candidates=max_cands)
        handler._send_json(200, rep)
        return True

    if path == "/api/research/millennium/discover":
        domain_str = payload.get("domain", "")
        try:
            domain = MillenniumDomain(domain_str)
        except ValueError:
            handler._send_json(400, {"error": f"Invalid domain '{domain_str}'."})
            return True

        gens = int(payload.get("generations", 2))
        muts = int(payload.get("mutations_per_gen", 2))
        engine = HypothesisEvolutionEngine(max_archive_size=20)
        res = engine.run_evolution_cycle(domain, generations=gens, mutations_per_gen=muts)
        handler._send_json(200, res)
        return True

    if path == "/api/research/millennium/export-lean":
        domain_str = payload.get("domain", "")
        try:
            domain = MillenniumDomain(domain_str)
        except ValueError:
            handler._send_json(400, {"error": f"Invalid domain '{domain_str}'."})
            return True

        cands = CandidateHypothesisGenerator.generate_candidates(domain)
        lead = cands[0] if cands else ResearchCandidate(id=f"{domain_str.lower()}_spec", domain=domain, statement="API Spec")
        export_res = FormalKernelExporter.export_candidate_to_lean4(lead)
        soundness = FormalKernelExporter.audit_lean_soundness(export_res.lean_code)
        handler._send_json(200, {
            "export": {
                "candidate_id": export_res.candidate_id,
                "domain": export_res.domain.value,
                "lean_code": export_res.lean_code,
                "has_sorry": export_res.has_sorry,
                "is_kernel_sound": export_res.is_kernel_sound,
            },
            "soundness_audit": soundness,
        })
        return True

    if path == "/api/research/millennium/cegis":
        spec_name = payload.get("spec") or payload.get("spec_name") or ""
        supported = MillenniumCegisEngine.get_supported_specs()
        if spec_name not in supported:
            handler._send_json(400, {"error": f"Unsupported CEGIS specification '{spec_name}'. Supported: {supported}"})
            return True

        max_iters = int(payload.get("max_iterations", 6))
        init_guess = payload.get("initial_guess")
        init_val = float(init_guess) if init_guess is not None else None

        res = director.run_cegis_verification(spec_name=spec_name, max_iterations=max_iters, initial_guess=init_val)
        handler._send_json(200, res)
        return True

    if path == "/api/research/millennium/prove":
        domain_mapping = {
            "BSD": MillenniumDomain.BIRCH_SWINNERTON_DYER,
            "BIRCH_SWINNERTON_DYER": MillenniumDomain.BIRCH_SWINNERTON_DYER,
            "YM": MillenniumDomain.YANG_MILLS,
            "YANG_MILLS": MillenniumDomain.YANG_MILLS,
            "NS": MillenniumDomain.NAVIER_STOKES,
            "NAVIER_STOKES": MillenniumDomain.NAVIER_STOKES,
            "HODGE": MillenniumDomain.HODGE_CONJECTURE,
            "HODGE_CONJECTURE": MillenniumDomain.HODGE_CONJECTURE,
            "RIEMANN": MillenniumDomain.RIEMANN_HYPOTHESIS,
            "RIEMANN_HYPOTHESIS": MillenniumDomain.RIEMANN_HYPOTHESIS,
            "PNP": MillenniumDomain.P_VS_NP,
            "P_VS_NP": MillenniumDomain.P_VS_NP,
            "POINCARE": MillenniumDomain.POINCARE_BENCHMARK,
            "POINCARE_BENCHMARK": MillenniumDomain.POINCARE_BENCHMARK,
        }

        domains_raw = payload.get("domains")
        single_domain = payload.get("domain")

        target_domains: Optional[List[MillenniumDomain]] = None
        if single_domain and str(single_domain).upper() != "ALL":
            mapped = domain_mapping.get(str(single_domain).upper())
            if mapped:
                target_domains = [mapped]
            else:
                try:
                    target_domains = [MillenniumDomain(str(single_domain))]
                except ValueError:
                    handler._send_json(400, {"error": f"Invalid domain: '{single_domain}'."})
                    return True
        elif domains_raw and isinstance(domains_raw, list):
            target_domains = []
            for d_str in domains_raw:
                mapped = domain_mapping.get(str(d_str).upper())
                if mapped:
                    target_domains.append(mapped)
                else:
                    try:
                        target_domains.append(MillenniumDomain(d_str))
                    except ValueError:
                        handler._send_json(400, {"error": f"Invalid domain in list: '{d_str}'."})
                        return True

        gens = int(payload.get("generations", 2))
        prover_rep = director.run_autonomous_proving_campaign(target_domains=target_domains, generations=gens)
        handler._send_json(200, prover_rep)
        return True

    return False
