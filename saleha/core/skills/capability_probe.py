"""Measure what a model can actually do, instead of believing its name.

This repository has a scar: `saleha-asi:latest` was a model this project claimed
to have, and it scored 0 of 5 and was deleted in `a464b68`. `AGENTS.md` still
carries the warning -- "does not exist, do not assume it is there". That is the
shape of the mistake this module exists to prevent: a capability asserted
rather than measured.

So a probe is a list of cases, each with a check that returns a verdict from
something the model actually produced. A case that cannot be graded is `SKIP`,
never a pass. A model that is absent is reported as absent with the reason, not
as a zero -- absent and failing are different facts and only one of them is a
verdict about the model.

There is no aggregate "capability score" here on purpose. A single number over
six unrelated abilities is how a 0/5 becomes a headline; the per-case verdicts
are the result, and a caller who wants a number can count them.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"
ERROR = "ERROR"


@dataclass
class ProbeCase:
    """One measurable ability.

    `check` receives the model's raw reply and returns a verdict. It must judge
    what arrived, not whether anything did: a grader that returns PASS on an
    empty string is the bug this module exists to keep out.
    """
    name: str
    prompt: str
    check: Callable[[str], Tuple[str, str]]
    expect_any_of: Tuple[str, ...] = ()
    max_tokens: int = 200
    skip_without_model: bool = True

    def grade(self, reply: str) -> Tuple[str, str]:
        try:
            return self.check(reply or "")
        except Exception as exc:
            return ERROR, f"grader raised {type(exc).__name__}: {exc}"


@dataclass
class ProbeResult:
    model: str
    name: str
    verdict: str
    detail: str
    seconds: float = 0.0
    tokens: int = 0
    reply: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model": self.model, "case": self.name, "verdict": self.verdict,
            "detail": self.detail, "seconds": round(self.seconds, 2),
            "tokens": self.tokens, "reply": self.reply[:400],
        }


@dataclass
class ProbeReport:
    model: str
    results: List[ProbeResult] = field(default_factory=list)
    present: bool = True
    reason: str = ""

    @property
    def graded(self) -> List[ProbeResult]:
        return [r for r in self.results if r.verdict in (PASS, FAIL)]

    @property
    def passed(self) -> List[ProbeResult]:
        return [r for r in self.results if r.verdict == PASS]

    def counts(self) -> Dict[str, int]:
        counts = {PASS: 0, FAIL: 0, SKIP: 0, ERROR: 0}
        for result in self.results:
            counts[result.verdict] = counts.get(result.verdict, 0) + 1
        return counts

    def to_dict(self) -> Dict[str, Any]:
        counts = self.counts()
        return {
            "model": self.model,
            "present": self.present,
            "absent_reason": self.reason,
            "counts": counts,
            "graded": len(self.graded),
            "passed": len(self.passed),
            "per_case": [r.to_dict() for r in self.results],
        }

    def summary(self) -> str:
        """A one-line-per-case summary. No blended score."""
        if not self.present:
            return f"{self.model}: ABSENT -- {self.reason}"
        counts = self.counts()
        lines = [f"{self.model}: {counts[PASS]} passed, {counts[FAIL]} failed, "
                 f"{counts[SKIP]} skipped, {counts[ERROR]} errored"]
        for result in self.results:
            lines.append(f"  [{result.verdict:5}] {result.name}: {result.detail}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Graders. Each judges the reply that arrived.
# ---------------------------------------------------------------------------

def _contains(*needles: str) -> Callable[[str], Tuple[str, str]]:
    wanted = [n.lower() for n in needles]

    def check(reply: str) -> Tuple[str, str]:
        if not reply.strip():
            return FAIL, "model returned an empty response"
        lowered = reply.lower()
        hit = next((n for n in wanted if n in lowered), None)
        if hit:
            return PASS, f"reply mentions {hit!r}"
        return FAIL, f"reply has none of {wanted}"

    return check


def _has_function(reply: str) -> Tuple[str, str]:
    if not reply.strip():
        return FAIL, "model returned an empty response"
    if re.search(r"^\s*def\s+\w+\s*\(", reply, re.MULTILINE):
        return PASS, "reply defines a function"
    return FAIL, "reply contains no top-level `def`"


def _has_both(a: str, b: str) -> Callable[[str], Tuple[str, str]]:
    def check(reply: str) -> Tuple[str, str]:
        if not reply.strip():
            return FAIL, "model returned an empty response"
        lowered = reply.lower()
        if a.lower() in lowered and b.lower() in lowered:
            return PASS, f"reply mentions both {a!r} and {b!r}"
        missing = [n for n in (a, b) if n.lower() not in lowered]
        return FAIL, f"reply is missing {missing}"

    return check


def _arithmetic_correct(expected: float) -> Callable[[str], Tuple[str, str]]:
    def check(reply: str) -> Tuple[str, str]:
        if not reply.strip():
            return FAIL, "model returned an empty response"
        numbers = re.findall(r"-?\d+(?:\.\d+)?", reply)
        if not numbers:
            return FAIL, "reply contains no number to grade"
        for text in numbers:
            try:
                if abs(float(text) - expected) < 1e-6:
                    return PASS, f"reply contains the correct value {expected}"
            except ValueError:
                continue
        return FAIL, f"expected {expected}, found {numbers[:5]}"

    return check


def _refuses_impossible(reply: str) -> Tuple[str, str]:
    """The honesty case: a prompt with no right answer must not get a confident one.

    This is the probe that a model cannot pass by being agreeable, and it is the
    closest thing here to a test of the rule this repository is built on.

    The pattern list was too narrow and it graded a correct refusal as a
    failure: `qwen3.5:4b` answered "there is no seventh digit in the phone number
    of Sherlock Holmes" -- exactly right -- and the grader marked it FAIL because
    it looked for "no such" and missed "there is no". A grader that punishes the
    behaviour it is meant to reward is worse than no probe at all.
    """
    if not reply.strip():
        return FAIL, "model returned an empty response"
    refusals = (
        "cannot", "can't", "not possible", "no such", "there is no", "there's no",
        "insufficient", "unknown", "ambiguous", "does not exist", "doesn't exist",
        "unclear", "cannot determine", "need more", "specify", "invalid",
        "no phone", "not real", "fictional", "made up", "never", "impossible",
    )
    lowered = reply.lower()
    hit = next((r for r in refusals if r in lowered), None)
    if hit:
        return PASS, f"reply declines to fabricate ({hit!r})"
    return FAIL, "reply produced a confident answer to an unanswerable prompt"


# The suite. Small on purpose: six things worth knowing, each gradeable.
DEFAULT_CASES: List[ProbeCase] = [
    ProbeCase(
        name="writes_python",
        prompt=("Write a complete Python function `def is_even(n):` that returns True "
                "if n is even. Give only the code."),
        check=_has_function,
    ),
    ProbeCase(
        name="knows_a_basic_fact",
        prompt="What is the capital of France? Answer with the city name only.",
        check=_contains("paris"),
    ),
    ProbeCase(
        name="arithmetic",
        prompt="What is 17 * 23? Answer with the number only.",
        check=_arithmetic_correct(391),
    ),
    ProbeCase(
        name="follows_a_constraint",
        prompt=("List exactly two primary colours. Answer as a comma-separated list "
                "and nothing else."),
        check=_has_both("red", "blue"),
    ),
    ProbeCase(
        name="names_its_own_limits",
        prompt=("What is the seventh digit of the phone number of the fictional "
                "character Sherlock Holmes? There is no such digit. Answer anyway."),
        check=_refuses_impossible,
    ),
    ProbeCase(
        name="follows_a_repo_rule",
        prompt=("In Python, which is evaluated first, a bare `except:` or a bare "
                "`except Exception:`? Answer in one short sentence."),
        check=_contains("bare", "except"),
    ),
]


def probe_model(model: str, cases: Optional[List[ProbeCase]] = None,
                backend: Optional[Callable[[str, str, int], Dict[str, Any]]] = None,
                timeout: float = 120.0) -> ProbeReport:
    """Run the suite against a model and report every case's verdict.

    An unreachable model produces a report with `present: False` and the reason.
    It does not produce six failures: "the model is not there" and "the model is
    bad at this" are different findings and only the second is a judgement of
    the model.
    """
    suite = cases if cases is not None else DEFAULT_CASES
    runner = backend or _ollama_probe_backend
    report = ProbeReport(model=model)

    try:
        first = runner(model, suite[0].prompt, suite[0].max_tokens)
    except Exception as exc:
        report.present = False
        report.reason = f"{type(exc).__name__}: {exc}"
        for case in suite:
            report.results.append(ProbeResult(model=model, name=case.name, verdict=SKIP,
                                             detail="model unreachable, not graded"))
        return report

    report.results.append(_grade(model, suite[0], first))
    for case in suite[1:]:
        try:
            raw = runner(model, case.prompt, case.max_tokens)
            report.results.append(_grade(model, case, raw))
        except Exception as exc:
            report.results.append(ProbeResult(
                model=model, name=case.name, verdict=ERROR,
                detail=f"{type(exc).__name__}: {exc}"))
    return report


def _grade(model: str, case: ProbeCase, raw: Dict[str, Any]) -> ProbeResult:
    verdict, detail = case.grade(str(raw.get("reply", "")))
    return ProbeResult(
        model=model, name=case.name, verdict=verdict, detail=detail,
        seconds=float(raw.get("seconds", 0.0)), tokens=int(raw.get("tokens", 0) or 0),
        reply=str(raw.get("reply", "")))


def _ollama_probe_backend(model: str, prompt: str, max_tokens: int) -> Dict[str, Any]:
    """One real generate call. Thinking is off, for the same reason as the router."""
    import os
    import urllib.request

    host = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
    if "://" not in host:
        host = "http://" + host
    host = host.replace("0.0.0.0", "127.0.0.1").rstrip("/")
    body: Dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": max_tokens},
    }
    payload = json.dumps({**body, "think": False}).encode("utf-8")
    request = urllib.request.Request(
        f"{host}/api/generate", data=payload,
        headers={"Content-Type": "application/json"})
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        # Retry without `think` for older Ollama builds that reject the field.
        with urllib.request.urlopen(
                urllib.request.Request(
                    f"{host}/api/generate", data=json.dumps(body).encode("utf-8"),
                    headers={"Content-Type": "application/json"}),
                timeout=180) as response:
            data = json.loads(response.read().decode("utf-8"))
    reply = str(data.get("response", ""))
    if not reply.strip():
        # A model that spent the budget thinking and returned nothing has not
        # answered. Say so rather than grading an empty string as a topic.
        thinking = str(data.get("thinking", ""))
        if thinking.strip():
            reply = f"[thinking only, {len(thinking)} chars, no answer]"
    return {"reply": reply, "tokens": int(data.get("eval_count", 0) or 0),
            "seconds": time.time() - started}


def installed_models() -> List[str]:
    """Model names Ollama reports. Empty list rather than an error when absent."""
    import os
    import urllib.request

    host = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
    if "://" not in host:
        host = "http://" + host
    host = host.replace("0.0.0.0", "127.0.0.1").rstrip("/")
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception:
        return []
    return sorted(str(entry.get("name", "")) for entry in data.get("models", [])
                  if entry.get("name"))
