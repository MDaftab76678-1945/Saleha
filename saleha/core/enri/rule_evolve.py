"""RuleEvolve + Self-Improvement Memory (SIM) Harness Evolution Engine.

Combines 2026 RuleEvolve (dynamic evolutionary optimization of agent rule/prompt sets
balancing accuracy vs. token/code bloat) with SIM (persistent SQLite memory of which
harness mutations resolved which failure clusters), strictly gated by held-out tasks.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class HarnessRuleVariant:
    """Versioned agent harness configuration & instruction directives."""

    rule_id: str
    name: str
    directives: tuple[str, ...]
    cpg_hop_depth: int = 2
    token_budget: int = 1400
    use_thinking: bool = False
    parent_id: str | None = None

    @property
    def prompt_text(self) -> str:
        return "\n".join(f"- {d}" for d in self.directives)

    @property
    def rule_hash(self) -> str:
        payload = json.dumps(
            {
                "directives": self.directives,
                "cpg_hop_depth": self.cpg_hop_depth,
                "token_budget": self.token_budget,
                "use_thinking": self.use_thinking,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class HarnessEvalScore:
    """Measured train + held-out fitness for a harness rule variant."""

    rule_id: str
    train_pass_rate: float
    heldout_pass_rate: float
    avg_tokens: float
    avg_code_lines: float
    utility: float
    failure_clusters: tuple[str, ...] = ()


@dataclass(frozen=True)
class RuleEvolutionReport:
    """Complete audit report of a RuleEvolve + SIM optimization run."""

    initial_rule_id: str
    promoted_rule: HarnessRuleVariant
    promoted: bool
    initial_score: HarnessEvalScore
    final_score: HarnessEvalScore
    generations_run: int
    pool_history: tuple[HarnessEvalScore, ...] = field(default_factory=tuple)


class SelfImprovementMemory:
    """Persistent SQLite ledger recording harness mutations and observed outcomes."""

    def __init__(self, db_path: Path | None = None) -> None:
        default_path = Path.home() / ".saleha" / "sim_harness.db"
        self.db_path = Path(db_path) if db_path is not None else default_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sim_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    failure_cluster TEXT NOT NULL,
                    rule_id TEXT NOT NULL,
                    rule_hash TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    train_pass REAL NOT NULL,
                    heldout_pass REAL NOT NULL,
                    avg_tokens REAL NOT NULL,
                    utility REAL NOT NULL,
                    promoted INTEGER NOT NULL
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def record_outcome(
        self,
        *,
        failure_cluster: str,
        variant: HarnessRuleVariant,
        score: HarnessEvalScore,
        rationale: str,
        promoted: bool,
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO sim_records (
                    created_at, failure_cluster, rule_id, rule_hash, rationale,
                    train_pass, heldout_pass, avg_tokens, utility, promoted
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(),
                    failure_cluster,
                    variant.rule_id,
                    variant.rule_hash,
                    rationale,
                    float(score.train_pass_rate),
                    float(score.heldout_pass_rate),
                    float(score.avg_tokens),
                    float(score.utility),
                    1 if promoted else 0,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def recall_best_for_cluster(
        self,
        failure_cluster: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Retrieve highest-utility promoted harness lessons matching a failure cluster."""
        conn = self._connect()
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT failure_cluster, rule_id, rationale, train_pass,
                       heldout_pass, avg_tokens, utility, promoted
                FROM sim_records
                WHERE failure_cluster = ? AND promoted = 1
                ORDER BY utility DESC, heldout_pass DESC
                LIMIT ?
                """,
                (failure_cluster, max(1, int(limit))),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def compute_rule_utility(
    *,
    train_pass_rate: float,
    heldout_pass_rate: float,
    avg_tokens: float,
    avg_code_lines: float,
    token_penalty_weight: float = 0.05,
    bloat_penalty_weight: float = 0.02,
) -> float:
    """Multi-objective utility balancing held-out pass rate against token & code bloat."""
    token_term = min(1.0, max(0.0, avg_tokens) / 4000.0) * token_penalty_weight
    bloat_term = min(1.0, max(0.0, avg_code_lines) / 250.0) * bloat_penalty_weight
    raw = (0.75 * heldout_pass_rate) + (0.25 * train_pass_rate) - token_term - bloat_term
    return round(raw, 4)


def default_harness_mutator(
    variant: HarnessRuleVariant,
    failure_clusters: Sequence[str],
    generation: int,
) -> list[tuple[str, HarnessRuleVariant]]:
    """Deterministic RuleEvolve mutation operators when no custom LLM mutator is supplied."""
    mutations: list[tuple[str, HarnessRuleVariant]] = []
    seen_hashes = {variant.rule_hash}

    candidates_spec: list[tuple[str, dict[str, Any]]] = [
        (
            "tighten_token_budget_no_think",
            {
                "directives": variant.directives
                + ("Keep context sliced to direct callers/callees under token budget.",),
                "token_budget": max(800, variant.token_budget - 200),
                "use_thinking": False,
            },
        ),
        (
            "expand_cpg_depth_and_edge_guards",
            {
                "directives": variant.directives
                + ("Check empty, null, duplicate, and boundary inputs before returning.",),
                "cpg_hop_depth": min(4, variant.cpg_hop_depth + 1),
            },
        ),
    ]
    if failure_clusters:
        cluster_tag = failure_clusters[0]
        candidates_spec.append(
            (
                f"cluster_guard_{cluster_tag}",
                {
                    "directives": variant.directives
                    + (f"Explicitly guard regression cluster: {cluster_tag}.",),
                },
            )
        )

    for idx, (rationale, overrides) in enumerate(candidates_spec, start=1):
        cand = HarnessRuleVariant(
            rule_id=f"{variant.rule_id}-g{generation}m{idx}",
            name=f"{variant.name} [{rationale}]",
            directives=tuple(overrides.get("directives", variant.directives)),
            cpg_hop_depth=int(overrides.get("cpg_hop_depth", variant.cpg_hop_depth)),
            token_budget=int(overrides.get("token_budget", variant.token_budget)),
            use_thinking=bool(overrides.get("use_thinking", variant.use_thinking)),
            parent_id=variant.rule_id,
        )
        if cand.rule_hash not in seen_hashes:
            seen_hashes.add(cand.rule_hash)
            mutations.append((rationale, cand))
    return mutations


class RuleEvolveEngine:
    """Rule pool optimizer with strict held-out gating and SIM memory persistence."""

    def __init__(self, sim_memory: SelfImprovementMemory | None = None) -> None:
        self.sim = sim_memory or SelfImprovementMemory()

    def evolve(
        self,
        *,
        baseline: HarnessRuleVariant,
        evaluator_fn: Callable[
            [HarnessRuleVariant], tuple[float, float, float, float, Sequence[str]]
        ],
        mutator_fn: (
            Callable[
                [HarnessRuleVariant, Sequence[str], int],
                Sequence[tuple[str, HarnessRuleVariant]],
            ]
            | None
        ) = None,
        generations: int = 2,
    ) -> RuleEvolutionReport:
        """Evolve harness rules across `generations`, promoting only held-out verified wins.

        `evaluator_fn(variant)` must return:
        `(train_pass_rate, heldout_pass_rate, avg_tokens, avg_code_lines, failure_clusters)`
        where pass rates are in `[0.0, 1.0]`.
        """
        mutate = mutator_fn or default_harness_mutator

        def _score(v: HarnessRuleVariant) -> HarnessEvalScore:
            tr, ho, toks, lines, clusters = evaluator_fn(v)
            util = compute_rule_utility(
                train_pass_rate=float(tr),
                heldout_pass_rate=float(ho),
                avg_tokens=float(toks),
                avg_code_lines=float(lines),
            )
            return HarnessEvalScore(
                rule_id=v.rule_id,
                train_pass_rate=round(float(tr), 4),
                heldout_pass_rate=round(float(ho), 4),
                avg_tokens=round(float(toks), 2),
                avg_code_lines=round(float(lines), 2),
                utility=util,
                failure_clusters=tuple(clusters),
            )

        initial_score = _score(baseline)
        best_variant = baseline
        best_score = initial_score
        history: list[HarnessEvalScore] = [initial_score]
        promoted_any = False

        for gen in range(1, max(1, generations) + 1):
            candidates = list(mutate(best_variant, best_score.failure_clusters, gen))
            if not candidates:
                break
            for rationale, cand in candidates:
                cand_score = _score(cand)
                history.append(cand_score)
                # Strict anti-overfit gate: held-out pass rate must NOT regress,
                # and overall utility must strictly beat current best.
                passes_gate = (
                    cand_score.heldout_pass_rate >= best_score.heldout_pass_rate
                    and cand_score.utility > best_score.utility
                )
                cluster = (
                    best_score.failure_clusters[0]
                    if best_score.failure_clusters
                    else "general"
                )
                self.sim.record_outcome(
                    failure_cluster=cluster,
                    variant=cand,
                    score=cand_score,
                    rationale=rationale,
                    promoted=passes_gate,
                )
                if passes_gate:
                    best_variant = cand
                    best_score = cand_score
                    promoted_any = True

        return RuleEvolutionReport(
            initial_rule_id=baseline.rule_id,
            promoted_rule=best_variant,
            promoted=promoted_any,
            initial_score=initial_score,
            final_score=best_score,
            generations_run=max(1, generations),
            pool_history=tuple(history),
        )
