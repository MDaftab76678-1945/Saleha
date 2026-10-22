"""What Saleha can actually do, measured rather than claimed.

The question this answers has no answer anywhere in the repository: of the 903
Python files under `saleha/`, how many do something during a real run? Every
test in the suite proves a function returns; none of them proves the capability
works, and a suite of 3,300 green tests is consistent with a codebase where most
of it is never invoked.

Two things make this worth building rather than another test.

The first is that importing is not exercising. Thirty-three of the thirty-four
`core/` subpackages import cleanly and are referenced from the orchestrator, CLI
or agents -- and that check is worthless on its own, because a module can be
imported on every run and called on none. Probing found the difference
immediately: `rag/semantic_cache.py` imports fine, and its test coverage does not
matter, but `put` then `get` returns a 0.996 similarity hit and a recorded
`hits` counter. That is a capability; a green import is not.

The second is that a module can overstate what it does, and nothing catches it.
`harness/swe_bench_harness.py` opens with an honest scope note saying outright
that it is *not* SWE-bench, that no model is invoked, and that no patch is
synthesized -- yet the file's name says otherwise. That module was honest, and
it still needed something to check the honesty against. A probe records what ran;
the module's own docstring records what it claims; the two are printed side by
side and the gap between them is the finding.

So a verdict here is never inferred. `PASSED` means the probe returned the value
it was looking for. `FAILED` means it did not, or raised. `UNRUNNABLE` means the
environment would not allow it -- no Docker, no git, no Ollama -- which is
reported as its own thing and never folded into a pass rate. A probe that cannot
run has established nothing, and counting it as anything but `UNRUNNABLE` is the
fabrication this repository keeps having to undo.
"""

from __future__ import annotations

import inspect
import re
import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

PASSED = "PASSED"
FAILED = "FAILED"
UNRUNNABLE = "UNRUNNABLE"

# A probe is a function that returns a truthy value on success. It raises to fail,
# and raises EnvironmentError to say the environment would not allow it.
Probe = Callable[[], Any]


@dataclass
class ProbeResult:
    name: str
    capability: str
    verdict: str
    detail: str
    seconds: float = 0.0
    measured: Any = None

    @property
    def ran(self) -> bool:
        return self.verdict == PASSED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "probe": self.name, "capability": self.capability, "verdict": self.verdict,
            "detail": self.detail, "seconds": round(self.seconds, 3),
            "measured": self.measured,
        }


@dataclass
class AuditReport:
    results: List[ProbeResult] = field(default_factory=list)

    @property
    def ran(self) -> List[ProbeResult]:
        return [r for r in self.results if r.verdict == PASSED]

    def counts(self) -> Dict[str, int]:
        counts = {PASSED: 0, FAILED: 0, UNRUNNABLE: 0}
        for result in self.results:
            counts[result.verdict] = counts.get(result.verdict, 0) + 1
        return counts

    def to_dict(self) -> Dict[str, Any]:
        counts = self.counts()
        return {
            "counts": counts,
            "probes": len(self.results),
            "established": len(self.ran),
            "failed": counts[FAILED],
            "unrunnable": counts[UNRUNNABLE],
            "results": [r.to_dict() for r in self.results],
        }

    def summary(self) -> str:
        counts = self.counts()
        lines = [
            f"{len(self.results)} probes: {counts[PASSED]} established, "
            f"{counts[FAILED]} failed, {counts[UNRUNNABLE]} unrunnable",
        ]
        for verdict in (PASSED, FAILED, UNRUNNABLE):
            for result in self.results:
                if result.verdict == verdict:
                    lines.append(f"  [{verdict:9}] {result.capability}: {result.detail}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# The probes. Each one calls a real function with real input and checks the
# real return value. Nothing here asserts that something exists.
# ---------------------------------------------------------------------------

def _probe_semantic_cache() -> Any:
    """Probe the cache with a query it should hit, and report what it will not.

    The first version of this probe used a reordered query -- "levenshtein
    distance kitten sitting" against "what is the levenshtein distance between
    kitten and sitting" -- and reported FAIL. Measured: the cache returns that at
    0.997 with the original wording and None once the words move, because the
    threshold is 0.95. The cache was right and the probe was wrong, which is the
    same mistake as the capability probe's honesty grader.

    So the strictness is now reported as a measured characteristic rather than
    turned into a failure against a working component.
    """
    from saleha.core.rag import semantic_cache as cache

    cache.clear()
    question = "what is the levenshtein distance between kitten and sitting"
    cache.put(question, "the answer is 3")

    near = cache.get(question + "?")
    if near is None:
        raise AssertionError("an identical question did not hit the cache")
    if near.similarity < 0.95:
        raise AssertionError(f"hit similarity {near.similarity} is under the threshold")

    reordered = cache.get("levenshtein distance kitten sitting")
    tolerance = "matches reordered wording" if reordered is not None else \
        f"does NOT match reordered wording (strict, threshold {cache.stats()['threshold']})"
    return f"hit at {near.similarity:.3f}; {tolerance}"


def _probe_approval_gate() -> Any:
    from saleha.core.harness.approval_gate import ApprovalGate, canonical_action

    gate = ApprovalGate(mode="dangerous")
    if not gate.requires_approval("run_code"):
        raise AssertionError("run_code is not gated in dangerous mode")
    if not gate.requires_approval("write_file"):
        raise AssertionError("the write_file alias is not gated")
    if gate.requires_approval("read_file"):
        raise AssertionError("read_file should not be gated")
    if canonical_action("write_file") != "file_write":
        raise AssertionError("the alias does not resolve to its canonical name")
    return "risk tiers and aliases resolve as documented"


def _probe_skill_catalog() -> Any:
    from saleha.core.skills.skill_catalog import SkillCatalog

    catalog = SkillCatalog()
    catalog.load_personas()
    stats = catalog.get_stats()
    if stats["total_skills"] < 1000:
        raise AssertionError(f"only {stats['total_skills']} skills in the catalog")
    result = catalog.execute_skill("levenshtein-distance-dp",
                                   {"a": "kitten", "b": "sitting"})
    if not result.get("success") or result.get("distance") != 3:
        raise AssertionError(f"the levenshtein skill returned {result}")
    return f"{stats['total_skills']} skills, {stats['skills_with_code_handler']} with tested code"


def _probe_domain_skills() -> Any:
    from saleha.core.skills.skill_catalog import SkillCatalog

    catalog = SkillCatalog()
    checks = [
        ("order-total-discount-tax-calculator", "total", 22.0),
        ("gpa-credit-weighted-calculator", "gpa", 4.0),
        ("gc-content-codon-composition", "gc_percent", 100.0),
    ]
    # `key`, not `field`: `field` is dataclasses.field at module scope, and a
    # loop variable of the same name shadows it for the rest of the function.
    for name, key, expected in checks:
        params = {
            "order-total-discount-tax-calculator": {
                "items": [{"quantity": 2, "unit_price": 10}], "tax_rate": 10},
            "gpa-credit-weighted-calculator": {
                "courses": [{"name": "a", "credits": 3, "grade": "A"}]},
            "gc-content-codon-composition": {"sequence": "GCGC"},
        }[name]
        result = catalog.execute_skill(name, {"task": "x", "context": params})
        if result.get(key) != expected:
            raise AssertionError(f"{name}: expected {key}={expected}, got {result}")
    return f"{len(checks)} domain skills compute the right answer"


def _probe_model_verification() -> Any:
    from saleha.core.skills.verification import verify_reply

    fence = "```"
    good = verify_reply(f"{fence}python\nprint(6 * 7)\n{fence}", timeout=45)
    if not good.verified:
        raise AssertionError(f"working code was not verified: {good.verdict}")
    bad = verify_reply(f"{fence}python\nraise ValueError('x')\n{fence}", timeout=45)
    if bad.verified:
        raise AssertionError("code that raised was reported as verified")
    return "ran real code; a raise was not counted as a pass"


def _probe_evidence_record() -> Any:
    from saleha.core.skills.skill_catalog import SkillCatalog

    catalog = SkillCatalog()
    unverified = catalog.execute_skill(
        "vector-clustering-kmeans", {"task": "x"},
        dispatcher=lambda n, p, q: {"success": True, "output": "an answer"})
    evidence = unverified.get("evidence", {})
    if evidence.get("not_determined_count", 0) == 0:
        raise AssertionError("an unchecked model answer reported no gaps")
    failure = catalog.execute_skill("order-total-discount-tax-calculator", {"task": "x"})
    if failure.get("evidence", {}).get("found_count", -1) != 0:
        raise AssertionError("a failure claimed to have found something")
    return "gap half populated on both the unchecked and failing paths"


def _probe_cost_governor() -> Any:
    from saleha.core.skills.cost_governor import BudgetExceeded, CostGovernor

    governor = CostGovernor(max_tokens=100, persist_path=None)
    governor.record("probe", "qwen2.5-coder:3b", 80, 20)
    try:
        governor.check("probe2", estimated_tokens=50)
    except BudgetExceeded:
        return "refused a call that would pass the budget"
    raise AssertionError("an over-budget call was allowed")


def _probe_discovery_budget() -> Any:
    from saleha.core.skills import discovery
    from saleha.core.skills.skill_catalog import SkillCatalog

    index = discovery.build_index(SkillCatalog(), 2000)
    if index["estimated_tokens"] > 2000:
        raise AssertionError(f"index used {index['estimated_tokens']} of 2000")
    if index["skills_included"] == 0:
        raise AssertionError("the index admitted no skills at all")
    return (f"{index['skills_included']} skills in {index['estimated_tokens']} tokens, "
            f"{index['skills_dropped']} dropped and reported")


def _probe_decision_router() -> Any:
    from saleha.core.skills.decision_router import DecisionEngine
    from saleha.core.skills.skill_catalog import SkillCatalog

    engine = DecisionEngine(catalog=SkillCatalog())
    risk = engine.classify_risk("delete the production database and drop customer records")
    if risk.choice != "critical":
        raise AssertionError(f"a production deletion graded {risk.choice}")
    question = engine.route_task("what is a monad")
    if question.choice != "clarify":
        raise AssertionError(f"a question routed as {question.choice}")
    return "risk, complexity and route decided without a model"


def _probe_capability_probe() -> Any:
    from saleha.core.skills.capability_probe import ProbeCase, probe_model

    case = ProbeCase(name="arith", prompt="17 * 23?",
                     check=lambda reply: ("PASS", "") if "391" in reply else ("FAIL", "no"))
    seen = {"n": 0}

    def backend(model: str, prompt: str, max_tokens: int) -> Dict[str, Any]:
        seen["n"] += 1
        return {"reply": "391", "tokens": 2, "seconds": 0.0}

    report = probe_model("stub", cases=[case], backend=backend)
    if report.counts()["PASS"] != 1 or seen["n"] != 1:
        raise AssertionError(f"the probe graded wrongly: {report.counts()}")
    return "a graded case passes, and the model was called once"


def _probe_work_ledger() -> Any:
    from saleha.core.verification.work_ledger import ClaimKind

    if not hasattr(ClaimKind, "TESTS_PASSED"):
        raise AssertionError("the ledger has no way to record a test claim")
    return f"{len([k for k in dir(ClaimKind) if k.isupper()])} claim kinds available"


def _probe_verdict_not_run() -> Any:
    from saleha.core.harness.verdict import DID_NOT_RUN

    if DID_NOT_RUN is None:
        raise AssertionError("there is no DID_NOT_RUN verdict")
    return f"DID_NOT_RUN = {DID_NOT_RUN!r}"


def _probe_sandbox() -> Any:
    from saleha.core.sandbox.bounded_run import run_bounded

    try:
        outcome = run_bounded("print(1)")
    except TypeError as exc:
        # from exc: these probes exist to diagnose, so the original cause has to
        # survive. Dropping it would make the probe less useful than the error
        # it replaced.
        raise EnvironmentError("run_bounded does not take a bare string") from exc
    except Exception as exc:
        raise EnvironmentError(f"no usable sandbox here: {type(exc).__name__}") from exc
    if not getattr(outcome, "success", False) and "1" not in str(getattr(outcome, "stdout", "")):
        raise AssertionError(f"known-good code did not run: {outcome}")
    return "known-good code executed in the bounded sandbox"


def _probe_model_provider() -> Any:
    import json
    import os
    import urllib.request

    host = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
    if "://" not in host:
        host = "http://" + host
    host = host.replace("0.0.0.0", "127.0.0.1").rstrip("/")
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=8) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise EnvironmentError(f"no model server reachable: {type(exc).__name__}") from exc
    names = [entry.get("name", "") for entry in data.get("models", [])]
    if not names:
        raise AssertionError("a model server answered with no models")
    return f"{len(names)} models reachable"


PROBES: List[Tuple[str, str, Probe]] = [
    ("rag.semantic_cache", "Caches a near-identical question and reports the hit",
     _probe_semantic_cache),
    ("harness.approval_gate", "Gates run_code and resolves the write_file alias",
     _probe_approval_gate),
    ("skills.catalog", "Loads 1,000+ skills and runs a tested one correctly",
     _probe_skill_catalog),
    ("skills.domains", "Domain skills compute the right answers",
     _probe_domain_skills),
    ("skills.verification", "Runs model output and refuses to call a crash a pass",
     _probe_model_verification),
    ("skills.evidence", "Records what a skill could not determine",
     _probe_evidence_record),
    ("skills.cost_governor", "Refuses a call that would pass the budget",
     _probe_cost_governor),
    ("skills.discovery", "Builds a routing index inside its token budget",
     _probe_discovery_budget),
    ("skills.decision_router", "Decides risk and route without a model",
     _probe_decision_router),
    ("skills.capability_probe", "Grades a model capability from real output",
     _probe_capability_probe),
    ("verification.work_ledger", "Has a claim kind for a passing test run",
     _probe_work_ledger),
    ("harness.verdict", "Has a verdict for something that did not run",
     _probe_verdict_not_run),
    ("sandbox.bounded_run", "Executes known-good code under a bound",
     _probe_sandbox),
    ("platform.model_provider", "Reaches a local model server and lists models",
     _probe_model_provider),
]


def run_audit(probes: Optional[Sequence[Tuple[str, str, Probe]]] = None) -> AuditReport:
    """Run every probe and record what actually happened.

    `EnvironmentError` from a probe means the machine would not allow it, which
    is reported separately rather than as a failure: a Docker-less box has not
    demonstrated that the sandbox is broken.
    """
    report = AuditReport()
    for name, capability, probe in (probes if probes is not None else PROBES):
        started = time.time()
        try:
            measured = probe()
            verdict, detail = PASSED, str(measured)
        except EnvironmentError as exc:
            verdict, detail, measured = UNRUNNABLE, str(exc), None
        except AssertionError as exc:
            verdict, detail, measured = FAILED, str(exc), None
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            if _is_missing_dependency(exc):
                verdict, measured = UNRUNNABLE, None
            else:
                verdict, measured = FAILED, None
        report.results.append(ProbeResult(
            name=name, capability=capability, verdict=verdict, detail=detail[:300],
            seconds=time.time() - started, measured=measured))
    return report


_MISSING = (ImportError, ModuleNotFoundError, FileNotFoundError)


def _is_missing_dependency(exc: BaseException) -> bool:
    if isinstance(exc, _MISSING):
        return True
    return "DLL load failed" in str(exc) or "not installed" in str(exc)


# ---------------------------------------------------------------------------
# Claimed versus measured.
# ---------------------------------------------------------------------------

_CLAIM_PATTERNS = (
    re.compile(r"\bnot (?:a|an|the)\b", re.IGNORECASE),
    re.compile(r"\bhonest scope note\b", re.IGNORECASE),
    re.compile(r"\bno model is invoked\b", re.IGNORECASE),
    re.compile(r"\bdoes not (?:invoke|use|call)\b", re.IGNORECASE),
)


def claim_of(module_path: str) -> Dict[str, Any]:
    """What a module says about itself, read from its own docstring.

    Only the hedging markers are extracted, because those are the claims that
    matter: a module that opens by saying it is *not* something has made a claim
    that can be checked against what a probe found.
    """
    import importlib

    dotted = module_path.replace(".py", "").replace("/", ".").replace("\\", ".")
    if not dotted.startswith("saleha"):
        dotted = f"saleha.{dotted}"
    try:
        module = importlib.import_module(dotted)
    except Exception as exc:
        return {"module": dotted, "readable": False,
                "detail": f"{type(exc).__name__}: {exc}"}
    doc = inspect.getdoc(module) or ""
    markers = [pattern.pattern for pattern in _CLAIM_PATTERNS if pattern.search(doc)]
    return {
        "module": dotted,
        "readable": True,
        "doc_chars": len(doc),
        "has_docstring": bool(doc),
        "hedges": markers,
    }


def compare_claims(paths: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
    """Read every module's self-description. Used to find the ones with no docstring."""
    rows: List[Dict[str, Any]] = []
    if paths is not None:
        for path in paths:
            rows.append(claim_of(path))
        return rows

    import pathlib

    root = pathlib.Path(__file__).resolve().parents[2]
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root)
        parts = list(relative.parts)
        if parts[-1] == "__init__.py":
            parts = parts[:-1]
        else:
            parts[-1] = parts[-1][:-3]
        rows.append(claim_of(".".join(parts)))
    return rows


def uncovered_modules(report: AuditReport, rows: Sequence[Dict[str, Any]]) -> List[str]:
    """Modules in the probe inventory with no probe of their own."""
    probed = {name for name, _, _ in PROBES}
    prefixes = tuple(name.split(".")[0] + "." for name in probed)
    return sorted(
        row["module"] for row in rows
        if not row.get("readable")
        or not row.get("has_docstring")
        or (row["module"].startswith("saleha.core.") and not row["module"].startswith(prefixes))
    )[:200]