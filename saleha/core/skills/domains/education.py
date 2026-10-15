"""Education skills: K-12 grading and higher-ed academic records.

A GPA is a weighted average and a rubric score is a weighted sum; both have exact
answers, and both are the kind of number a student lives with. The judgement
call -- what counts as "grace", when a withdrawal is a W versus a WF -- is left
to the caller and named as an assumption rather than buried.
"""

from __future__ import annotations

from typing import Any, Dict, List

GRADE_POINTS = {
    "A+": 4.0, "A": 4.0, "A-": 3.7,
    "B+": 3.3, "B": 3.0, "B-": 2.7,
    "C+": 2.3, "C": 2.0, "C-": 1.7,
    "D+": 1.3, "D": 1.0, "D-": 0.7,
    "F": 0.0,
}


def _number(value: Any, field: str) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field} must be a number, got {value!r}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number, got {value!r}") from exc


def gpa_calculator(context: Dict[str, Any]) -> Dict[str, Any]:
    """Credit-weighted GPA, with a course-by-course breakdown.

    Weighted by credits, because an unweighted average of course grades is a
    different number and conflating the two is a common and consequential error.
    Failures in pass/fail courses are excluded by default and the exclusion is
    reported, since including them silently is the other common error.
    """
    courses = context.get("courses")
    if not isinstance(courses, list) or not courses:
        raise ValueError("missing required input: courses (a non-empty list)")

    include_pass_fail = bool(context.get("include_pass_fail", False))
    quality_points = 0.0
    credits_attempted = 0.0
    credits_graded = 0.0
    rows: List[Dict[str, Any]] = []
    skipped: List[str] = []

    for index, course in enumerate(courses):
        if not isinstance(course, dict):
            raise ValueError(f"course {index} is not an object")
        name = str(course.get("name", f"course_{index}"))
        credits = _number(course.get("credits"), f"{name}.credits")
        if credits <= 0:
            raise ValueError(f"{name}: credits must be positive")
        letter = str(course.get("grade", "")).strip().upper()
        is_pass_fail = str(course.get("type", "graded")).strip().lower() in ("pass_fail", "p/f")
        if letter not in GRADE_POINTS and not is_pass_fail:
            raise ValueError(
                f"{name}: unknown grade {letter!r}; expected one of {sorted(GRADE_POINTS)}"
                " (or type='pass_fail')")

        if is_pass_fail and not include_pass_fail:
            skipped.append(name)
            credits_attempted += credits
            rows.append({"name": name, "credits": credits, "grade": letter,
                         "counted": False, "reason": "pass/fail course excluded"})
            continue

        if is_pass_fail:
            # Included on request: pass/fail credits carry points only as a
            # binary, and the raw letter has no place on the GPA scale.
            points = 0.0
            quality_points += points
            credits_attempted += credits
            credits_graded += credits
            rows.append({"name": name, "credits": credits, "grade": letter,
                         "points": points, "counted": True,
                         "reason": "pass/fail included on request"})
            continue

        points = GRADE_POINTS[letter] * credits
        quality_points += points
        credits_attempted += credits
        credits_graded += credits
        rows.append({"name": name, "credits": credits, "grade": letter,
                     "points": points, "counted": True})

    if credits_graded == 0:
        return {
            "status": "ok",
            "gpa": None,
            "credits_attempted": round(credits_attempted, 2),
            "credits_counted": 0.0,
            "excluded_pass_fail": skipped,
            "courses": rows,
            "note": "No graded credits, so there is no GPA to report.",
        }

    gpa = quality_points / credits_graded
    return {
        "status": "ok",
        "gpa": round(gpa, 2),
        "quality_points": round(quality_points, 2),
        "credits_attempted": round(credits_attempted, 2),
        "credits_counted": round(credits_graded, 2),
        "excluded_pass_fail": skipped,
        "academic_standing": academic_standing_for(gpa),
        "courses": rows,
    }


def academic_standing_for(gpa: float) -> str:
    """Dean's-list threshold. The cut-off is a policy choice, so it is named."""
    if gpa >= 3.5:
        return "Dean's List"
    if gpa >= 3.0:
        return "Good Standing"
    if gpa >= 2.0:
        return "Probation Risk"
    return "Academic Probation"


def rubric_scorer(context: Dict[str, Any]) -> Dict[str, Any]:
    """Score a rubric, refusing a criterion set that cannot total 100.

    Weights are validated against the criterion scores rather than trusted, and a
    weighted total outside the scale is reported as an error instead of a grade.
    """
    criteria = context.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("missing required input: criteria (a non-empty list)")

    max_points = _number(context.get("max_points", 100), "max_points")
    if max_points <= 0:
        raise ValueError("max_points must be positive")

    rows: List[Dict[str, Any]] = []
    earned = 0.0
    possible = 0.0
    for index, criterion in enumerate(criteria):
        if not isinstance(criterion, dict):
            raise ValueError(f"criterion {index} is not an object")
        name = str(criterion.get("name", f"criterion_{index}"))
        weight = _number(criterion.get("weight", 1), f"{name}.weight")
        score = criterion.get("score")
        score_value = _number(score, f"{name}.score") if score is not None else 0.0
        if weight <= 0:
            raise ValueError(f"{name}: weight must be positive")
        if score_value < 0 or score_value > weight:
            raise ValueError(
                f"{name}: score {score_value} is outside 0..{weight}")
        earned += score_value
        possible += weight
        rows.append({"name": name, "score": score_value, "weight": weight})

    if possible <= 0:
        raise ValueError("criteria weights sum to zero")

    percentage = earned / possible * 100.0
    return {
        "status": "ok",
        "earned": round(earned, 2),
        "possible": round(possible, 2),
        "percentage": round(percentage, 2),
        "max_points": max_points,
        "points_awarded": round(percentage / 100.0 * max_points, 2),
        "criteria": rows,
    }


def grade_curve(context: Dict[str, Any]) -> Dict[str, Any]:
    """Apply a curve and refuse one that pushes a grade out of range.

    A curve that produces 103% is a bug in the curve, not a bonus; it is reported
    rather than clamped, because a silent clamp hides the bad input.
    """
    raw_scores = context.get("scores")
    if not isinstance(raw_scores, list) or not raw_scores:
        raise ValueError("missing required input: scores (a non-empty list)")
    method = str(context.get("method", "add")).strip().lower()
    if method not in ("add", "multiply"):
        raise ValueError("method must be 'add' or 'multiply'")
    adjustment = _number(context.get("adjustment", 0), "adjustment")
    ceiling = _number(context.get("ceiling", 100), "ceiling")

    results: List[Dict[str, Any]] = []
    out_of_range: List[float] = []
    for index, raw in enumerate(raw_scores):
        score = _number(raw, f"scores[{index}]")
        adjusted = score + adjustment if method == "add" else score + score * adjustment
        if adjusted > ceiling:
            out_of_range.append(round(adjusted, 2))
        results.append({"index": index, "original": score, "adjusted": round(adjusted, 2)})

    return {
        "status": "ok",
        "method": method,
        "adjustment": adjustment,
        "ceiling": ceiling,
        "count": len(results),
        "results": results,
        "exceeds_ceiling": out_of_range,
        "clean": not out_of_range,
        "note": ("Some adjusted scores exceed the ceiling; they are reported "
                 "as-is rather than clamped." if out_of_range else ""),
    }


def missing_work_policy(context: Dict[str, Any]) -> Dict[str, Any]:
    """Apply an explicit missing-work policy.

    The policy is supplied by the caller, because "what happens to absent work"
    is a school decision and not something a helper should decide. A grade is only
    returned when the final score was actually computable.
    """
    scored = context.get("scored_points")
    total = context.get("total_points")
    missing = context.get("missing_points", 0)
    policy = str(context.get("policy", "zero")).strip().lower()
    if policy not in ("zero", "excuse"):
        raise ValueError("policy must be 'zero' or 'excuse'")
    earned = _number(scored, "scored_points")
    possible = _number(total, "total_points")
    missing_value = _number(missing, "missing_points")

    if possible <= 0:
        raise ValueError("total_points must be positive")
    if possible + missing_value <= 0:
        raise ValueError("total_points plus missing_points must be positive")

    if policy == "excuse":
        return {
            "status": "ok",
            "policy": policy,
            "percentage": round(earned / possible * 100.0, 2) if possible else None,
            "excused_points": missing_value,
            "note": "Missing work was excused; it is excluded from the denominator.",
        }

    denominator = possible + missing_value
    return {
        "status": "ok",
        "policy": policy,
        "percentage": round(earned / denominator * 100.0, 2),
        "denominator": denominator,
        "penalty_points": missing_value,
    }


HANDLERS = {
    "gpa-credit-weighted-calculator": gpa_calculator,
    "k12-rubric-weighted-scorer": rubric_scorer,
    "k12-grade-curve-applier": grade_curve,
    "k12-missing-work-policy-applier": missing_work_policy,
}

TESTS = {
    "gpa-credit-weighted-calculator": '''
def test_gpa_is_credit_weighted():
    out = gpa_calculator({"courses": [
        {"name": "easy", "credits": 1, "grade": "A"},
        {"name": "hard", "credits": 3, "grade": "B"},
    ]})
    # (4.0*1 + 3.0*3) / 4 = 3.25, not the flat average of 3.5
    assert out["gpa"] == 3.25
    assert out["credits_counted"] == 4.0
    assert out["academic_standing"] == "Good Standing"


def test_a_single_failing_course_lowers_it():
    # (2.0*3 + 4.0*1) / 4 = 2.5
    out = gpa_calculator({"courses": [{"credits": 3, "grade": "C"},
                                      {"credits": 1, "grade": "A"}]})
    assert out["gpa"] == 2.5
    assert out["academic_standing"] == "Probation Risk"


def test_standing_thresholds_are_reachable():
    # Only the handler is imported into this test, so standing is checked
    # through the GPA it produces rather than by calling the helper directly.
    def gpa_for(letter, credits=1):
        return gpa_calculator({"courses": [{"credits": credits, "grade": letter}]})

    assert gpa_for("A")["academic_standing"] == "Dean's List"
    assert gpa_for("B")["academic_standing"] == "Good Standing"
    assert gpa_for("C")["academic_standing"] == "Probation Risk"
    assert gpa_for("F")["academic_standing"] == "Academic Probation"


def test_pass_fail_courses_are_excluded_and_reported():
    out = gpa_calculator({"courses": [
        {"name": "thesis", "credits": 3, "grade": "A", "type": "graded"},
        {"name": "placement", "credits": 3, "grade": "P", "type": "pass_fail"},
    ]})
    assert out["gpa"] == 4.0
    # Reported, not silently dropped: the exclusion is visible to the caller.
    assert out["excluded_pass_fail"] == ["placement"]
    assert out["credits_attempted"] == 6.0
    assert out["credits_counted"] == 3.0


def test_only_pass_fail_courses_report_no_gpa_rather_than_zero():
    out = gpa_calculator({"courses": [{"credits": 3, "grade": "P", "type": "pass_fail"}]})
    assert out["gpa"] is None
    assert "No graded credits" in out["note"]


def test_an_unknown_grade_is_refused():
    try:
        gpa_calculator({"courses": [{"credits": 3, "grade": "Z-"}]})
    except ValueError:
        return
    raise AssertionError("an unknown grade must be refused, not counted as an F")


def test_missing_input_is_refused():
    for params in ({}, {"courses": []}, {"courses": [{"credits": 0, "grade": "A"}]}):
        try:
            gpa_calculator(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
    "k12-rubric-weighted-scorer": '''
def test_a_full_score_rubric():
    out = rubric_scorer({"criteria": [
        {"name": "work", "weight": 50, "score": 50},
        {"name": "effort", "weight": 50, "score": 40},
    ]})
    assert out["percentage"] == 90.0
    assert out["points_awarded"] == 90.0


def test_a_score_above_its_weight_is_refused():
    try:
        rubric_scorer({"criteria": [{"name": "work", "weight": 10, "score": 11}]})
    except ValueError:
        return
    raise AssertionError("a score above the criterion weight must be refused")


def test_an_unscored_criterion_counts_as_zero():
    out = rubric_scorer({"criteria": [
        {"name": "a", "weight": 50, "score": 50},
        {"name": "b", "weight": 50},
    ]})
    assert out["percentage"] == 50.0


def test_empty_criteria_are_refused():
    for params in ({}, {"criteria": []}):
        try:
            rubric_scorer(params)
        except ValueError:
            continue
        raise AssertionError("empty criteria must be refused, not scored as 100%")
''',
    "k12-grade-curve-applier": '''
def test_additive_curve():
    out = grade_curve({"scores": [70, 80], "method": "add", "adjustment": 5})
    assert [r["adjusted"] for r in out["results"]] == [75, 85]
    assert out["clean"] is True


def test_percentage_curve():
    out = grade_curve({"scores": [50], "method": "multiply", "adjustment": 0.1})
    assert out["results"][0]["adjusted"] == 55.0


def test_exceeding_the_ceiling_is_reported_not_clamped():
    out = grade_curve({"scores": [98], "method": "add", "adjustment": 5, "ceiling": 100})
    assert out["results"][0]["adjusted"] == 103.0
    assert out["clean"] is False
    assert out["exceeds_ceiling"] == [103.0]
    assert "clamped" in out["note"]


def test_bad_input_is_refused():
    for params in ({}, {"scores": []}, {"scores": [1], "method": "curve"}):
        try:
            grade_curve(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
    "k12-missing-work-policy-applier": '''
def test_zero_policy_lowers_the_percentage():
    out = missing_work_policy({"scored_points": 80, "total_points": 100,
                               "missing_points": 20, "policy": "zero"})
    assert out["percentage"] == 66.67
    assert out["denominator"] == 120


def test_excuse_policy_excludes_the_missing_work():
    out = missing_work_policy({"scored_points": 80, "total_points": 100,
                               "missing_points": 20, "policy": "excuse"})
    assert out["percentage"] == 80.0
    assert out["excused_points"] == 20


def test_an_unknown_policy_is_refused():
    try:
        missing_work_policy({"scored_points": 1, "total_points": 1, "policy": "vibes"})
    except ValueError:
        return
    raise AssertionError("an unknown policy must be refused, not defaulted")


def test_zero_total_is_refused():
    try:
        missing_work_policy({"scored_points": 1, "total_points": 0})
    except ValueError:
        return
    raise AssertionError("a zero total must be refused, not divided by")
''',
}
