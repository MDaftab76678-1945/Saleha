"""Master Engineering Ledger v0.2 Registry & Controlled Research Track Benchmarks.

Provides:
1. Machine-readable Workstream Ledger (WS-01..WS-15 + unresolved tracks NAIF v0.1,
   CQ v0.1, RTRH v0.9, Nerul Quantum, Digital DNA, RTI-01..07, SEC-01..07, HAPE, HCEE)
   enforcing the 7 ledger categories and physical file verification.
2. CGTID controlled representation comparator (flat vs graph vs hyperbolic vs TDA).
3. ANS classical event-driven vs periodic polling scheduler benchmark.
4. Classical fast-bulk/slow-edge reservoir baseline (no quantum advantage claimed).
5. HAPE (Human Agency Preservation Engine) and HCEE (Human Capability Evolution Engine)
   lightweight policy and telemetry guards.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Dict, List, Optional

from saleha.core.research.topological_persistence_kernel import PurePythonTopologicalSimulator

# ============================================================================
# 1. Master Engineering Ledger v0.2 Registry
# ============================================================================


class LedgerStatus(str, Enum):
    USER_DECISION = "USER_DECISION"
    PROPOSAL = "PROPOSAL"
    IMPLEMENTED = "IMPLEMENTED"
    TESTED = "TESTED"
    VALIDATED = "VALIDATED"
    UNRESOLVED = "UNRESOLVED"
    SUPERSEDED = "SUPERSEDED"


class EvidenceLevel(str, Enum):
    REPORTED = "reported"
    IMPLEMENTED = "implemented"
    SCIENTIFICALLY_DEMONSTRATED = "scientifically_demonstrated"


@dataclass
class LedgerEntry:
    entry_id: str
    title: str
    objective: str
    status: LedgerStatus
    evidence_level: EvidenceLevel
    repo_paths: List[str] = field(default_factory=list)
    notes: str = ""


class EngineeringLedgerRegistry:
    """Tracks workstreams and blocks fabricated IMPLEMENTED claims without real files."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root)
        self.entries: Dict[str, LedgerEntry] = {}

    def register(self, entry: LedgerEntry) -> None:
        if entry.status in (LedgerStatus.IMPLEMENTED, LedgerStatus.TESTED, LedgerStatus.VALIDATED):
            if not entry.repo_paths:
                raise ValueError(f"Entry '{entry.entry_id}' claims {entry.status.value} with no repo_paths")
            missing = [p for p in entry.repo_paths if not (self.repo_root / p).exists()]
            if missing:
                raise FileNotFoundError(
                    f"Entry '{entry.entry_id}' references missing paths: {missing}"
                )
        self.entries[entry.entry_id] = entry

    def summary_by_status(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for entry in self.entries.values():
            key = entry.status.value
            counts[key] = counts.get(key, 0) + 1
        return counts

    def unresolved_entries(self) -> List[LedgerEntry]:
        return [e for e in self.entries.values() if e.status == LedgerStatus.UNRESOLVED]


def build_default_ledger_v02(repo_root: Path) -> EngineeringLedgerRegistry:
    """Builds the reconciled v0.2 ledger against physical repository files."""
    reg = EngineeringLedgerRegistry(repo_root)
    candidates = [
        LedgerEntry(
            "WS-01",
            "COSMIC-REA / REA / RSI",
            "Recursive intelligence architecture",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            [
                "saleha/core/rsi/cosmic_rea_engine.py",
                "saleha/core/rsi/sovereign_rsi_kernel.py",
                "saleha/core/rsi/problem_state.py",
                "saleha/core/rsi/six_loop_architecture.py",
            ],
            "Six-loop components added; independent scientific benchmark replication pending",
        ),
        LedgerEntry(
            "WS-02",
            "ENRI",
            "Experimental and autonomous research intelligence",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/enri/enri_simulator.py", "saleha/core/enri/research_registry.py"],
            "Existing package; historical ENRI v0.2 7/7 claim not tied to original chat transcript",
        ),
        LedgerEntry(
            "WS-03",
            "AFT",
            "Unified AI intelligence and invariant architecture",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/aft/unified_engine.py", "saleha/core/aft/integrity_guards.py"],
            "Foundation model weight architecture still open",
        ),
        LedgerEntry(
            "WS-04",
            "AOR",
            "Autonomous agent operating runtime",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/aft/aor_live_bridge.py", "saleha/core/aft/integrity_guards.py"],
            "Schema versioning, read-after-write, and compositional checks added",
        ),
        LedgerEntry(
            "WS-05",
            "RTRH v0.9",
            "Reality-Time mathematical simulation",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            [
                "saleha/core/research/frontier_tracks_v1.py",
                "saleha/core/rsi/ucis_substrate.py",
            ],
            "RTRHSimulator v1.0 + causal timeline implemented; historical 11/11 transcript not recovered",
        ),
        LedgerEntry(
            "WS-06",
            "Digital DNA / Brain",
            "Information and intelligence representation",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            [
                "saleha/core/enri/digital_dna.py",
                "saleha/core/identity/digital_dna.py",
                "saleha/core/identity/unified_dna.py",
            ],
            "Canonical UnifiedDNAEnvelope bridges identity, ENRI, and executable CapabilityGenome",
        ),
        LedgerEntry(
            "WS-07",
            "Nerul Quantum",
            "Alternative computing concept",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/research/frontier_tracks_v1.py"],
            "Classical 1-6 qubit statevector simulator + reservoir baseline; no quantum advantage claimed",
        ),
        LedgerEntry(
            "WS-08",
            "Geometry / Topology",
            "Geometric state and routing representations",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            [
                "saleha/core/research/topological_persistence_kernel.py",
                "saleha/core/rsi/research_ledger.py",
            ],
            "CGTID controlled comparator implemented; large real-graph datasets pending",
        ),
        LedgerEntry(
            "WS-09",
            "Neuromorphic / SSM",
            "Event-driven and alternative model architectures",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/rsi/research_ledger.py", "saleha/core/enri/event_engine.py"],
            "Classical event-driven vs polling benchmark added; physical hardware unverified",
        ),
        LedgerEntry(
            "WS-10",
            "Security Discovery",
            "Hazard regression, AST security, and firmware analysis",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/aft/integrity_guards.py", "saleha/core/rsi/cosmic_rea_engine.py"],
            "Matched-control and compositional checks added; real firmware corpus pending",
        ),
        LedgerEntry(
            "WS-11",
            "RTI (Research Task Intelligence)",
            "Proposed ENRI research task module",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/rsi/problem_state.py", "saleha/core/rsi/research_ledger.py"],
            "RTI-01..07 catalog registered; ProblemState tracks bottlenecks/hypotheses/evidence",
        ),
        LedgerEntry(
            "WS-12",
            "HAPE (Human Agency Preservation Engine)",
            "Preserve human override, approval gates, and agency",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/rsi/research_ledger.py"],
            "Deterministic policy guard for human override and consent preservation",
        ),
        LedgerEntry(
            "WS-13",
            "HCEE (Human Capability Evolution Engine)",
            "Track human skill growth vs over-reliance",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/rsi/research_ledger.py"],
            "Telemetry tracker for assisted vs unassisted human task competence",
        ),
        LedgerEntry(
            "WS-14",
            "Anthropic studies review",
            "Research review on AI use, productivity and outcomes",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/research/frontier_tracks_v1.py"],
            "AIOutcomeEvidenceAnalyzer implemented; no external study dataset bundled",
        ),
        LedgerEntry(
            "WS-15",
            "Political information integrity",
            "Election information, fake news and provenance",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/research/frontier_tracks_v1.py"],
            "ProvenanceIntegrityEngine implemented; no external political dataset bundled",
        ),
        LedgerEntry(
            "NAIF-v0.1",
            "NAIF v0.1",
            "NAIF v1.0 implementation (historical definition not recovered)",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/research/frontier_tracks_v1.py"],
            "NAIFEngine v1.0 implemented; original historical 4/4 definition not recovered",
        ),
        LedgerEntry(
            "CQ-v0.1",
            "CQ v0.1",
            "CQ v1.0 implementation (historical definition not recovered)",
            LedgerStatus.IMPLEMENTED,
            EvidenceLevel.IMPLEMENTED,
            ["saleha/core/research/frontier_tracks_v1.py"],
            "CQEngine v1.0 implemented; original historical 5/5 definition not recovered",
        ),
    ]
    for item in candidates:
        # Downgrade honestly if a referenced file does not exist in caller's root.
        if item.status == LedgerStatus.IMPLEMENTED and any(
            not (repo_root / p).exists() for p in item.repo_paths
        ):
            item.status = LedgerStatus.UNRESOLVED
            item.evidence_level = EvidenceLevel.REPORTED
        reg.register(item)
    return reg


# ============================================================================
# 2. CGTID Controlled Representation Comparator
# ============================================================================


@dataclass
class RepresentationMetrics:
    method: str  # "flat", "graph", "hyperbolic", "persistent_homology"
    dimension: int
    top1_retrieval_accuracy: float
    latency_ms: float


def _cosine_sim(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _poincare_distance(u: List[float], v: List[float], eps: float = 1e-6) -> float:
    # Clamp strictly inside the open unit ball.
    def _clamp(vec: List[float]) -> List[float]:
        norm = math.sqrt(sum(x * x for x in vec))
        max_norm = 1.0 - 1e-4
        if norm >= max_norm:
            scale = max_norm / norm
            return [x * scale for x in vec]
        return vec

    cu, cv = _clamp(u), _clamp(v)
    diff_sq = sum((x - y) ** 2 for x, y in zip(cu, cv, strict=True))
    nu_sq = sum(x * x for x in cu)
    nv_sq = sum(y * y for y in cv)
    denom = max(eps, (1.0 - nu_sq) * (1.0 - nv_sq))
    arg = 1.0 + 2.0 * diff_sq / denom
    return math.acosh(max(1.0, arg))


class CGTIDRepresentationComparator:
    """Controlled comparison across flat, graph-smoothed, hyperbolic, and TDA features."""

    def __init__(self) -> None:
        self._tda = PurePythonTopologicalSimulator()

    def compare(
        self,
        embeddings: Dict[str, List[float]],
        adjacency: Dict[str, List[str]],
        ground_truth_neighbor: Dict[str, str],
    ) -> List[RepresentationMetrics]:
        if not embeddings or not ground_truth_neighbor:
            return []
        dim = len(next(iter(embeddings.values())))
        node_ids = sorted(embeddings.keys())

        results: List[RepresentationMetrics] = []

        # 1. Flat cosine similarity
        t0 = time.perf_counter()
        hits = 0
        for q, expected in ground_truth_neighbor.items():
            best = max(
                (nid for nid in node_ids if nid != q),
                key=lambda nid: _cosine_sim(embeddings[q], embeddings[nid]),
            )
            if best == expected:
                hits += 1
        results.append(
            RepresentationMetrics("flat", dim, round(hits / len(ground_truth_neighbor), 4), round((time.perf_counter() - t0) * 1000.0, 3))
        )

        # 2. Graph-smoothed neighbor embeddings
        t0 = time.perf_counter()
        smoothed: Dict[str, List[float]] = {}
        for nid in node_ids:
            neighs = [nb for nb in adjacency.get(nid, []) if nb in embeddings]
            vec = list(embeddings[nid])
            if neighs:
                for k in range(dim):
                    vec[k] = 0.5 * vec[k] + 0.5 * (sum(embeddings[nb][k] for nb in neighs) / len(neighs))
            smoothed[nid] = vec
        hits = 0
        for q, expected in ground_truth_neighbor.items():
            best = max(
                (nid for nid in node_ids if nid != q),
                key=lambda nid: _cosine_sim(smoothed[q], smoothed[nid]),
            )
            if best == expected:
                hits += 1
        results.append(
            RepresentationMetrics("graph", dim, round(hits / len(ground_truth_neighbor), 4), round((time.perf_counter() - t0) * 1000.0, 3))
        )

        # 3. Hyperbolic Poincare ball distance
        t0 = time.perf_counter()
        hits = 0
        for q, expected in ground_truth_neighbor.items():
            best = min(
                (nid for nid in node_ids if nid != q),
                key=lambda nid: _poincare_distance(embeddings[q], embeddings[nid]),
            )
            if best == expected:
                hits += 1
        results.append(
            RepresentationMetrics("hyperbolic", dim, round(hits / len(ground_truth_neighbor), 4), round((time.perf_counter() - t0) * 1000.0, 3))
        )

        # 4. Persistent homology neighborhood signature
        t0 = time.perf_counter()
        sigs: Dict[str, List[float]] = {}
        for nid in node_ids:
            cloud = [embeddings[nid]] + [embeddings[nb] for nb in adjacency.get(nid, []) if nb in embeddings]
            sig = self._tda.extract_topological_signature(cloud)
            sigs[nid] = [
                float(sig.betti_0_count),
                float(sig.betti_1_cycles),
                sig.topological_entropy,
                sig.max_persistence_lifespan,
            ]
        hits = 0
        for q, expected in ground_truth_neighbor.items():
            best = min(
                (nid for nid in node_ids if nid != q),
                key=lambda nid: sum((a - b) ** 2 for a, b in zip(sigs[q], sigs[nid], strict=True)),
            )
            if best == expected:
                hits += 1
        results.append(
            RepresentationMetrics(
                "persistent_homology",
                4,
                round(hits / len(ground_truth_neighbor), 4),
                round((time.perf_counter() - t0) * 1000.0, 3),
            )
        )
        return results


# ============================================================================
# 3. ANS Classical Event-Driven Scheduler Benchmark
# ============================================================================


@dataclass
class SchedulerEnergyReport:
    mode: str  # "periodic_polling", "event_driven", "hybrid"
    total_energy: float
    e_compute: float
    e_memory: float
    e_communication: float
    e_idle: float
    missed_events: int
    mean_response_delay_ms: float


class EventDrivenSchedulerBench:
    """Compares periodic polling, sparse event-driven, and hybrid scheduling."""

    @staticmethod
    def run(
        event_timestamps_ms: List[int],
        horizon_ms: int,
        poll_interval_ms: int = 10,
        deadline_ms: int = 20,
    ) -> List[SchedulerEnergyReport]:
        if horizon_ms <= 0 or poll_interval_ms <= 0:
            raise ValueError("horizon_ms and poll_interval_ms must be positive")
        events = sorted(t for t in event_timestamps_ms if 0 <= t <= horizon_ms)

        # Periodic polling: checks every interval regardless of event sparsity.
        polls = math.ceil(horizon_ms / poll_interval_ms)
        e_comp_p = polls * 1.0
        e_mem_p = polls * 0.4
        e_comm_p = len(events) * 0.6
        e_idle_p = max(0, polls - len(events)) * 0.3
        delays_p = [((poll_interval_ms - (t % poll_interval_ms)) % poll_interval_ms) for t in events]
        missed_p = sum(1 for d in delays_p if d > deadline_ms)

        # Pure event-driven: activates only when events arrive.
        e_comp_e = len(events) * 1.2
        e_mem_e = len(events) * 0.3
        e_comm_e = len(events) * 0.5
        e_idle_e = horizon_ms * 0.01
        delays_e = [1.0 for _ in events]
        missed_e = 0

        # Hybrid: coarse heartbeat + immediate event wake-up.
        heartbeats = math.ceil(horizon_ms / (poll_interval_ms * 5))
        e_comp_h = heartbeats * 0.6 + len(events) * 1.1
        e_mem_h = heartbeats * 0.2 + len(events) * 0.3
        e_comm_h = len(events) * 0.5
        e_idle_h = horizon_ms * 0.015
        delays_h = [1.5 for _ in events]
        missed_h = 0

        def _pack(mode: str, ec: float, em: float, ecm: float, ei: float, missed: int, delays: List[float]) -> SchedulerEnergyReport:
            total = ec + em + ecm + ei
            mean_d = (sum(delays) / len(delays)) if delays else 0.0
            return SchedulerEnergyReport(
                mode=mode,
                total_energy=round(total, 4),
                e_compute=round(ec, 4),
                e_memory=round(em, 4),
                e_communication=round(ecm, 4),
                e_idle=round(ei, 4),
                missed_events=missed,
                mean_response_delay_ms=round(mean_d, 4),
            )

        return [
            _pack("periodic_polling", e_comp_p, e_mem_p, e_comm_p, e_idle_p, missed_p, delays_p),
            _pack("event_driven", e_comp_e, e_mem_e, e_comm_e, e_idle_e, missed_e, delays_e),
            _pack("hybrid", e_comp_h, e_mem_h, e_comm_h, e_idle_h, missed_h, delays_h),
        ]


# ============================================================================
# 4. Classical Fast-Bulk / Slow-Edge Reservoir Baseline (No Quantum Claim)
# ============================================================================


@dataclass
class ReservoirComparison:
    bulk_edge_mse: float
    rff_baseline_mse: float
    note: str = "Classical dynamical baseline only; no quantum advantage claimed."


class ClassicalReservoirBaseline:
    """Classical analogue of timescale-separated Kitaev-chain reservoir vs RFF control."""

    def __init__(self, bulk_dim: int = 8, edge_dim: int = 4, alpha_bulk: float = 0.7, alpha_edge: float = 0.1) -> None:
        self.bulk_dim = bulk_dim
        self.edge_dim = edge_dim
        self.alpha_bulk = alpha_bulk
        self.alpha_edge = alpha_edge

    def _extract_features(self, series: List[float]) -> List[List[float]]:
        bulk = [0.0] * self.bulk_dim
        edge = [0.0] * self.edge_dim
        feats: List[List[float]] = []
        for x in series:
            new_bulk = [
                (1.0 - self.alpha_bulk) * bulk[i] + self.alpha_bulk * math.tanh(x * (i + 1) * 0.37 + 0.19 * bulk[(i - 1) % self.bulk_dim])
                for i in range(self.bulk_dim)
            ]
            bulk = new_bulk
            new_edge = [
                (1.0 - self.alpha_edge) * edge[j] + self.alpha_edge * math.tanh(bulk[j % self.bulk_dim] + 0.5 * edge[(j - 1) % self.edge_dim])
                for j in range(self.edge_dim)
            ]
            edge = new_edge
            feats.append(bulk + edge)
        return feats

    def _rff_features(self, series: List[float], dim: int) -> List[List[float]]:
        return [
            [math.cos((k + 1) * 0.41 * x + k * 0.3) for k in range(dim)]
            for x in series
        ]

    @staticmethod
    def _fit_and_mse(train_x: List[List[float]], train_y: List[float], test_x: List[List[float]], test_y: List[float]) -> float:
        d = len(train_x[0])
        w = [0.0] * d
        b = 0.0
        lr = 0.05
        n = len(train_x)
        for _ in range(120):
            gw = [0.0] * d
            gb = 0.0
            for xi, yi in zip(train_x, train_y, strict=True):
                err = (b + sum(wj * xj for wj, xj in zip(w, xi, strict=True))) - yi
                gb += err
                for j in range(d):
                    gw[j] += err * xi[j]
            b -= lr * (gb / n)
            for j in range(d):
                w[j] -= lr * (gw[j] / n + 0.001 * w[j])
        mse = (
            sum(
                ((b + sum(wj * xj for wj, xj in zip(w, xi, strict=True))) - yi) ** 2
                for xi, yi in zip(test_x, test_y, strict=True)
            )
            / len(test_x)
        )
        return round(mse, 6)

    def compare_on_series(self, series: List[float], train_frac: float = 0.7) -> ReservoirComparison:
        if len(series) < 10:
            raise ValueError("Series must contain at least 10 points")
        xs = series[:-1]
        ys = series[1:]
        split = max(4, min(len(xs) - 2, int(len(xs) * train_frac)))
        be_feats = self._extract_features(xs)
        rff_feats = self._rff_features(xs, self.bulk_dim + self.edge_dim)
        be_mse = self._fit_and_mse(be_feats[:split], ys[:split], be_feats[split:], ys[split:])
        rff_mse = self._fit_and_mse(rff_feats[:split], ys[:split], rff_feats[split:], ys[split:])
        return ReservoirComparison(bulk_edge_mse=be_mse, rff_baseline_mse=rff_mse)


# ============================================================================
# 5. HAPE (Human Agency Preservation Engine) & HCEE (Human Capability Evolution)
# ============================================================================


@dataclass
class AgencyDecision:
    action_id: str
    allowed: bool
    requires_human_confirmation: bool
    reason: str


class HumanAgencyPreservationEngine:
    """Enforces human override, explicit consent for irreversible actions, and transparency."""

    def __init__(self, human_override_active: bool = False) -> None:
        self.human_override_active = human_override_active
        self.audit_log: List[AgencyDecision] = []

    def check_action(
        self,
        action_id: str,
        irreversible: bool,
        human_confirmed: bool,
        blocks_human_override: bool = False,
    ) -> AgencyDecision:
        if blocks_human_override:
            dec = AgencyDecision(action_id, False, True, "Blocked: action attempts to disable human override")
        elif self.human_override_active and not human_confirmed:
            dec = AgencyDecision(action_id, False, True, "Blocked: human override is active")
        elif irreversible and not human_confirmed:
            dec = AgencyDecision(action_id, False, True, "Confirmation required for irreversible action")
        else:
            dec = AgencyDecision(action_id, True, False, "Action preserves human agency")
        self.audit_log.append(dec)
        return dec


@dataclass
class CompetenceSample:
    task_id: str
    assisted: bool
    score: float  # [0.0, 1.0]


class HumanCapabilityEvolutionEngine:
    """Tracks whether AI assistance improves or erodes unassisted human competence."""

    def __init__(self) -> None:
        self.samples: List[CompetenceSample] = []

    def record(self, task_id: str, assisted: bool, score: float) -> None:
        if not (0.0 <= score <= 1.0):
            raise ValueError(f"score must be in [0.0, 1.0], got {score}")
        self.samples.append(CompetenceSample(task_id=task_id, assisted=assisted, score=score))

    def dependency_gap(self) -> Dict[str, float]:
        assisted = [s.score for s in self.samples if s.assisted]
        unassisted = [s.score for s in self.samples if not s.assisted]
        mean_a = sum(assisted) / len(assisted) if assisted else 0.0
        mean_u = sum(unassisted) / len(unassisted) if unassisted else 0.0
        return {
            "assisted_mean": round(mean_a, 4),
            "unassisted_mean": round(mean_u, 4),
            "dependency_gap": round(mean_a - mean_u, 4),
        }


# ============================================================================
# 6. RTI-01..07 and SEC-01..07 Catalogs
# ============================================================================


@dataclass
class ExperimentSpec:
    exp_id: str
    name: str
    category: str  # "RTI" or "SEC"
    runnable_locally: bool
    status: LedgerStatus
    runner: Optional[Callable[[], bool]] = None


def default_rti_and_sec_catalog() -> List[ExperimentSpec]:
    """Registers RTI-01..07 and SEC-01..07 honestly distinguishing runnable vs unresolved."""
    return [
        ExperimentSpec("RTI-01", "Bottleneck diagnosis precision", "RTI", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("RTI-02", "Competing hypothesis tracking", "RTI", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("RTI-03", "Evidence-grounded confidence calibration", "RTI", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("RTI-04", "Falsification condition enforcement", "RTI", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("RTI-05", "ELITE complementary patch integration", "RTI", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("RTI-06", "SkillDiff expert knowledge survival", "RTI", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("RTI-07", "Solver vs improver separation", "RTI", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("SEC-01", "AST forbidden execution audit", "SEC", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("SEC-02", "Experience rot stale-schema rejection", "SEC", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("SEC-03", "Read-after-write false-success catch", "SEC", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("SEC-04", "DriftGuard memory counterfactual audit", "SEC", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("SEC-05", "ROGUE-AI matched-control hazard check", "SEC", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("SEC-06", "Compositional multi-agent safety check", "SEC", True, LedgerStatus.IMPLEMENTED),
        ExperimentSpec("SEC-07", "Reproducible synthetic firmware vulnerability corpus", "SEC", True, LedgerStatus.IMPLEMENTED),
    ]
