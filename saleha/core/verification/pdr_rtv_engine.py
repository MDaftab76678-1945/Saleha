"""Bounded Micro-PDR, Recursive Tournament Voting (RTV), and Typed Context Compaction.

Built specifically so small local models (such as 3B/4B Ollama runtimes) can solve
long-horizon coding and repair tasks without triggering the "Compaction Cliff":
- TypedCompactor pins safety constraints, error traces, test failures, and exact commands
  verbatim while trimming lower-priority narrative prose to fit tight token budgets.
- MicroPDREngine executes Parallel -> Distill -> Refine cycles in isolated temp sandboxes.
- recursive_tournament_vote ranks rollouts using physical test execution, AST quality,
  and Minimal Description Length (code conciseness) rather than raw heuristics alone.
"""

from __future__ import annotations

import ast
import hashlib
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from saleha.core.verification.quality_guard import QualityGuard, quality_guard

TraceKind = Literal["constraint", "error_trace", "test_failure", "command", "prose"]

# Higher number = protected against compaction cliff pruning.
_KIND_PRIORITY: dict[TraceKind, int] = {
    "constraint": 100,
    "test_failure": 90,
    "error_trace": 80,
    "command": 70,
    "prose": 10,
}


@dataclass(frozen=True)
class TraceItem:
    """Single typed trace entry in a long-horizon coding session."""

    kind: TraceKind
    text: str
    source: str = ""


@dataclass(frozen=True)
class CompactionReport:
    """Result of typed context compaction with pinned invariant tracking."""

    compacted_text: str
    estimated_tokens: int
    retained_count: int
    dropped_count: int
    pinned_constraints_total: int
    pinned_constraints_kept: int
    constraints_manifest_sha256: str


class TypedCompactor:
    """Category-aware context compactor preventing the Compaction Cliff."""

    def __init__(self, chars_per_token: int = 4) -> None:
        self.chars_per_token = max(1, chars_per_token)

    def estimate_tokens(self, text: str) -> int:
        if not text:
            return 0
        return max(1, (len(text) + self.chars_per_token - 1) // self.chars_per_token)

    def compact(
        self,
        items: Sequence[TraceItem],
        token_budget: int = 1200,
    ) -> CompactionReport:
        """Compact trace items within `token_budget` while pinning constraints & errors."""
        budget = max(32, token_budget)
        max_chars = budget * self.chars_per_token

        constraints = [it for it in items if it.kind == "constraint" and it.text.strip()]
        manifest_src = "\n".join(c.text.strip() for c in constraints)
        manifest_hash = hashlib.sha256(manifest_src.encode("utf-8")).hexdigest()[:16]

        indexed = [
            (idx, it)
            for idx, it in enumerate(items)
            if (it.text or "").strip()
        ]
        # Order by priority descending, preserving recency among same priority.
        prioritized = sorted(
            indexed,
            key=lambda pair: (_KIND_PRIORITY.get(pair[1].kind, 0), pair[0]),
            reverse=True,
        )

        chosen: list[tuple[int, TraceItem, str]] = []
        used_chars = 0
        dropped = 0
        constraints_kept = 0

        for idx, item in prioritized:
            line = self._format_item(item)
            needed = len(line) + 1
            if used_chars + needed <= max_chars:
                chosen.append((idx, item, line))
                used_chars += needed
                if item.kind == "constraint":
                    constraints_kept += 1
            elif item.kind in ("constraint", "test_failure", "error_trace"):
                # Try bounded tail-preserving truncation for critical traces before dropping.
                remaining = max_chars - used_chars
                if remaining >= 48:
                    clipped = line[: remaining - 15] + " ...[clipped]"
                    chosen.append((idx, item, clipped))
                    used_chars += len(clipped) + 1
                    if item.kind == "constraint":
                        constraints_kept += 1
                else:
                    dropped += 1
            else:
                dropped += 1

        # Restore original chronological order for LLM readability.
        chosen.sort(key=lambda triple: triple[0])
        compacted = "\n".join(triple[2] for triple in chosen)
        return CompactionReport(
            compacted_text=compacted,
            estimated_tokens=self.estimate_tokens(compacted),
            retained_count=len(chosen),
            dropped_count=dropped,
            pinned_constraints_total=len(constraints),
            pinned_constraints_kept=constraints_kept,
            constraints_manifest_sha256=manifest_hash,
        )

    @staticmethod
    def _format_item(item: TraceItem) -> str:
        prefix = f"[{item.kind.upper()}"
        if item.source:
            prefix += f" {item.source}"
        prefix += "]"
        clean = " ".join(item.text.strip().splitlines())
        return f"{prefix} {clean}"


@dataclass(frozen=True)
class ContextEdge:
    """Directed dependency edge retained across compacted reasoning turns (ReCAP)."""

    source_node: str
    target_node: str
    relation: str
    importance: float = 1.0


class ReCAPContextGraph:
    """Persistent dependency graph coupling compacted constraints, errors, and repairs."""

    def __init__(self, compactor: TypedCompactor | None = None) -> None:
        self.compactor = compactor or TypedCompactor()
        self.nodes: dict[str, TraceItem] = {}
        self.edges: list[ContextEdge] = []

    def add_node(self, node_id: str, item: TraceItem) -> None:
        if not node_id:
            raise ValueError("node_id must be non-empty")
        self.nodes[node_id] = item

    def link(
        self,
        source_node: str,
        target_node: str,
        relation: str = "depends_on",
        importance: float = 1.0,
    ) -> None:
        if source_node not in self.nodes or target_node not in self.nodes:
            raise KeyError("Both source_node and target_node must exist in graph")
        self.edges.append(
            ContextEdge(
                source_node=source_node,
                target_node=target_node,
                relation=relation,
                importance=max(0.0, min(1.0, float(importance))),
            )
        )

    def dependencies_for(self, node_id: str) -> tuple[ContextEdge, ...]:
        return tuple(
            e for e in self.edges if e.source_node == node_id or e.target_node == node_id
        )

    def compact_with_dependencies(
        self,
        token_budget: int = 1200,
    ) -> tuple[CompactionReport, tuple[ContextEdge, ...]]:
        """Compact all nodes under budget while preserving dependency edges to retained nodes."""
        ordered_items = list(self.nodes.values())
        report = self.compactor.compact(ordered_items, token_budget=token_budget)
        retained_texts = set(report.compacted_text.splitlines())
        kept_ids = {
            nid
            for nid, it in self.nodes.items()
            if self.compactor._format_item(it) in retained_texts
            or it.kind in ("constraint", "test_failure", "error_trace")
            and it.text.strip()[:24] in report.compacted_text
        }
        active_edges = tuple(
            e for e in self.edges if e.source_node in kept_ids and e.target_node in kept_ids
        )
        return report, active_edges


@dataclass(frozen=True)
class RolloutDigest:
    """Verified sandbox evaluation summary for a single candidate rollout."""

    rollout_id: str
    round_index: int
    strategy: str
    code: str
    passed: bool
    exit_code: int
    ast_valid: bool
    quality_score: float
    line_count: int
    duration_ms: float
    failure_signature: str = ""
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class MicroPDRResult:
    """Outcome of a bounded Parallel-Distill-Refine + RTV execution."""

    passed: bool
    winner: RolloutDigest | None
    rounds_run: int
    total_rollouts: int
    distilled_workspace: str
    all_rollouts: tuple[RolloutDigest, ...] = field(default_factory=tuple)


def _rank_key(r: RolloutDigest) -> tuple[int, int, float, int]:
    """Deterministic tournament comparator (higher tuple wins).

    Priority:
    1. Verified passing test execution (`passed=True` beats any non-passing run).
    2. Valid AST syntax.
    3. Higher AST/security quality score.
    4. Shorter concise implementation (negative line count).
    """
    return (
        1 if r.passed else 0,
        1 if r.ast_valid else 0,
        round(r.quality_score, 2),
        -r.line_count,
    )


def recursive_tournament_vote(
    rollouts: Sequence[RolloutDigest],
    group_size: int = 2,
    tiebreak_fn: Callable[[RolloutDigest, RolloutDigest], int] | None = None,
) -> RolloutDigest | None:
    """Run Recursive Tournament Voting (RTV) across evaluated rollout digests.

    `tiebreak_fn(a, b)` is consulted only when `_rank_key(a) == _rank_key(b)`:
    return >= 0 to pick `a`, < 0 to pick `b`.
    """
    if not rollouts:
        return None
    bracket: list[RolloutDigest] = list(rollouts)
    step = max(2, group_size)

    while len(bracket) > 1:
        next_round: list[RolloutDigest] = []
        for idx in range(0, len(bracket), step):
            chunk = bracket[idx : idx + step]
            champ = chunk[0]
            for contender in chunk[1:]:
                k_champ = _rank_key(champ)
                k_cont = _rank_key(contender)
                if k_cont > k_champ or (
                    k_cont == k_champ
                    and tiebreak_fn is not None
                    and tiebreak_fn(champ, contender) < 0
                ):
                    champ = contender
            next_round.append(champ)
        bracket = next_round
    return bracket[0]


class MicroPDREngine:
    """Parallel -> Distill (Typed Compaction) -> Refine solver for bounded SLMs."""

    def __init__(
        self,
        guard: QualityGuard | None = None,
        compactor: TypedCompactor | None = None,
        timeout_s: float = 10.0,
    ) -> None:
        self.guard = guard or quality_guard
        self.compactor = compactor or TypedCompactor()
        self.timeout_s = max(1.0, float(timeout_s))

    def evaluate_candidate(
        self,
        *,
        rollout_id: str,
        round_index: int,
        strategy: str,
        module_name: str,
        candidate_code: str,
        test_code: str,
    ) -> RolloutDigest:
        """Execute a candidate inside an isolated temp directory against `test_code`."""
        clean = (candidate_code or "").strip()
        if not clean:
            return RolloutDigest(
                rollout_id=rollout_id,
                round_index=round_index,
                strategy=strategy,
                code="",
                passed=False,
                exit_code=-1,
                ast_valid=False,
                quality_score=0.0,
                line_count=0,
                duration_ms=0.0,
                failure_signature="empty candidate code",
            )

        line_count = sum(1 for ln in clean.splitlines() if ln.strip())
        ast_valid = True
        try:
            ast.parse(clean)
        except SyntaxError:
            ast_valid = False
        q_report = self.guard.check_code(clean)
        if not ast_valid:
            return RolloutDigest(
                rollout_id=rollout_id,
                round_index=round_index,
                strategy=strategy,
                code=clean,
                passed=False,
                exit_code=-1,
                ast_valid=False,
                quality_score=float(q_report.quality_score),
                line_count=line_count,
                duration_ms=0.0,
                failure_signature="syntax_error",
            )

        t0 = time.perf_counter_ns()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / f"{module_name}.py").write_text(clean + "\n", encoding="utf-8")
            (root / f"test_{module_name}.py").write_text(test_code + "\n", encoding="utf-8")
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", f"test_{module_name}.py", "-q"],
                    cwd=str(root),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout_s,
                    check=False,
                )
                exit_code = int(proc.returncode)
                stdout = (proc.stdout or "").strip()
                stderr = (proc.stderr or "").strip()
            except subprocess.TimeoutExpired:
                exit_code = -2
                stdout = ""
                stderr = f"TimeoutExpired after {self.timeout_s:.1f}s"
        elapsed_ms = round((time.perf_counter_ns() - t0) / 1_000_000.0, 2)

        passed = exit_code == 0
        failure_sig = ""
        if not passed:
            combined = "\n".join(part for part in (stderr, stdout) if part)
            tail = [ln.strip() for ln in combined.splitlines() if ln.strip()]
            failure_sig = tail[-1][:220] if tail else f"exit_code={exit_code}"

        return RolloutDigest(
            rollout_id=rollout_id,
            round_index=round_index,
            strategy=strategy,
            code=clean,
            passed=passed,
            exit_code=exit_code,
            ast_valid=ast_valid,
            quality_score=float(q_report.quality_score),
            line_count=line_count,
            duration_ms=elapsed_ms,
            failure_signature=failure_sig,
            stdout=stdout[:800],
            stderr=stderr[:800],
        )

    def distill_round(
        self,
        goal: str,
        constraints: Sequence[str],
        rollouts: Sequence[RolloutDigest],
        token_budget: int = 1000,
    ) -> str:
        """Distill a round's results using TypedCompactor without dropping constraints."""
        items: list[TraceItem] = [
            TraceItem(kind="constraint", text=f"Goal: {goal}", source="task"),
        ]
        for idx, rule in enumerate(constraints, start=1):
            items.append(TraceItem(kind="constraint", text=rule, source=f"rule-{idx}"))

        for r in rollouts:
            if r.passed:
                items.append(
                    TraceItem(
                        kind="prose",
                        text=f"{r.rollout_id} ({r.strategy}) PASSED quality={r.quality_score:.1f}",
                        source="pass",
                    )
                )
            else:
                items.append(
                    TraceItem(
                        kind="test_failure",
                        text=(
                            f"{r.rollout_id} ({r.strategy}) exit={r.exit_code} "
                            f"err={r.failure_signature}"
                        ),
                        source=f"r{r.round_index}",
                    )
                )

        report = self.compactor.compact(items, token_budget=token_budget)
        return report.compacted_text

    def solve(
        self,
        *,
        goal: str,
        module_name: str,
        test_code: str,
        initial_candidates: Sequence[tuple[str, str]],
        refiner_fn: Callable[[str, int], Sequence[tuple[str, str]]] | None = None,
        constraints: Sequence[str] = (),
        max_rounds: int = 2,
        token_budget: int = 1000,
        tiebreak_fn: Callable[[RolloutDigest, RolloutDigest], int] | None = None,
    ) -> MicroPDRResult:
        """Execute Parallel -> Distill -> Refine cycles and pick winner via RTV."""
        all_rollouts: list[RolloutDigest] = []
        current_batch: list[tuple[str, str]] = list(initial_candidates)
        distilled = ""
        rounds_executed = 0

        for round_idx in range(1, max(1, max_rounds) + 1):
            rounds_executed = round_idx
            round_digests: list[RolloutDigest] = []
            for cand_idx, (strategy, code) in enumerate(current_batch, start=1):
                digest = self.evaluate_candidate(
                    rollout_id=f"R{round_idx}-C{cand_idx}",
                    round_index=round_idx,
                    strategy=strategy,
                    module_name=module_name,
                    candidate_code=code,
                    test_code=test_code,
                )
                round_digests.append(digest)
                all_rollouts.append(digest)

            distilled = self.distill_round(
                goal=goal,
                constraints=constraints,
                rollouts=all_rollouts,
                token_budget=token_budget,
            )

            winner_so_far = recursive_tournament_vote(round_digests, tiebreak_fn=tiebreak_fn)
            if winner_so_far is not None and winner_so_far.passed:
                break
            if round_idx >= max_rounds or refiner_fn is None:
                break

            refined = list(refiner_fn(distilled, round_idx + 1))
            if not refined:
                break
            current_batch = refined

        overall_winner = recursive_tournament_vote(all_rollouts, tiebreak_fn=tiebreak_fn)
        passed = bool(overall_winner is not None and overall_winner.passed)
        return MicroPDRResult(
            passed=passed,
            winner=overall_winner,
            rounds_run=rounds_executed,
            total_rollouts=len(all_rollouts),
            distilled_workspace=distilled,
            all_rollouts=tuple(all_rollouts),
        )
