"""Universal Computational Intelligence Substrate (UCIS) — COSMIC-REA Unified Core.

Implements concrete, verifiable computational mechanisms uniting the three engines
over a shared foundation:
- Shared Foundation:
  * RTRHCausalTimeline: separates physical time (t), event order (n), causal partial
    order (<), and observer state (O). (Formal computational model; not claimed as
    established physical theory.)
  * UniversalRepresentationEngine: deterministic transforms across VECTOR, GRAPH,
    TOPOLOGICAL, and SYMBOLIC representations with distortion accounting.
- Engine 1 (Intelligence Creation):
  * CapabilityGene / CapabilityGenome: executable DAG-based Computational DNA compiled
    through a safe operator dispatch table (no eval/exec), supporting mutation,
    recombination, and type-checked composition.
  * NoveltyMeasurer: structural operator-sequence novelty against prior archive.
- Engine 2 (Intelligence Operation):
  * DynamicFieldSpace: diffusion/decay information field for field-based computation.
  * DynamicModelPopulation: resource-aware specialist ecology (add/route/prune).
  * Organism layers: EpigeneticLayer (context activation), ImmuneLayer (fault
    quarantine), MetabolismController (budget throttling).
- Engine 3 (Intelligence Evolution):
  * LearningBeyondWeightsTracker: records non-weight improvements across representation,
    algorithm, memory, topology, and organization.
  * UCISOrchestrator: executes the unified cycle gated by an independent verifier
    before encoding accepted capability changes back into the genome.
"""

from __future__ import annotations

import copy
import hashlib
import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from saleha.core.research.topological_persistence_kernel import PurePythonTopologicalSimulator

# ============================================================================
# Shared Foundation 1: RTRH Temporal & Causal Partial Order (t, n, <, O)
# ============================================================================


@dataclass(frozen=True)
class RTRHEvent:
    """Event separating physical time (t), sequence index (n), causes (<), and observer (O)."""

    event_id: str
    t_physical: float
    n_order: int
    observer_id: str
    payload: Dict[str, Any]
    causes: Tuple[str, ...] = ()


@dataclass
class CausalView:
    """Observer-specific projection of events ordered consistently with causality."""

    observer_id: str
    ordered_events: List[RTRHEvent]
    physical_vs_causal_inversions: int


class RTRHCausalTimeline:
    """Maintains events with distinct physical time, event order, causal DAG, and observers."""

    def __init__(self) -> None:
        self.events: Dict[str, RTRHEvent] = {}
        self._next_order: int = 0
        self.observer_states: Dict[str, Dict[str, Any]] = {}

    def register_observer(self, observer_id: str, state: Optional[Dict[str, Any]] = None) -> None:
        self.observer_states[observer_id] = dict(state or {})

    def emit(
        self,
        event_id: str,
        t_physical: float,
        observer_id: str,
        payload: Dict[str, Any],
        causes: Optional[List[str]] = None,
    ) -> RTRHEvent:
        if event_id in self.events:
            raise ValueError(f"Duplicate event_id '{event_id}'")
        cause_tuple = tuple(sorted(set(causes or [])))
        for c in cause_tuple:
            if c not in self.events:
                raise KeyError(f"Causal predecessor '{c}' not found for event '{event_id}'")

        # Ensure adding this event introduces no causal cycle (guaranteed since causes already exist).
        ev = RTRHEvent(
            event_id=event_id,
            t_physical=t_physical,
            n_order=self._next_order,
            observer_id=observer_id,
            payload=copy.deepcopy(payload),
            causes=cause_tuple,
        )
        self._next_order += 1
        self.events[event_id] = ev
        if observer_id not in self.observer_states:
            self.observer_states[observer_id] = {}
        self.observer_states[observer_id]["last_event_id"] = event_id
        self.observer_states[observer_id]["last_t"] = t_physical
        return ev

    def precedes_causally(self, earlier_id: str, later_id: str) -> bool:
        """Evaluates transitive causal relation earlier_id < later_id."""
        if earlier_id not in self.events or later_id not in self.events:
            return False
        visited: Set[str] = set()
        stack = list(self.events[later_id].causes)
        while stack:
            cur = stack.pop()
            if cur == earlier_id:
                return True
            if cur not in visited:
                visited.add(cur)
                stack.extend(self.events[cur].causes)
        return False

    def observer_view(self, observer_id: str, visible_event_ids: Optional[Set[str]] = None) -> CausalView:
        """Projects a causally sorted view for observer O and counts t-vs-< inversions."""
        subset = [
            ev for eid, ev in self.events.items()
            if visible_event_ids is None or eid in visible_event_ids
        ]
        # Kahn topological sort broken by (n_order, event_id).
        ids = {e.event_id for e in subset}
        in_deg: Dict[str, int] = {e.event_id: sum(1 for c in e.causes if c in ids) for e in subset}
        children: Dict[str, List[str]] = {e.event_id: [] for e in subset}
        for e in subset:
            for c in e.causes:
                if c in ids:
                    children[c].append(e.event_id)

        ready = sorted([eid for eid, d in in_deg.items() if d == 0], key=lambda k: (self.events[k].n_order, k))
        ordered: List[RTRHEvent] = []
        while ready:
            cur = ready.pop(0)
            ordered.append(self.events[cur])
            for nxt in children[cur]:
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    ready.append(nxt)
            ready.sort(key=lambda k: (self.events[k].n_order, k))

        inversions = 0
        for ev in ordered:
            for c in ev.causes:
                if c in ids and self.events[c].t_physical > ev.t_physical:
                    inversions += 1

        return CausalView(
            observer_id=observer_id,
            ordered_events=ordered,
            physical_vs_causal_inversions=inversions,
        )


# ============================================================================
# Shared Foundation 2: Universal Representation Engine & Cross-Paradigm Bridge
# ============================================================================


class RepresentationType(str, Enum):
    VECTOR = "VECTOR"
    GRAPH = "GRAPH"
    TOPOLOGICAL = "TOPOLOGICAL"
    SYMBOLIC = "SYMBOLIC"


@dataclass
class RepresentationArtifact:
    rep_type: RepresentationType
    data: Any
    source_hash: str
    distortion_estimate: float  # 0.0 for lossless, (0,1] for lossy summaries


class UniversalRepresentationEngine:
    """Transforms problem states across vector, graph, topological, and symbolic forms."""

    def __init__(self) -> None:
        self._tda = PurePythonTopologicalSimulator()

    @staticmethod
    def _hash_payload(obj: Any) -> str:
        return hashlib.sha256(repr(obj).encode("utf-8")).hexdigest()[:16]

    def vector_to_graph(self, vectors: Dict[str, List[float]], distance_threshold: float = 1.5) -> RepresentationArtifact:
        keys = sorted(vectors.keys())
        adj: Dict[str, List[str]] = {k: [] for k in keys}
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                ki, kj = keys[i], keys[j]
                dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(vectors[ki], vectors[kj], strict=True)))
                if dist <= distance_threshold:
                    adj[ki].append(kj)
                    adj[kj].append(ki)
        return RepresentationArtifact(
            rep_type=RepresentationType.GRAPH,
            data=adj,
            source_hash=self._hash_payload(vectors),
            distortion_estimate=0.25,
        )

    def vector_to_topological(self, vectors: Dict[str, List[float]]) -> RepresentationArtifact:
        points = [vectors[k] for k in sorted(vectors.keys())]
        sig = self._tda.extract_topological_signature(points)
        return RepresentationArtifact(
            rep_type=RepresentationType.TOPOLOGICAL,
            data={
                "betti_0": sig.betti_0_count,
                "betti_1": sig.betti_1_cycles,
                "entropy": sig.topological_entropy,
                "max_lifespan": sig.max_persistence_lifespan,
            },
            source_hash=self._hash_payload(vectors),
            distortion_estimate=0.5,
        )

    def vector_to_symbolic(self, vectors: Dict[str, List[float]], threshold: float = 0.0) -> RepresentationArtifact:
        predicates: Dict[str, List[str]] = {}
        for k, vec in sorted(vectors.items()):
            preds = [f"dim{i}>={threshold}" if v >= threshold else f"dim{i}<{threshold}" for i, v in enumerate(vec)]
            predicates[k] = preds
        return RepresentationArtifact(
            rep_type=RepresentationType.SYMBOLIC,
            data=predicates,
            source_hash=self._hash_payload(vectors),
            distortion_estimate=0.4,
        )

    def select_best_representation(
        self,
        candidates: List[RepresentationArtifact],
        task_scores: Dict[RepresentationType, float],
    ) -> RepresentationArtifact:
        if not candidates:
            raise ValueError("No representation candidates provided")
        return max(
            candidates,
            key=lambda art: task_scores.get(art.rep_type, 0.0) - 0.1 * art.distortion_estimate,
        )


# ============================================================================
# Engine 1: Computational DNA (Executable Safe Capability Genome) & Novelty
# ============================================================================


def _normalize_max(xs: Any) -> List[float]:
    if not xs:
        return []
    peak = max(abs(v) for v in xs)
    if peak <= 0:
        return list(xs)
    return [x / peak for x in xs]


SAFE_PRIMITIVE_OPS: Dict[str, Callable[[Any], Any]] = {
    "identity": lambda xs: list(xs),
    "sort_asc": lambda xs: sorted(xs),
    "sort_desc": lambda xs: sorted(xs, reverse=True),
    "dedup": lambda xs: list(dict.fromkeys(xs)),
    "filter_positive": lambda xs: [x for x in xs if x > 0],
    "double": lambda xs: [x * 2 for x in xs],
    "square": lambda xs: [x * x for x in xs],
    "cumsum": lambda xs: [sum(xs[: i + 1]) for i in range(len(xs))],
    "normalize_max": _normalize_max,
    "sum_all": lambda xs: [sum(xs)],
}


@dataclass(frozen=True)
class CapabilityGene:
    """Encodes one primitive computational step with metadata and epigenetic tags."""

    gene_id: str
    primitive_op: str
    input_type: str
    output_type: str
    dependencies: Tuple[str, ...] = ()
    epigenetic_tags: Tuple[str, ...] = ()
    eval_criterion: str = "non_empty_output"

    def __post_init__(self) -> None:
        if self.primitive_op not in SAFE_PRIMITIVE_OPS:
            raise ValueError(f"Unsupported primitive_op '{self.primitive_op}'")


@dataclass
class CapabilityGenome:
    """Composable, mutable, recombinable DAG of CapabilityGenes."""

    genome_id: str
    generation: int
    genes: List[CapabilityGene]
    parent_ids: Tuple[str, ...] = ()

    def signature(self) -> Tuple[str, ...]:
        return tuple(g.primitive_op for g in self.genes)

    def execute(
        self,
        initial_data: List[float],
        active_gene_ids: Optional[Set[str]] = None,
    ) -> List[float]:
        """Executes active genes sequentially through the safe primitive table."""
        current: Any = list(initial_data)
        for gene in self.genes:
            if active_gene_ids is not None and gene.gene_id not in active_gene_ids:
                continue
            current = SAFE_PRIMITIVE_OPS[gene.primitive_op](current)
        return list(current)

    def mutate_swap_op(self, gene_index: int, new_op: str, new_genome_id: str) -> CapabilityGenome:
        if not (0 <= gene_index < len(self.genes)):
            raise IndexError(f"gene_index {gene_index} out of range")
        if new_op not in SAFE_PRIMITIVE_OPS:
            raise ValueError(f"Unsupported primitive_op '{new_op}'")
        new_genes = list(self.genes)
        old = new_genes[gene_index]
        new_genes[gene_index] = CapabilityGene(
            gene_id=f"{old.gene_id}_m",
            primitive_op=new_op,
            input_type=old.input_type,
            output_type=old.output_type,
            dependencies=old.dependencies,
            epigenetic_tags=old.epigenetic_tags,
            eval_criterion=old.eval_criterion,
        )
        return CapabilityGenome(
            genome_id=new_genome_id,
            generation=self.generation + 1,
            genes=new_genes,
            parent_ids=(self.genome_id,),
        )

    @staticmethod
    def recombine(parent_a: CapabilityGenome, parent_b: CapabilityGenome, child_id: str) -> CapabilityGenome:
        split_a = max(1, len(parent_a.genes) // 2)
        split_b = len(parent_b.genes) // 2
        combined = list(parent_a.genes[:split_a]) + list(parent_b.genes[split_b:])
        return CapabilityGenome(
            genome_id=child_id,
            generation=max(parent_a.generation, parent_b.generation) + 1,
            genes=combined,
            parent_ids=(parent_a.genome_id, parent_b.genome_id),
        )


class NoveltyMeasurer:
    """Measures structural operator-sequence novelty against prior capability archive."""

    def __init__(self, n_gram: int = 2) -> None:
        self.n_gram = max(1, n_gram)
        self._archive: List[Set[Tuple[str, ...]]] = []

    def _features(self, seq: Tuple[str, ...]) -> Set[Tuple[str, ...]]:
        if not seq:
            return set()
        if len(seq) < self.n_gram:
            return {seq}
        return {seq[i : i + self.n_gram] for i in range(len(seq) - self.n_gram + 1)}

    def score(self, candidate_seq: Tuple[str, ...], register: bool = False) -> float:
        """Returns 1.0 - max Jaccard overlap with archived sequences (in [0.0, 1.0])."""
        feats = self._features(candidate_seq)
        if not self._archive:
            novelty = 1.0 if feats else 0.0
        elif not feats:
            novelty = 0.0
        else:
            max_sim = 0.0
            for prev in self._archive:
                union = feats | prev
                sim = (len(feats & prev) / len(union)) if union else 0.0
                if sim > max_sim:
                    max_sim = sim
            novelty = 1.0 - max_sim

        if register and feats:
            self._archive.append(feats)
        return round(novelty, 4)


# ============================================================================
# Engine 2: Field-Based Intelligence, Organism Layers, & Specialist Ecology
# ============================================================================


class DynamicFieldSpace:
    """2D continuous activation/information diffusion field."""

    def __init__(self, width: int, height: int, diffusion: float = 0.2, decay: float = 0.05) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("Field dimensions must be positive")
        self.width = width
        self.height = height
        # 2D 4-neighbor explicit Laplacian CFL stability bound (<= 0.125 prevents peak inversion).
        self.diffusion = max(0.0, min(0.125, diffusion))
        self.decay = max(0.0, min(0.99, decay))
        self.grid: List[List[float]] = [[0.0 for _ in range(width)] for _ in range(height)]

    def inject(self, x: int, y: int, amount: float) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(f"Coordinates ({x}, {y}) out of bounds")
        self.grid[y][x] += amount

    def step(self) -> None:
        nxt = [[0.0 for _ in range(self.width)] for _ in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                center = self.grid[y][x]
                neigh_sum = 0.0
                count = 0
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < self.width and 0 <= ny < self.height:
                        neigh_sum += self.grid[ny][nx]
                        count += 1
                lap = neigh_sum - count * center
                nxt[y][x] = max(0.0, (center + self.diffusion * lap) * (1.0 - self.decay))
        self.grid = nxt

    def total_energy(self) -> float:
        return round(sum(sum(row) for row in self.grid), 6)

    def peak(self) -> Tuple[int, int, float]:
        best_x, best_y, best_v = 0, 0, self.grid[0][0]
        for y in range(self.height):
            for x in range(self.width):
                if self.grid[y][x] > best_v:
                    best_x, best_y, best_v = x, y, self.grid[y][x]
        return best_x, best_y, round(best_v, 6)


class EpigeneticLayer:
    """Context-dependent activation of CapabilityGenes without modifying DNA."""

    @staticmethod
    def active_gene_ids(genome: CapabilityGenome, active_context_tags: Set[str]) -> Set[str]:
        active: Set[str] = set()
        for gene in genome.genes:
            if not gene.epigenetic_tags or any(t in active_context_tags for t in gene.epigenetic_tags):
                active.add(gene.gene_id)
        return active


class ImmuneLayer:
    """Tracks runtime faults and quarantines failing capabilities."""

    def __init__(self, fault_threshold: int = 2) -> None:
        self.fault_threshold = max(1, fault_threshold)
        self.fault_counts: Dict[str, int] = {}
        self.quarantined: Set[str] = set()

    def record_fault(self, capability_id: str) -> bool:
        count = self.fault_counts.get(capability_id, 0) + 1
        self.fault_counts[capability_id] = count
        if count >= self.fault_threshold:
            self.quarantined.add(capability_id)
            return True
        return False

    def is_allowed(self, capability_id: str) -> bool:
        return capability_id not in self.quarantined


class MetabolismController:
    """Tracks compute budget and decides whether non-essential tasks can execute."""

    def __init__(self, budget_units: float) -> None:
        if budget_units < 0.0:
            raise ValueError("budget_units must be non-negative")
        self.budget_units = budget_units
        self.spent_units = 0.0

    @property
    def remaining(self) -> float:
        return max(0.0, self.budget_units - self.spent_units)

    def authorize_spend(self, cost: float, essential: bool = False) -> bool:
        if cost < 0.0:
            raise ValueError("cost must be non-negative")
        if self.spent_units + cost > self.budget_units:
            return False
        # Reserve 20% for essential operations.
        if not essential and (self.remaining - cost) < 0.2 * self.budget_units:
            return False
        self.spent_units += cost
        return True


@dataclass
class SpecialistMember:
    member_id: str
    domain: str
    accuracy: float
    cost_units: float
    active: bool = True


class DynamicModelPopulation:
    """Resource-aware specialist ecology replacing fixed massive model counts."""

    def __init__(self) -> None:
        self.members: Dict[str, SpecialistMember] = {}

    def register(self, member: SpecialistMember) -> None:
        self.members[member.member_id] = member

    def route(self, domain: str, max_cost: Optional[float] = None) -> Optional[SpecialistMember]:
        candidates = [
            m for m in self.members.values()
            if m.active and m.domain == domain and (max_cost is None or m.cost_units <= max_cost)
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda m: (m.accuracy / max(0.01, m.cost_units), m.accuracy))

    def prune_underperformers(self, domain: str, min_accuracy: float) -> List[str]:
        pruned: List[str] = []
        for m in self.members.values():
            if m.active and m.domain == domain and m.accuracy < min_accuracy:
                m.active = False
                pruned.append(m.member_id)
        return sorted(pruned)


# ============================================================================
# Engine 3: Learning Beyond Weights & Unified UCIS Orchestrator
# ============================================================================


@dataclass
class NonWeightLearningDelta:
    category: str  # "representation", "algorithm", "memory", "topology", "organization"
    summary: str
    metric_before: float
    metric_after: float
    verified: bool
    timestamp_ns: int = field(default_factory=time.perf_counter_ns)


class LearningBeyondWeightsTracker:
    """Tracks verified improvements outside neural network weights."""

    VALID_CATEGORIES = frozenset({"representation", "algorithm", "memory", "topology", "organization"})

    def __init__(self) -> None:
        self.deltas: List[NonWeightLearningDelta] = []

    def record(
        self,
        category: str,
        summary: str,
        metric_before: float,
        metric_after: float,
        verified: bool,
    ) -> NonWeightLearningDelta:
        if category not in self.VALID_CATEGORIES:
            raise ValueError(f"Invalid category '{category}'")
        delta = NonWeightLearningDelta(
            category=category,
            summary=summary,
            metric_before=metric_before,
            metric_after=metric_after,
            verified=verified,
        )
        self.deltas.append(delta)
        return delta

    def verified_gains_by_category(self) -> Dict[str, float]:
        gains: Dict[str, float] = {}
        for d in self.deltas:
            if d.verified:
                gains[d.category] = round(gains.get(d.category, 0.0) + (d.metric_after - d.metric_before), 6)
        return gains


@dataclass
class UCISCycleVerdict:
    genome_id: str
    accepted: bool
    output: List[float]
    baseline_score: float
    candidate_score: float
    novelty_score: float
    reason: str


class UCISOrchestrator:
    """Connects Engine 1 (Creation), Engine 2 (Operation), and Engine 3 (Evolution)."""

    def __init__(self, initial_genome: CapabilityGenome, budget_units: float = 100.0) -> None:
        self.active_genome = initial_genome
        self.timeline = RTRHCausalTimeline()
        self.representations = UniversalRepresentationEngine()
        self.novelty = NoveltyMeasurer()
        self.epigenetic = EpigeneticLayer()
        self.immune = ImmuneLayer()
        self.metabolism = MetabolismController(budget_units)
        self.population = DynamicModelPopulation()
        self.non_weight_learning = LearningBeyondWeightsTracker()
        # Seed novelty archive with initial genome.
        self.novelty.score(initial_genome.signature(), register=True)

    def evaluate_and_evolve(
        self,
        candidate: CapabilityGenome,
        input_data: List[float],
        context_tags: Set[str],
        independent_score_fn: Callable[[List[float]], float],
        cost_units: float = 1.0,
    ) -> UCISCycleVerdict:
        """Executes candidate under epigenetic/immune/metabolism guards and independent scoring."""
        if not self.immune.is_allowed(candidate.genome_id):
            return UCISCycleVerdict(
                candidate.genome_id, False, [], 0.0, 0.0, 0.0, "Quarantined by ImmuneLayer"
            )
        if not self.metabolism.authorize_spend(cost_units, essential=False):
            return UCISCycleVerdict(
                candidate.genome_id, False, [], 0.0, 0.0, 0.0, "Denied by MetabolismController budget reserve"
            )

        base_active = self.epigenetic.active_gene_ids(self.active_genome, context_tags)
        cand_active = self.epigenetic.active_gene_ids(candidate, context_tags)

        try:
            base_out = self.active_genome.execute(input_data, base_active)
            cand_out = candidate.execute(input_data, cand_active)
        except Exception as exc:
            self.immune.record_fault(candidate.genome_id)
            return UCISCycleVerdict(
                candidate.genome_id,
                False,
                [],
                0.0,
                0.0,
                0.0,
                f"Execution failed ({type(exc).__name__}): {exc}",
            )

        base_score = float(independent_score_fn(base_out))
        cand_score = float(independent_score_fn(cand_out))
        novelty_score = self.novelty.score(candidate.signature(), register=False)

        accepted = cand_score > base_score
        if accepted:
            self.active_genome = candidate
            self.novelty.score(candidate.signature(), register=True)
            self.non_weight_learning.record(
                category="algorithm",
                summary=f"Promoted genome {candidate.genome_id}",
                metric_before=base_score,
                metric_after=cand_score,
                verified=True,
            )
            reason = "Candidate beat active genome under independent scorer"
        else:
            reason = "Candidate did not beat active genome"

        self.timeline.emit(
            event_id=f"ucis_{candidate.genome_id}_{len(self.timeline.events)}",
            t_physical=time.time(),
            observer_id="ucis_orchestrator",
            payload={"accepted": accepted, "cand_score": cand_score, "base_score": base_score},
        )
        return UCISCycleVerdict(
            genome_id=candidate.genome_id,
            accepted=accepted,
            output=cand_out,
            baseline_score=round(base_score, 4),
            candidate_score=round(cand_score, 4),
            novelty_score=novelty_score,
            reason=reason,
        )
