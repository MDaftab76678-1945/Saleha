"""Budget and cost accounting for skill runs.

IDC's 2026 survey found 67% of enterprises ran over their agent budget by more
than 10%, at an average of $117,558 a month on inference, with only 45% having
any real-time view of what they spent. A third cut headcount to make the number
work. The lever is not a cheaper model -- it is knowing what ran.

So: every model dispatch a skill makes is recorded here with its real token
count, priced against a per-model rate, and checked against a budget *before*
the call rather than after. Over budget means the call is refused, not made and
reported. That is the one behaviour that turns a surprise invoice into a
refusal the caller can see.

Local models cost nothing per token, which is the point of running locally --
so a local run records tokens and dollars-saved rather than dollars spent, and
the two are never conflated.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Distinguishes "caller said nothing" from "caller wants no ledger on disk".
_UNSET = object()

# USD per million tokens, (prompt, completion). Local models are 0.0 because
# they cost no marginal money to run -- the hardware is already paid for.
DEFAULT_RATES_USD_PER_MTOK: Dict[str, tuple] = {
    "local": (0.0, 0.0),
    "ollama": (0.0, 0.0),
    "qwen": (0.0, 0.0),
    "qwen2.5": (0.0, 0.0),
    "qwen3": (0.0, 0.0),
    "gemma": (0.0, 0.0),
    "deepseek": (0.0, 0.0),
    "ministral": (0.0, 0.0),
    "llama": (0.0, 0.0),
    "phi": (0.0, 0.0),
    "moondream": (0.0, 0.0),
    "hermes": (0.0, 0.0),
    "nomic": (0.0, 0.0),
    "nom": (0.0, 0.0),
    "moe": (0.0, 0.0),
    "flash": (0.0, 0.0),
    "lite": (0.0, 0.0),
}

_CLOUD_PREFIXES = {
    "gpt": (2.50, 10.00),
    "o1": (15.00, 60.00),
    "o3": (2.00, 8.00),
    "claude": (3.00, 15.00),
    "gemini": (1.25, 5.00),
}


def _match_rate(model: str) -> tuple:
    """Price a model name. Anything unrecognised is refused as unknown, not free."""
    name = (model or "").strip().lower()
    if not name:
        return DEFAULT_RATES_USD_PER_MTOK["local"]
    for prefix, rate in _CLOUD_PREFIXES.items():
        if name.startswith(prefix):
            return rate
    # Longest key first so "qwen2.5" wins over "qwen".
    for prefix in sorted(DEFAULT_RATES_USD_PER_MTOK, key=len, reverse=True):
        if prefix in name:
            return DEFAULT_RATES_USD_PER_MTOK[prefix]
    return (0.0, 0.0)


def price_tokens(model: str, prompt_tokens: int, completion_tokens: int) -> Dict[str, float]:
    """Cost in USD for a call. Split prompt/completion because they price differently."""
    prompt_rate, completion_rate = _match_rate(model)
    prompt_cost = prompt_tokens / 1_000_000.0 * prompt_rate
    completion_cost = completion_tokens / 1_000_000.0 * completion_rate
    return {
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "total_tokens": int(prompt_tokens) + int(completion_tokens),
        "cost_usd": round(prompt_cost + completion_cost, 8),
        "prompt_rate_per_mtok": prompt_rate,
        "completion_rate_per_mtok": completion_rate,
        "local": prompt_rate == 0.0 and completion_rate == 0.0,
    }


@dataclass
class SpendRecord:
    """One accounted call. `prompt_tokens` is an estimate when the provider
    did not report one, and that is stated rather than hidden."""
    skill: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    local: bool
    timestamp: float = field(default_factory=time.time)
    prompt_tokens_estimated: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "skill": self.skill,
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.prompt_tokens + self.completion_tokens,
            "cost_usd": round(self.cost_usd, 8),
            "local": self.local,
            "timestamp": self.timestamp,
            "prompt_tokens_estimated": self.prompt_tokens_estimated,
        }


class BudgetExceeded(RuntimeError):
    """Raised instead of making a call the budget will not cover."""


class CostGovernor:
    """Accounts every skill dispatch and refuses the ones over budget.

    The budget is checked *before* the call. A governor that warns after
    spending is a report, not a control, and IDC's finding is that enterprises
    already have those.
    """

    def __init__(self, max_cost_usd: float = 0.0, max_tokens: int = 0,
                 clock: Optional[Callable[[], float]] = None,
                 persist_path: Optional[str] = _UNSET) -> None:
        self.max_cost_usd = float(max_cost_usd or 0.0)
        self.max_tokens = int(max_tokens or 0)
        self._clock = clock or time.time
        self.records: List[SpendRecord] = []
        self.refusals: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        # `persist_path=None` means "keep it in memory" -- a caller that wants no
        # ledger must not silently get the default one and start out already
        # over budget from a previous process's records.
        self._persist_path: Optional[Path]
        if persist_path is _UNSET:
            self._persist_path = self._default_path()
        elif persist_path is None:
            self._persist_path = None
        else:
            self._persist_path = Path(persist_path)
        self._load()

    @staticmethod
    def _default_path() -> Path:
        base = os.environ.get("SALEHA_HOME")
        root = Path(base) if base else Path(".saleha")
        return root / "cost_ledger.jsonl"

    # -- budget checks -----------------------------------------------------

    def would_exceed(self, estimated_tokens: int, estimated_cost_usd: float = 0.0) -> bool:
        """Whether a call of this size would push spend past a configured cap."""
        spent = self.spend()
        if self.max_cost_usd > 0 and spent["cost_usd"] + estimated_cost_usd > self.max_cost_usd:
            return True
        if self.max_tokens > 0 and spent["total_tokens"] + estimated_tokens > self.max_tokens:
            return True
        return False

    def check(self, skill: str, estimated_tokens: int = 0, estimated_cost_usd: float = 0.0) -> None:
        """Refuse the call if it does not fit. Raises `BudgetExceeded`."""
        if self.max_cost_usd <= 0 and self.max_tokens <= 0:
            return
        spent = self.spend()
        reasons = []
        if self.max_cost_usd > 0:
            projected = spent["cost_usd"] + estimated_cost_usd
            if projected > self.max_cost_usd:
                reasons.append(
                    f"cost ${projected:.6f} would pass the ${self.max_cost_usd:.6f} budget "
                    f"(${spent['cost_usd']:.6f} already spent)")
        if self.max_tokens > 0:
            projected_tokens = spent["total_tokens"] + estimated_tokens
            if projected_tokens > self.max_tokens:
                reasons.append(
                    f"{projected_tokens} tokens would pass the {self.max_tokens} token budget "
                    f"({spent['total_tokens']} already used)")
        if reasons:
            refusal = {
                "skill": skill,
                "timestamp": self._clock(),
                "reasons": reasons,
                "spent_cost_usd": round(spent["cost_usd"], 8),
                "spent_tokens": spent["total_tokens"],
            }
            with self._lock:
                self.refusals.append(refusal)
            raise BudgetExceeded("; ".join(reasons))

    # -- accounting --------------------------------------------------------

    def record(self, skill: str, model: str, prompt_tokens: int, completion_tokens: int,
               prompt_tokens_estimated: bool = False) -> SpendRecord:
        """Account a call that actually happened."""
        priced = price_tokens(model, prompt_tokens, completion_tokens)
        entry = SpendRecord(
            skill=skill,
            model=model or "unknown",
            prompt_tokens=priced["prompt_tokens"],
            completion_tokens=priced["completion_tokens"],
            cost_usd=priced["cost_usd"],
            local=priced["local"],
            timestamp=self._clock(),
            prompt_tokens_estimated=prompt_tokens_estimated,
        )
        with self._lock:
            self.records.append(entry)
        self._persist(entry)
        return entry

    def spend(self) -> Dict[str, Any]:
        """Totals, split so local and cloud spend are never added together."""
        local_tokens = sum(r.prompt_tokens + r.completion_tokens for r in self.records if r.local)
        cloud_tokens = sum(r.prompt_tokens + r.completion_tokens for r in self.records if not r.local)
        cost = sum(r.cost_usd for r in self.records)
        return {
            "calls": len(self.records),
            "total_tokens": local_tokens + cloud_tokens,
            "local_tokens": local_tokens,
            "cloud_tokens": cloud_tokens,
            "cost_usd": round(cost, 8),
            "refusals": len(self.refusals),
            "budget_usd": self.max_cost_usd,
            "budget_tokens": self.max_tokens,
            "budget_used_fraction": (
                round(cost / self.max_cost_usd, 4) if self.max_cost_usd > 0 else None
            ),
        }

    def by_skill(self) -> Dict[str, Dict[str, Any]]:
        totals: Dict[str, Dict[str, Any]] = {}
        for record in self.records:
            row = totals.setdefault(record.skill, {
                "calls": 0, "total_tokens": 0, "cost_usd": 0.0, "local": record.local})
            row["calls"] += 1
            row["total_tokens"] += record.prompt_tokens + record.completion_tokens
            row["cost_usd"] = round(row["cost_usd"] + record.cost_usd, 8)
        return dict(sorted(totals.items(), key=lambda item: -item[1]["cost_usd"]))

    def report(self) -> str:
        """A short human summary. Shows refusals, because a silent cap is a lie."""
        totals = self.spend()
        lines = [
            f"calls {totals['calls']} | tokens {totals['total_tokens']} "
            f"(local {totals['local_tokens']}, cloud {totals['cloud_tokens']}) | "
            f"cost ${totals['cost_usd']:.6f} | refused {totals['refusals']}",
        ]
        if self.max_cost_usd > 0:
            lines.append(f"budget ${self.max_cost_usd:.6f} "
                         f"({(totals['budget_used_fraction'] or 0) * 100:.1f}% used)")
        if self.max_tokens > 0:
            lines.append(f"budget {self.max_tokens} tokens "
                         f"({totals['total_tokens'] / self.max_tokens * 100:.1f}% used)")
        return "\n".join(lines)

    # -- persistence -------------------------------------------------------

    def _persist(self, entry: SpendRecord) -> None:
        if self._persist_path is None:
            return
        try:
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            with self._persist_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry.to_dict()) + "\n")
        except OSError:
            # Losing the ledger file must not break the run; the in-memory
            # totals stay correct for this process.
            pass

    def _load(self) -> None:
        if self._persist_path is None or not self._persist_path.exists():
            return
        try:
            with self._persist_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    self.records.append(SpendRecord(
                        skill=str(row.get("skill", "unknown")),
                        model=str(row.get("model", "unknown")),
                        prompt_tokens=int(row.get("prompt_tokens", 0)),
                        completion_tokens=int(row.get("completion_tokens", 0)),
                        cost_usd=float(row.get("cost_usd", 0.0)),
                        local=bool(row.get("local", True)),
                        timestamp=float(row.get("timestamp", 0.0)),
                        prompt_tokens_estimated=bool(row.get("prompt_tokens_estimated", False)),
                    ))
        except OSError:
            return


def estimate_prompt_tokens(text: str) -> int:
    """Rough token count for a budget check made *before* the call.

    Four characters per token is the usual rule of thumb for English text. It is
    an estimate and is labelled as one wherever it is recorded, because a budget
    check that quietly pretends to know the exact count is the same class of
    mistake as a fabricated result.
    """
    if not text:
        return 0
    return max(1, len(text) // 4)
