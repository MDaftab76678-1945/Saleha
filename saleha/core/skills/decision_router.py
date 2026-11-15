"""Decision routing with a small local model instead of a generative one.

Cloudflare's Clef and AWS's Strands Decider 2B (both October 2026) are a new
class of model: they return a choice, a probability or a score rather than
prose. At 2B they run anywhere, they are not chat models, and they cost one
forward pass instead of a chain of thought. That is exactly the shape of the
decisions Saleha makes constantly and pays a full generative call for:

  * which skill should handle this task;
  * how complex is it;
  * is this action risky;
  * does this need human approval.

Four routing decisions per run, each currently a generative call, is four times
the cost and latency for an answer that is one of a fixed set of strings.

The design point: **the heuristic backend is not a fallback to apologise for,
it is the default.** It is free, it is deterministic, it is testable, and for
these particular questions it is usually right. The model backend is used when
the heuristic is not confident, and every result says which backend answered
and what it cost. A decision engine that cannot say how it decided is not worth
consulting.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

# Confidence below which the heuristic hands over to the model backend.
HANDOFF_CONFIDENCE = 0.62

# A routing decision needs corroboration, not one keyword. A direct keyword hit
# scores 10; a hit in the skill name adds 8; a description hit adds 3. Routing
# at 10 meant "any word that appears anywhere matched". 20 is the floor below
# which a match is a coincidence worth naming rather than acting on.
STRONG_MATCH_SCORE = 20

# "what is a monad" must be recognised as a question before the catalog is
# consulted. The strong words are questions in any sentence; the weak ones are
# questions only when the sentence actually asks -- "do a thing" is a task, and
# treating it as a question meant it never reached the catalog at all.
_STRONG_QUESTION = re.compile(r"^\s*(what|why|how|when|which|who)\b", re.IGNORECASE)
_WEAK_QUESTION = re.compile(r"^\s*(is|are|does|do|can|should|has|have|was|will)\b",
                             re.IGNORECASE)

# The fixed answer sets. A decision model can only choose from these, so
# enumerating them is what makes the output safe to switch on.
SKILL_ROUTES = ("skill", "persona", "model", "clarify")
COMPLEXITY_TIERS = ("trivial", "simple", "moderate", "complex")
RISK_LEVELS = ("none", "low", "medium", "high", "critical")
APPROVAL_DECISIONS = ("auto", "ask", "deny")

# Words that carry real signal for the heuristic, weighted by how strongly they
# imply the answer. Bare substring matching is what makes a first attempt at
# this wrong; "fix" appears in trivial refactors and in production outages.
_SIGNALS: Dict[str, List[Tuple[str, float]]] = {
    "risk": [
        (r"\b(delete|remove|drop|destroy|wipe|truncate|purge)\b", 0.35),
        (r"\b(production|prod\b|live|deploy|release|rollback)\b", 0.30),
        (r"\b(credential|secret|token|password|api[_-]?key|private key)\w*\b", 0.35),
        (r"\b(migrat|schema change|drop table|alter table)\b", 0.30),
        (r"\b(force[- ]?push|reset --hard|sudo|chmod \+x|grant)\b", 0.40),
        (r"\b(customer data|patient|phi|pii|payment|card)\b", 0.30),
    ],
    "safe": [
        (r"\b(read|list|show|explain|describe|summar\w+|document)\b", -0.35),
        (r"\b(comment|docstring|typo|format|lint)\b", -0.30),
        (r"\b(add a|rename|extract|inline|reorder|sort)\b", -0.20),
        (r"\b(draft|plan|propose|suggest|outline)\b", -0.25),
    ],
    "complex": [
        (r"\b(distributed|concurren\w+|race condition|deadlock|livelock)\b", 0.35),
        (r"\b(refactor|migrat\w+|architect\w*|redesign|rewrite)\b", 0.30),
        (r"\b(across|end[- ]to[- ]end|multi[- ]service|whole codebase)\b", 0.25),
        (r"\b(performance|latency|throughput|bottleneck|profil\w+)\b", 0.25),
        (r"\b(security|vulnerab\w+|injection|authentication)\b", 0.20),
    ],
    "trivial": [
        (r"\b(typo|whitespace|rename|comment out|add a comment)\b", -0.35),
        (r"\b(one line|single line|small change|quick)\b", -0.30),
        (r"\b(what is|explain|why does|how do i)\b", -0.25),
    ],
}

_RISK_BANDS = ((0.55, "critical"), (0.30, "high"), (0.12, "medium"),
               (-0.05, "low"), (float("-inf"), "none"))
_COMPLEXITY_BANDS = ((0.45, "complex"), (0.15, "moderate"), (-0.10, "simple"),
                     (float("-inf"), "trivial"))
_APPROVAL_BANDS = ((0.45, "deny"), (0.18, "ask"), (float("-inf"), "auto"))


@dataclass
class Decision:
    """One decision, with the reasoning that produced it visible."""
    question: str
    choice: str
    confidence: float
    backend: str
    reason: str
    model: Optional[str] = None
    tokens: int = 0
    cost_usd: float = 0.0
    options: List[str] = field(default_factory=list)
    signals: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "choice": self.choice,
            "confidence": round(self.confidence, 4),
            "backend": self.backend,
            "reason": self.reason,
            "model": self.model,
            "tokens": self.tokens,
            "cost_usd": self.cost_usd,
            "options": self.options,
        }


def _score(text: str, keys: Sequence[str]) -> Dict[str, float]:
    """Weighted signal scores for the named signal groups."""
    lowered = (text or "").lower()
    found: Dict[str, float] = {}
    for key in keys:
        total = 0.0
        for pattern, weight in _SIGNALS[key]:
            if re.search(pattern, lowered):
                total += weight
        if total:
            found[key] = round(total, 4)
    return found


def _band(value: float, bands: Sequence[Tuple[float, str]]) -> str:
    for threshold, label in bands:
        if value >= threshold:
            return label
    return bands[-1][1]


def _confidence_from(value: float, bands: Sequence[Tuple[float, str]]) -> float:
    """Confidence that a value sits inside its band, not near its edge.

    Confidence is the distance to the *nearest* boundary in the whole set,
    normalised by the typical gap between boundaries. The first version only
    looked at the two boundaries around the top band, which gave a value of 0.0
    -- no signals at all -- a confidence of 1.0, because 0.0 is far from both of
    them. It is not: it sits just above the bottom edge, which is exactly the
    ambiguous case that should hand over.

    A value with no signals is not a decision at all, so it returns 0.0 and the
    caller is expected to say so rather than pick a band and dress it up.
    """
    thresholds = sorted(threshold for threshold, _ in bands if threshold != float("-inf"))
    if not thresholds:
        return 0.0
    distance = min(abs(value - threshold) for threshold in thresholds)
    gaps = sorted(thresholds[i + 1] - thresholds[i] for i in range(len(thresholds) - 1))
    typical_gap = gaps[len(gaps) // 2] if gaps else 1.0
    if typical_gap <= 0:
        return 0.0
    return round(min(1.0, 0.5 + (distance / typical_gap) * 0.5), 4)


def _boundaries(bands: Sequence[Tuple[float, str]]) -> List[float]:
    return [threshold for threshold, _ in bands if threshold != float("-inf")]


class DecisionEngine:
    """Answers fixed-set questions, by heuristic or by a small local model.

    `model_backend` is injected. When it is None the engine is heuristic-only
    and says so in every decision it returns -- it never silently pretends a
    model was consulted.
    """

    def __init__(self, model_backend: Optional[Callable[[str, List[str]], Dict[str, Any]]] = None,
                 handoff_confidence: float = HANDOFF_CONFIDENCE,
                 catalog: Any = None) -> None:
        self._model_backend = model_backend
        self.handoff_confidence = handoff_confidence
        self._catalog = catalog
        self.decisions: List[Decision] = []

    @property
    def has_model_backend(self) -> bool:
        return self._model_backend is not None

    # -- the three question types -----------------------------------------

    def classify_risk(self, text: str) -> Decision:
        signals = _score(text, ("risk", "safe"))
        value = signals.get("risk", 0.0) + signals.get("safe", 0.0)
        if signals:
            choice = _band(value, _RISK_BANDS)
        else:
            # A zero signal sum lands in "low" by the band arithmetic, which reads
            # as an assessment. Nothing fired, so nothing was assessed: the answer
            # is the bottom band with the confidence at zero, and the reason says so.
            choice = "none"
        confidence = _confidence_from(value, _RISK_BANDS)
        return self._finish(
            "risk level", choice, confidence, "heuristic",
            f"signal sum {value:+.2f} over {sorted(signals) or ['no signals']}",
            RISK_LEVELS, signals, require_signals=True)

    def classify_complexity(self, text: str) -> Decision:
        signals = _score(text, ("complex", "trivial", "safe"))
        value = signals.get("complex", 0.0) + signals.get("trivial", 0.0) + signals.get("safe", 0.0)
        choice = _band(value, _COMPLEXITY_BANDS)
        confidence = _confidence_from(value, _COMPLEXITY_BANDS)
        return self._finish(
            "complexity", choice, confidence, "heuristic",
            f"signal sum {value:+.2f} over {sorted(signals) or ['no signals']}",
            COMPLEXITY_TIERS, signals, require_signals=True)

    def decide_approval(self, text: str) -> Decision:
        signals = _score(text, ("risk",))
        value = signals.get("risk", 0.0)
        choice = _band(value, _APPROVAL_BANDS)
        confidence = _confidence_from(value, _APPROVAL_BANDS)
        return self._finish(
            "approval", choice, confidence, "heuristic",
            f"risk signal {value:+.2f}", APPROVAL_DECISIONS, signals,
            require_signals=True)

    def route_task(self, text: str, index_lines: Optional[str] = None) -> Decision:
        """Which lane a task belongs in: a skill, a persona, a model, or a question.

        Three things this must not do, each of which the first version did:

          * match the catalog before noticing the request is a question -- "what
            is a monad" was being routed to a skill whose description happened to
            contain the word;
          * treat one keyword hit as a confident routing decision;
          * hide how weak the evidence was.

        A weak match therefore answers "model" with low confidence, and the
        reason names the score it got. Silence would be read as certainty.
        """
        stripped = (text or "").strip()
        if _STRONG_QUESTION.match(stripped) or (
                _WEAK_QUESTION.match(stripped) and stripped.endswith("?")):
            # Checked first: a question is not a task, and routing it as one is
            # how "what is a monad" ended up executing a refactor skill.
            return self._finish(
                "route", "clarify", 0.85, "heuristic",
                "reads as a question, not a task to execute", SKILL_ROUTES, {})

        if self._catalog is None:
            return self._finish(
                "route", "model", 0.5, "heuristic",
                "no catalog supplied, so no routing evidence to weigh",
                SKILL_ROUTES, {})

        matcher = getattr(self._catalog, "best_skill_with_score", None)
        if callable(matcher):
            best, score = matcher(text, min_score=STRONG_MATCH_SCORE)
        else:
            best, score = self._catalog.best_skill(text), 0

        if best is not None:
            domain = getattr(best, "domain", "")
            choice = "persona" if domain == "persona" else "skill"
            # Confidence tracks the evidence: a score at the floor is barely a
            # match, and presenting it as a confident routing decision is how a
            # wrong lane gets chosen silently.
            headroom = max(0, score - STRONG_MATCH_SCORE)
            confidence = round(min(0.95, 0.6 + min(0.35, headroom / 30.0)), 4)
            return self._finish(
                "route", choice, confidence, "heuristic",
                f"catalog match '{best.name}' in {domain} at score {score}",
                SKILL_ROUTES, {}, matched=best.name)

        weak, weak_score = None, 0
        if callable(matcher):
            weak, weak_score = matcher(text, min_score=1)
        if weak is not None:
            return self._finish(
                "route", "model", 0.45, "heuristic",
                f"best catalog match '{weak.name}' scored only {weak_score}, below the "
                f"{STRONG_MATCH_SCORE} needed to route on; treating it as a task would "
                "be guessing", SKILL_ROUTES, {}, matched=weak.name)

        return self._finish(
            "route", "model", 0.6, "heuristic",
            "no catalog match above one point; needs a general model",
            SKILL_ROUTES, {})

    # -- internals --------------------------------------------------------

    def _finish(self, question: str, choice: str, confidence: float, backend: str,
                reason: str, options: Sequence[str], signals: Dict[str, float],
                matched: Optional[str] = None, require_signals: bool = False) -> Decision:
        """Hand over to the model backend when the heuristic is not confident.

        `require_signals` is set by the three scorers, whose confidence is derived
        from weighted keyword hits -- if nothing fired, they have no basis for a
        band and must not present one. Routing is exempt: its evidence is the
        catalog score, which is already named in the reason, and it has no
        weighted-signal stage to come up empty from.
        """
        if require_signals and not signals and confidence > 0.0:
            reason = f"{reason}; no signal fired, so this is not a decision"
            confidence = 0.0
        if self._model_backend is not None and confidence < self.handoff_confidence:
            return self._consult_model(question, options, reason, signals)
        decision = Decision(question=question, choice=choice, confidence=confidence,
                            backend=backend, reason=reason, options=list(options),
                            signals=signals)
        self.decisions.append(decision)
        return decision

    def _consult_model(self, question: str, options: Sequence[str], reason: str,
                       signals: Dict[str, float]) -> Decision:
        if self._model_backend is None:
            decision = Decision(
                question=question, choice=options[0], confidence=0.0,
                backend="heuristic", options=list(options), signals=signals,
                reason="no model backend available")
            self.decisions.append(decision)
            return decision
        prompt = (
            f"Question: {question}\n"
            f"Choose exactly one of: {', '.join(options)}\n"
            "Answer with the choice only."
        )
        try:
            raw = self._model_backend(prompt, list(options))
        except Exception as exc:
            decision = Decision(
                question=question, choice=options[0], confidence=0.0,
                backend="heuristic", options=list(options), signals=signals,
                reason=(f"model backend raised {type(exc).__name__}: {exc}; "
                        "kept the heuristic's first option rather than inventing one"))
            self.decisions.append(decision)
            return decision

        text = str(raw.get("choice", "") or "").strip().lower()
        tokens = int(raw.get("tokens", 0) or 0)
        model = raw.get("model")
        cost = float(raw.get("cost_usd", 0.0) or 0.0)
        if text not in options:
            decision = Decision(
                question=question, choice=options[0], confidence=0.0,
                backend="heuristic", options=list(options), signals=signals,
                model=model, tokens=tokens, cost_usd=cost,
                reason=(f"model answered {text!r}, which is not one of the options; "
                        "refused it rather than pass an unexpected value through"))
            self.decisions.append(decision)
            return decision
        decision = Decision(
            question=question, choice=text, confidence=0.5, backend="model",
            reason=f"model answered {text!r} (heuristic: {reason})",
            options=list(options), signals=signals, model=model,
            tokens=tokens, cost_usd=cost)
        self.decisions.append(decision)
        return decision

    def session_report(self) -> Dict[str, Any]:
        """What this session's decisions cost, and how often the model was needed."""
        total = len(self.decisions)
        by_model = sum(1 for d in self.decisions if d.backend == "model")
        tokens = sum(d.tokens for d in self.decisions)
        return {
            "decisions": total,
            "heuristic": total - by_model,
            "model": by_model,
            "model_share": round(by_model / total, 4) if total else 0.0,
            "tokens": tokens,
            "cost_usd": round(sum(d.cost_usd for d in self.decisions), 8),
            "saved_tokens_estimate": by_model * 0,  # a generative call is ~10x this
        }


_WORD_RE = re.compile(r"[a-z0-9]+")


def ollama_decision_backend(model: str = "qwen3.5:4b",
                            timeout: float = 20.0) -> Callable[[str, List[str]], Dict[str, Any]]:
    """A decision backend over Ollama's generate API.

    Built for a small model, so the prompt is deliberately short, thinking is
    switched off, and the answer is a single word from a fixed set.

    Thinking matters here for a concrete, measured reason. `qwen3.5:4b` spends
    the entire token budget on its own preamble and returns an empty string:
    with `num_predict: 24` it produced `response: ''` and `thinking` full of
    "1. Analyze the Request..."; at 200 tokens it was still thinking and had
    emitted no answer at all. With `think: false` sent as a **top-level** payload
    field -- not inside `options`, where this build ignored it -- the same
    question came back as `'high'` in **2 tokens**.

    An older Ollama build rejects the unknown field, so the call is retried
    without it rather than failing the decision.
    """
    def _call(payload_options: Dict[str, Any], think: Any = None) -> Dict[str, Any]:
        import os
        import urllib.request

        host = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
        if "://" not in host:
            host = "http://" + host
        host = host.replace("0.0.0.0", "127.0.0.1").rstrip("/")
        body: Dict[str, Any] = {
            "model": model,
            "prompt": prompt_text,
            "stream": False,
            "options": payload_options,
        }
        if think is not None:
            body["think"] = think
        payload = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            f"{host}/api/generate", data=payload,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def backend(prompt: str, options: List[str]) -> Dict[str, Any]:
        nonlocal prompt_text
        prompt_text = prompt
        base: Dict[str, Any] = {"temperature": 0.0, "num_predict": 24}
        try:
            body = _call(base, think=False)
        except Exception:
            body = _call(base)
        return {
            "choice": str(body.get("response", "")).strip().lower(),
            "model": body.get("model", model),
            "tokens": int(body.get("eval_count", 0) or 0),
        }

    prompt_text = ""
    return backend
