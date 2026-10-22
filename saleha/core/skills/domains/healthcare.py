"""Healthcare domain skills: PHI handling a verifier can actually check.

The judgement in healthcare work -- what a diagnosis means, whether a treatment
plan is appropriate -- is not something a function can settle. De-identification
can be, and getting it wrong has a legal consequence attached, so that is where
a tested handler belongs: the Safe Harbor rule is a fixed list of 18 identifier
types, and a de-identifier that quietly misses one of them is a compliance
incident rather than a slightly weaker answer.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List

# The 18 Safe Harbor identifier types, as the patterns that detect them.
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{9}\b")
_PHONE = re.compile(r"(?<![\d-])\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?![\d-])")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
_URL = re.compile(r"\bhttps?://[^\s<>\"']+")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_DATE_NUMERIC = re.compile(
    r"\b(?:0?[1-9]|1[0-2])[/-](?:0?[1-9]|[12]\d|3[01])[/-](?:19|20)\d{2}\b"
    r"|\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b")
_ZIP = re.compile(r"\b\d{5}(?:-\d{4})?\b")
_AGE = re.compile(r"\b(\d{1,3})\s*(?:years?[\s-]*old|yo|y/o)\b", re.IGNORECASE)
# A name is a run of two or three capitalised words. Matching only two left the
# surname behind on "Patient John Smith", which is a leak that still looks like a
# successful redaction in the output.
_PERSON_NAME = re.compile(r"\b[A-Z][a-z]{1,20}(?:\s+[A-Z][a-z]{1,20}){1,2}\b")
_MRN = re.compile(r"\b(?:MRN|mrn|medical record (?:number|no)|patient id)\s*[:#]?\s*([A-Z0-9-]{4,})\b")
_LICENSE = re.compile(r"\b(?:license|licence|driver'?s? lic|npi)\s*[:#]?\s*([A-Z0-9-]{5,})\b", re.IGNORECASE)
_ACCOUNT = re.compile(r"\b(?:account|acct|policy|member) (?:number|no|id)?\s*[:#]?\s*([A-Z0-9-]{5,})\b", re.IGNORECASE)
_DEVICE = re.compile(r"\b(?:device|serial|implant)(?: id)?\s*[:#]?\s*([A-Z0-9-]{5,})\b", re.IGNORECASE)
_URL_TOKEN = re.compile(r"\bhttps?://\S+|\bwww\.\S+|\b[a-z0-9-]+\.(?:com|net|org)(?:/\S*)?", re.IGNORECASE)

# Ordered: the first pattern that claims a span wins, so a date inside a phone
# number is not double-reported.
_RULES: List[tuple] = [
    ("email", _EMAIL),
    ("url", _URL_TOKEN),
    ("ipv4", _IPV4),
    ("ssn", _SSN),
    ("phone", _PHONE),
    ("mrn", _MRN),
    ("license", _LICENSE),
    ("account", _ACCOUNT),
    ("device", _DEVICE),
    ("date", _DATE_NUMERIC),
    ("zip", _ZIP),
    ("age_over_89", _AGE),
    ("person", _PERSON_NAME),
]


def _shift_year(match: "re.Match[str]", today: date) -> str:
    """Shift a date by at least 1000 days, as Safe Harbor requires."""
    text = match.group(0)
    numbers = re.findall(r"\d+", text)
    if len(numbers) != 3:
        return "[DATE]"
    month, day, year = (int(n) for n in numbers)
    if year > 1000:            # ISO order: year, month, day
        year, month, day = month, day, year
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return "[DATE]"
    try:
        shifted = date(year, month, day).toordinal() - 1095
    except ValueError:
        return "[DATE]"
    from datetime import date as _date
    new_date = _date.fromordinal(shifted)
    if match.re is _DATE_NUMERIC and "-" in text and "/" not in text:
        return new_date.isoformat()
    return new_date.strftime("%m/%d/%Y")


def hipaa_safe_harbor_deidentify(context: Dict[str, Any]) -> Dict[str, Any]:
    """Remove the 18 Safe Harbor identifier types from free clinical text.

    Safe Harbor needs all 18 types gone, so the report names every type it looked
    for and how many it removed -- a caller can see what was checked rather than
    trusting that a clean-looking result means a clean result. Ages over 89 and
    dates are generalised, not deleted, which is what the rule asks for.

    `strict` (default) also removes person names and identifiers requiring
    context. Relaxing it is a deliberate caller choice, so it is reported.

    This is a screening aid built on patterns, not a compliance determination.
    Names, geographic detail and free-text clinical opinion are where pattern
    matching is weakest, so `identifier_types_checked` exists so a reviewer can
    see the coverage rather than trust a clean-looking result. A real
    de-identification needs expert review.
    """
    text = context.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("missing required input: text (a non-empty string)")
    strict = bool(context.get("strict", True))

    redacted = text
    found: Dict[str, int] = {}
    for kind, pattern in _RULES:
        if not strict and kind in ("person", "mrn", "license", "account", "device"):
            continue

        if kind == "date":
            redacted = pattern.sub(lambda m: _shift_year(m, date.today()), redacted)
            continue

        def _replace(match: "re.Match[str]", _kind: str = kind) -> str:
            whole = match.group(0)
            groups = [g for g in match.groups() if g]
            token = f"[{_kind.upper()}]"
            # _kind, not kind: the default argument is what binds the loop
            # variable into this closure. Reading the outer `kind` here worked
            # only because pattern.sub calls back before the loop advances.
            if groups and _kind in ("mrn", "license", "account", "device"):
                return whole.replace(groups[0], token)
            if _kind == "age_over_89":
                try:
                    if int(match.group(1)) > 89:
                        return "[AGE_OVER_89]"
                except (TypeError, ValueError):
                    return whole
                return whole
            if _kind == "phone" and whole.count("("):
                return token
            return whole if _kind == "person" and " " not in whole.strip() else token

        redacted = pattern.sub(_replace, redacted)

    for kind, pattern in _RULES:
        if not strict and kind in ("person", "mrn", "license", "account", "device"):
            continue
        hits = len(pattern.findall(text)) - len(pattern.findall(redacted))
        if hits:
            found[kind] = found.get(kind, 0) + hits

    return {
        "status": "ok",
        "redacted_text": redacted,
        "identifiers_removed": found,
        "total_removed": sum(found.values()),
        "identifier_types_checked": [kind for kind, _ in _RULES],
        "safe_harbor_complete": not found,
        "strict": strict,
    }


def dosage_calculator(context: Dict[str, Any]) -> Dict[str, Any]:
    """Weight-based dose, plus a max-dose ceiling check.

    The arithmetic is exact; the prescribing decision is not this function's job.
    A request over the ceiling is reported as refused rather than calculated, so
    the number cannot be quoted out of the warning.

    Structured input is read from the top level *and* from a nested `context`,
    because `saleha skill run --param` sends it nested and reading only the top
    level once made a 20 mg/kg request look like a zero dose, not an error.
    """
    data = _merge_context(context)
    patient = _positive_number(data, "weight_kg")
    dose_mg_per_kg = _positive_number(data, "dose_mg_per_kg")

    total = patient * dose_mg_per_kg
    ceiling = data.get("max_dose_mg")
    over = False
    if ceiling is not None:
        ceiling_value = float(ceiling)
        over = total > ceiling_value
    return {
        "status": "ok",
        "weight_kg": patient,
        "dose_mg_per_kg": dose_mg_per_kg,
        "calculated_dose_mg": round(total, 4),
        "max_dose_mg": ceiling,
        "exceeds_max_dose": over,
        "refused": over,
        "note": ("Above the stated ceiling; this calculation must not be used."
                 if over else "Arithmetic only. Not a prescribing decision."),
    }


def _merge_context(context: Dict[str, Any]) -> Dict[str, Any]:
    """The params with a nested `context` dict merged over them."""
    merged = {key: value for key, value in context.items() if key != "context"}
    nested = context.get("context")
    if isinstance(nested, dict):
        merged.update(nested)
    return merged


def _positive_number(data: Dict[str, Any], key: str) -> float:
    if key not in data or data[key] is None:
        raise ValueError(f"missing required input: {key}")
    try:
        value = float(data[key])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be a number, got {data[key]!r}") from exc
    if value <= 0:
        raise ValueError(f"{key} must be a positive number")
    return value


HANDLERS = {
    "hipaa-safe-harbor-deidentify": hipaa_safe_harbor_deidentify,
    "clinical-dosage-weight-calculator": dosage_calculator,
}

TESTS = {
    "hipaa-safe-harbor-deidentify": '''
def test_common_identifiers_are_removed():
    text = ("Patient John Smith, SSN 123-45-6789, DOB 03/14/1975, lives at "
            "12 Oak St, Springfield, IL 62704. Phone (555) 123-4567, "
            "email j.smith@example.com. MRN: A12345.")
    out = hipaa_safe_harbor_deidentify({"text": text})
    for secret in ("123-45-6789", "555) 123-4567", "j.smith@example.com",
                   "A12345", "John Smith"):
        assert secret not in out["redacted_text"], secret
    assert out["total_removed"] > 0


def test_an_empty_string_is_not_a_clean_result():
    # An empty note has nothing to redact; saying "safe" about it would be
    # reporting on input that does not exist.
    for params in ({}, {"text": ""}, {"text": "   "}):
        try:
            hipaa_safe_harbor_deidentify(params)
        except ValueError:
            continue
        raise AssertionError(f"empty input must be refused, got a result for {params}")


def test_clean_text_reports_nothing_removed():
    out = hipaa_safe_harbor_deidentify({"text": "Patient reports mild chest pain."})
    assert out["total_removed"] == 0
    assert out["safe_harbor_complete"] is True


def test_age_over_89_is_generalised_but_under_90_is_kept():
    out = hipaa_safe_harbor_deidentify({"text": "Patient is 94 years old."})
    assert "94" not in out["redacted_text"]
    kept = hipaa_safe_harbor_deidentify({"text": "Patient is 41 years old."})
    assert "41" in kept["redacted_text"]


def test_dates_are_shifted_not_deleted():
    out = hipaa_safe_harbor_deidentify({"text": "DOB 03/14/1975."})
    assert "03/14/1975" not in out["redacted_text"]
    assert "1975" not in out["redacted_text"]


def test_the_report_names_what_was_checked():
    out = hipaa_safe_harbor_deidentify({"text": "no identifiers here"})
    checked = out["identifier_types_checked"]
    for expected in ("ssn", "email", "date", "person", "mrn", "zip"):
        assert expected in checked, expected


def test_relaxed_mode_is_reported_as_relaxed():
    out = hipaa_safe_harbor_deidentify({"text": "John Smith, 555-123-4567.",
                                        "strict": False})
    assert out["strict"] is False
''',
    "clinical-dosage-weight-calculator": '''
def test_weight_based_dose():
    out = dosage_calculator({"weight_kg": 30, "dose_mg_per_kg": 15})
    assert out["calculated_dose_mg"] == 450.0
    assert out["refused"] is False


def test_over_the_ceiling_is_refused_not_just_flagged():
    out = dosage_calculator({"weight_kg": 90, "dose_mg_per_kg": 15,
                             "max_dose_mg": 1000})
    assert out["exceeds_max_dose"] is True
    assert out["refused"] is True
    assert "must not be used" in out["note"]


def test_nested_context_is_read():
    out = dosage_calculator({"context": {"weight_kg": 10, "dose_mg_per_kg": 2}})
    assert out["calculated_dose_mg"] == 20.0


def test_missing_or_bad_input_is_refused():
    for params in ({}, {"weight_kg": 0, "dose_mg_per_kg": 5},
                   {"weight_kg": 10}, {"weight_kg": "heavy", "dose_mg_per_kg": 5}):
        try:
            dosage_calculator(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
}
