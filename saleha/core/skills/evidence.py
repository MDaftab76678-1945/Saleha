"""What a skill found, and what it could not determine. Always both.

REA went from nothing to roughly 250,000 GitHub stars in October 2026, and the
thing worth copying is not the decompiling -- it connects Ghidra, JADX and IDA,
all of which are older than most of its users. The thing worth copying is that
each of its findings carries provenance and an explicit list of what the analysis
could not establish.

Then an independent test (System Design Academy, Electron API Demos app) found
where that model does not hold up, and the finding matters more than the star
count. REA reported all 30 code locations correctly. It also:

  * recorded 0 of the 8 paths where the app replies back to its windows;
  * counted 1 window where the app actually creates 8;
  * missed 4 files that grant full Node.js system access;
  * and flagged none of those gaps.

An agent reading only REA's output reaches a wrong conclusion, because "REA did
not report it" and "REA does not have it" look identical in the output. Silence
reads as absence, and absence reads as a negative result.

So this is structural rather than optional. Every skill result carries an
`Evidence` with three fields that cannot be empty by accident:

    found              what was actually produced
    not_determined     what this run could not establish
    coverage           the scope that was examined, and what was outside it

`not_determined` is not a disclaimer bolted on afterwards. It is the field that
has to be filled in, and a skill that found nothing has to say so in it rather
than returning an empty result -- which is the failure this exists to end.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

# Reasons a gap is recorded, so a caller can tell a missing file from a missing
# permission. Both read as "nothing" without this.
GAP_NOT_APPLICABLE = "not_applicable"
GAP_NO_EVIDENCE = "no_evidence_found"
GAP_OUT_OF_SCOPE = "outside_examined_scope"
GAP_UNRUNNABLE = "could_not_be_run"
GAP_REFUSED = "refused_to_guess"
GAP_MODEL_UNVERIFIED = "model_output_not_checked"
GAP_UNKNOWN_INPUT = "input_insufficient"


@dataclass
class Evidence:
    """The two halves of any result, kept separate on purpose."""
    found: List[str] = field(default_factory=list)
    not_determined: List[str] = field(default_factory=list)
    coverage: Dict[str, Any] = field(default_factory=dict)
    reasons: Dict[str, str] = field(default_factory=dict)

    def note_found(self, item: str) -> None:
        if item and item not in self.found:
            self.found.append(item)

    def note_gap(self, item: str, reason: str = GAP_NO_EVIDENCE) -> None:
        """Record something this run could not establish."""
        if item and item not in self.not_determined:
            self.not_determined.append(item)
            self.reasons[item] = reason

    def note_scope(self, examined: Sequence[str], not_examined: Sequence[str]) -> None:
        self.coverage = {
            "examined": sorted(examined),
            "not_examined": sorted(not_examined),
            "examined_count": len(examined),
            "not_examined_count": len(not_examined),
            "complete": not not_examined,
        }
        for item in not_examined:
            self.note_gap(item, GAP_OUT_OF_SCOPE)

    @property
    def complete(self) -> bool:
        """True only when something was found *and* nothing was left undetermined."""
        return bool(self.found) and not self.not_determined

    def to_dict(self) -> Dict[str, Any]:
        return {
            "found": list(self.found),
            "not_determined": list(self.not_determined),
            "coverage": dict(self.coverage),
            "reasons": dict(self.reasons),
            "complete": self.complete,
            "found_count": len(self.found),
            "not_determined_count": len(self.not_determined),
        }

    def summary(self) -> str:
        found = f"{len(self.found)} found"
        gaps = (f", {len(self.not_determined)} not determined"
                if self.not_determined else ", nothing undetermined")
        return f"{found}{gaps}"


def evidence_from_result(result: Dict[str, Any], mode: str = "handler",
                         verification: Optional[Dict[str, Any]] = None) -> Evidence:
    """Derive an `Evidence` from whatever a skill actually returned.

    The point is the gap half. A handler that computed a number has found
    something and determined everything it looked at. A model reply has *not*
    been checked, and that has to appear in `not_determined` rather than being
    left for the reader to notice is missing.
    """
    evidence = Evidence()

    if not isinstance(result, dict):
        evidence.note_gap("the skill returned no structured result", GAP_UNKNOWN_INPUT)
        return evidence

    if not result.get("success", False):
        reason = str(result.get("error") or result.get("status") or "unspecified failure")
        evidence.note_gap(f"nothing was produced: {reason}", GAP_REFUSED)
        evidence.note_scope([], ["the requested work"])
        return evidence

    if mode == "handler":
        evidence.note_found(_describe_handler_output(result))
        # An empty field is not a gap. `hipaa-safe-harbor-deidentify` returning
        # `identifiers_removed: {}` for a note with nothing in it is the correct
        # answer, and reporting it as "could not be determined" taught this the
        # wrong lesson: a gap list that cries wolf stops being read.
        #
        # A handler states its own gaps when it has any -- refusing a dose over a
        # ceiling, refusing a disconnected graph -- and those show up as an
        # explicit refusal below. Nothing is inferred here.
        # `key`, not `field`: `field` is dataclasses.field at module scope and a
        # loop variable of that name shadows it for the rest of the function.
        for key, value in sorted(result.items()):
            if key in ("skill", "domain", "success", "execution_mode", "status"):
                continue
            if value is True and str(key).startswith(("refused", "exceeds", "all_clean")):
                evidence.note_gap(f"the handler reported {key}", GAP_REFUSED)
            if value is False and str(key).startswith(("clean", "safe_harbor", "reconciles",
                                                         "compliant", "verified")):
                # A False here is a finding, not a gap: the handler checked and
                # the check did not pass. Saying "nothing determined" would be
                # wrong, because something was determined and it was negative.
                evidence.note_found(f"the handler reported {key} is False")
        return evidence

    output = str(result.get("output", "") or "").strip()
    if output:
        evidence.note_found(f"the model returned {len(output)} characters of answer")
    else:
        evidence.note_gap("the model returned no text", GAP_NO_EVIDENCE)

    if verification is not None:
        verdict = str(verification.get("verdict", ""))
        if verification.get("verified"):
            evidence.note_found(f"its code ran ({verdict})")
            evidence.note_scope(["the code the model produced"], [])
        else:
            evidence.note_gap(
                f"the answer was not executed or checked ({verdict})",
                GAP_MODEL_UNVERIFIED)
            evidence.note_scope(["the text the model produced"],
                                ["whether the text does what it claims"])
    else:
        evidence.note_gap("the answer was not executed or checked",
                          GAP_MODEL_UNVERIFIED)
        evidence.note_scope(["the text the model produced"],
                            ["whether the text does what it claims"])
    return evidence


def _describe_handler_output(result: Dict[str, Any]) -> str:
    """The one-line summary of what a handler produced."""
    for key in ("total", "distance", "percentage", "gpa", "balance", "result", "output"):
        if key in result and result[key] not in (None, "", [], {}):
            return f"{key} = {result[key]}"
    counted = [f"{k}={len(v)}" for k, v in sorted(result.items())
               if isinstance(v, list) and v]
    if counted:
        return ", ".join(counted[:4])
    return "the handler ran and returned a result"


def report_gaps(result: Dict[str, Any]) -> Dict[str, Any]:
    """A coverage report for one result: the part a caller most needs to read.

    Rendered as a plain string so a CLI can print it and a log can keep it, and
    as the dict it came from so a program can act on it.
    """
    evidence = result.get("evidence") if isinstance(result, dict) else None
    if not isinstance(evidence, dict):
        return {"has_evidence": False,
                "message": "this result carries no evidence record"}
    found = evidence.get("found", [])
    gaps = evidence.get("not_determined", [])
    coverage = evidence.get("coverage", {})
    lines = [
        f"found {len(found)}:" + ("; ".join(found[:4]) if found else " nothing"),
        f"not determined {len(gaps)}:" + ("; ".join(gaps[:4]) if gaps else " nothing"),
    ]
    if coverage:
        lines.append(
            f"examined {coverage.get('examined_count', 0)} of "
            f"{coverage.get('examined_count', 0) + coverage.get('not_examined_count', 0)} "
            f"({coverage.get('examined', [])[:5]})")
    return {
        "has_evidence": True,
        "found": found,
        "not_determined": gaps,
        "reasons": evidence.get("reasons", {}),
        "coverage": coverage,
        "complete": evidence.get("complete", False),
        "text": "\n".join(lines),
    }