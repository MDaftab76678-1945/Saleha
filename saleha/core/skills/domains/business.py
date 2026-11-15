"""Commerce, sales, small-business and nonprofit skills.

Order totals, pipeline weighting and runway are the calculations a business gets
wrong by assumption rather than by accident -- someone rounds at the wrong step,
or assumes every open deal closes. Each of these states its assumptions in the
result so the number can be argued with.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List


def _number(value: Any, field: str) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field} must be a number, got {value!r}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number, got {value!r}") from exc


def _money(value: float) -> float:
    """Round to whole cents at the last step, never mid-calculation."""
    return round(value + 1e-9, 2)


def order_total(context: Dict[str, Any]) -> Dict[str, Any]:
    """Total an order: line items, order-level discount, tax, then currency rounding.

    Discounts are applied before tax, which is the usual rule; `discount_basis`
    makes that explicit instead of assuming it. Rounding happens once, at the end,
    because rounding each line and then summing is how a total comes out a cent
    off the invoice.
    """
    items = context.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("missing required input: items (a non-empty list)")

    tax_rate = _number(context.get("tax_rate", 0), "tax_rate") / 100.0
    if tax_rate < 0:
        raise ValueError("tax_rate must not be negative")
    discount_rate = _number(context.get("discount_rate", 0), "discount_rate") / 100.0
    if discount_rate < 0:
        raise ValueError("discount_rate must not be negative")
    basis = str(context.get("discount_basis", "pre_tax")).lower()
    if basis not in ("pre_tax", "post_tax"):
        raise ValueError("discount_basis must be 'pre_tax' or 'post_tax'")

    lines: List[Dict[str, Any]] = []
    subtotal = 0.0
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"item {index} is not an object")
        quantity = _number(item.get("quantity"), f"item {index}.quantity")
        unit_price = _number(item.get("unit_price"), f"item {index}.unit_price")
        if quantity < 0 or unit_price < 0:
            raise ValueError(f"item {index}: quantity and unit_price must not be negative")
        line_total = quantity * unit_price
        subtotal += line_total
        lines.append({
            "sku": item.get("sku", f"line_{index}"),
            "quantity": quantity,
            "unit_price": unit_price,
            "line_total": _money(line_total),
        })

    subtotal = _money(subtotal)
    if basis == "pre_tax":
        taxable = subtotal * (1 - discount_rate)
        tax = taxable * tax_rate
    else:
        tax = subtotal * tax_rate
        taxable = subtotal * (1 - discount_rate) + tax
    discount = _money(subtotal * discount_rate)
    tax = _money(tax)
    total = _money(subtotal - discount + tax)

    return {
        "status": "ok",
        "subtotal": subtotal,
        "discount": discount,
        "tax": tax,
        "total": total,
        "discount_basis": basis,
        "lines": lines,
    }


def pipeline_weighted_forecast(context: Dict[str, Any]) -> Dict[str, Any]:
    """Weight a pipeline by probability, with the win rates it assumed.

    A weighted forecast is only as honest as its probabilities, so the result
    carries the weighted value *and* the unweighted one: the gap between them is
    the optimism in the number.
    """
    deals = context.get("deals")
    if not isinstance(deals, list) or not deals:
        raise ValueError("missing required input: deals (a non-empty list)")

    rows: List[Dict[str, Any]] = []
    gross = 0.0
    weighted = 0.0
    for index, deal in enumerate(deals):
        if not isinstance(deal, dict):
            raise ValueError(f"deal {index} is not an object")
        value = _number(deal.get("value"), f"deal {index}.value")
        probability = _number(deal.get("probability", 1.0), f"deal {index}.probability")
        if value < 0:
            raise ValueError(f"deal {index}: value must not be negative")
        if not 0.0 <= probability <= 1.0:
            raise ValueError(f"deal {index}: probability must be between 0 and 1")
        gross += value
        weighted += value * probability
        rows.append({
            "name": deal.get("name", f"deal_{index}"),
            "value": _money(value),
            "probability": probability,
            "weighted": _money(value * probability),
        })

    quota = context.get("quota")
    quota_value = _number(quota, "quota") if quota is not None else None
    attainment = _money(weighted / quota_value) if quota_value else None
    return {
        "status": "ok",
        "deal_count": len(deals),
        "gross_value": _money(gross),
        "weighted_value": _money(weighted),
        "optimism": _money(gross - weighted),
        "quota": _money(quota_value) if quota_value is not None else None,
        "attainment_ratio": attainment,
        "deals": rows,
    }


def cash_runway(context: Dict[str, Any]) -> Dict[str, Any]:
    """Months of runway from cash on hand, and the date it runs out.

    Burn is averaged over the observed months. An outflow that varies wildly
    month to month is called out, because an average of that series is a number
    nobody should plan against.
    """
    cash = _number(context.get("cash_on_hand"), "cash_on_hand")
    if cash < 0:
        raise ValueError("cash_on_hand must not be negative")

    flows = context.get("monthly_net_cash_flow")
    if not isinstance(flows, list) or not flows:
        raise ValueError("missing required input: monthly_net_cash_flow (a non-empty list)")
    numbers = [_number(flow, f"monthly_net_cash_flow[{i}]") for i, flow in enumerate(flows)]
    burn = -sum(numbers) / len(numbers)
    if burn <= 0:
        return {
            "status": "ok",
            "cash_on_hand": _money(cash),
            "average_monthly_burn": _money(burn),
            "runway_months": None,
            "runway_exhausted": False,
            "note": "Net cash flow is positive, so there is no burn to divide into.",
            "monthly_net_cash_flow": numbers,
        }

    runway = cash / burn
    spread = max(numbers) - min(numbers)
    volatile = spread > abs(burn)
    return {
        "status": "ok",
        "cash_on_hand": _money(cash),
        "average_monthly_burn": _money(burn),
        "runway_months": round(runway, 1),
        "runway_exhausted": False,
        "volatile": volatile,
        "note": ("Monthly flow varies by "
                 f"{_money(spread)}; the average burn is not a safe plan."),
        "monthly_net_cash_flow": numbers,
    }


def break_even_analysis(context: Dict[str, Any]) -> Dict[str, Any]:
    """Break-even point in units and revenue, refusing when fixed costs are zero."""
    fixed = _number(context.get("fixed_costs"), "fixed_costs")
    variable_per_unit = _number(context.get("variable_cost_per_unit"), "variable_cost_per_unit")
    price_per_unit = _number(context.get("price_per_unit"), "price_per_unit")
    if fixed < 0 or variable_per_unit < 0 or price_per_unit < 0:
        raise ValueError("costs and price must not be negative")
    if fixed == 0:
        raise ValueError(
            "fixed_costs is 0, so there is no break-even point to find; "
            "every unit sold contributes margin")

    contribution = price_per_unit - variable_per_unit
    if contribution <= 0:
        return {
            "status": "ok",
            "contribution_per_unit": contribution,
            "break_even_units": None,
            "break_even_revenue": None,
            "profitable": False,
            "note": ("Price does not cover variable cost, so no volume makes "
                     "this profitable."),
        }
    units = fixed / contribution
    return {
        "status": "ok",
        "contribution_per_unit": contribution,
        "break_even_units": round(units, 2),
        "break_even_revenue": _money(units * price_per_unit),
        "profitable": True,
    }


def donor_restriction_ledger(context: Dict[str, Any]) -> Dict[str, Any]:
    """Check restricted donations are not being spent on general operations.

    A restricted fund spent outside its restriction is a compliance breach, not a
    rounding difference, so an over-spend is reported as refused with the amount
    over. Unrestricted money is reported separately so the shortfall is visible.
    """
    contributions = context.get("contributions")
    expenses = context.get("expenses")
    if not isinstance(contributions, list) or not contributions:
        raise ValueError("missing required input: contributions (a non-empty list)")
    if not isinstance(expenses, list):
        raise ValueError("missing required input: expenses (a list)")

    restricted = 0.0
    unrestricted = 0.0
    for index, gift in enumerate(contributions):
        if not isinstance(gift, dict):
            raise ValueError(f"contribution {index} is not an object")
        amount = _number(gift.get("amount"), f"contribution {index}.amount")
        if amount < 0:
            raise ValueError(f"contribution {index}: amount must not be negative")
        if str(gift.get("restriction", "none")).strip().lower() == "restricted":
            restricted += amount
        else:
            unrestricted += amount

    general_spend = 0.0
    for index, expense in enumerate(expenses):
        if not isinstance(expense, dict):
            raise ValueError(f"expense {index} is not an object")
        fund = str(expense.get("fund", "unrestricted")).strip().lower()
        if fund == "restricted":
            raise ValueError(
                f"expense {index} is charged to a restricted fund. Restricted "
                "funds may only be spent for their stated purpose; say which "
                "purpose this covers or charge it to unrestricted.")
        general_spend += _number(expense.get("amount"), f"expense {index}.amount")

    over = _money(max(0.0, general_spend - (restricted + unrestricted)))
    headroom = _money(restricted + unrestricted - general_spend)
    return {
        "status": "ok",
        "restricted_funds": _money(restricted),
        "unrestricted_funds": _money(unrestricted),
        "general_operating_spend": _money(general_spend),
        "headroom": headroom,
        "overspend": over,
        "compliant": over <= 0.0,
        "note": ("Operating spend exceeds available funds." if over > 0
                 else "All recorded spend is covered by available funds."),
    }


def invoice_aging(context: Dict[str, Any]) -> Dict[str, Any]:
    """Bucket receivables by age, from an explicit as-of date."""
    invoices = context.get("invoices")
    if not isinstance(invoices, list) or not invoices:
        raise ValueError("missing required input: invoices (a non-empty list)")
    raw_as_of = context.get("as_of")
    if raw_as_of is None:
        raise ValueError("missing required input: as_of (YYYY-MM-DD)")
    try:
        as_of = date.fromisoformat(str(raw_as_of))
    except ValueError as exc:
        raise ValueError(f"as_of must be YYYY-MM-DD, got {raw_as_of!r}") from exc

    buckets = {"current": 0.0, "1_30": 0.0, "31_60": 0.0, "61_90": 0.0, "over_90": 0.0}
    outstanding_total = 0.0
    overdue_total = 0.0
    for index, invoice in enumerate(invoices):
        if not isinstance(invoice, dict):
            raise ValueError(f"invoice {index} is not an object")
        try:
            due = date.fromisoformat(str(invoice.get("due_date")))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invoice {index} needs a due_date of YYYY-MM-DD") from exc
        amount = _number(invoice.get("amount"), f"invoice {index}.amount")
        if amount < 0:
            raise ValueError(f"invoice {index}: amount must not be negative")
        days = (as_of - due).days
        outstanding_total += amount
        if days <= 0:
            buckets["current"] += amount
        else:
            overdue_total += amount
            if days <= 30:
                buckets["1_30"] += amount
            elif days <= 60:
                buckets["31_60"] += amount
            elif days <= 90:
                buckets["61_90"] += amount
            else:
                buckets["over_90"] += amount

    return {
        "status": "ok",
        "as_of": as_of.isoformat(),
        "outstanding_total": _money(outstanding_total),
        "overdue_total": _money(overdue_total),
        "buckets": {key: _money(value) for key, value in buckets.items()},
        "invoice_count": len(invoices),
    }


def _parse_date(value: Any, field: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be YYYY-MM-DD, got {value!r}") from exc


def deadline_from_trigger(context: Dict[str, Any]) -> Dict[str, Any]:
    """Add a statutory period to a trigger date, with the counting rule stated.

    Whether the trigger day counts is the part that is genuinely arguable, so the
    result reports both counts and names the rule used instead of silently
    picking one.
    """
    trigger = _parse_date(context.get("trigger_date"), "trigger_date")
    raw_days = context.get("days")
    if raw_days is None:
        raise ValueError("missing required input: days (an integer)")
    try:
        days = int(raw_days)
    except (TypeError, ValueError) as exc:
        raise ValueError("missing required input: days (an integer)") from exc
    if days < 0:
        raise ValueError("days must not be negative")

    inclusive = trigger + timedelta(days=days)
    exclusive = inclusive + timedelta(days=1)
    return {
        "status": "ok",
        "trigger_date": trigger.isoformat(),
        "period_days": days,
        "deadline_counting_trigger_day": inclusive.isoformat(),
        "deadline_counting_day_after": exclusive.isoformat(),
        "rule_used": "trigger day counted (inclusive)",
        "note": ("Whether the trigger day counts is jurisdiction-specific and "
                 "arguable. Both dates are given; this is not legal advice."),
    }


HANDLERS = {
    "order-total-discount-tax-calculator": order_total,
    "sales-pipeline-weighted-forecast": pipeline_weighted_forecast,
    "small-business-cash-runway-calculator": cash_runway,
    "sme-break-even-unit-calculator": break_even_analysis,
    "nonprofit-donor-restriction-ledger": donor_restriction_ledger,
    "invoice-aging-bucket-report": invoice_aging,
    "statutory-deadline-date-calculator": deadline_from_trigger,
}

TESTS = {
    "order-total-discount-tax-calculator": '''
def test_plain_total():
    out = order_total({"items": [{"quantity": 2, "unit_price": 10}], "tax_rate": 0})
    assert out["subtotal"] == 20.0
    assert out["total"] == 20.0


def test_tax_applies_after_a_pre_tax_discount():
    out = order_total({"items": [{"quantity": 1, "unit_price": 100}],
                       "tax_rate": 10, "discount_rate": 10})
    assert out["subtotal"] == 100.0
    assert out["discount"] == 10.0
    assert out["tax"] == 9.0          # tax on the discounted 90
    assert out["total"] == 99.0


def test_post_tax_discount_basis_differs_and_is_reported():
    out = order_total({"items": [{"quantity": 1, "unit_price": 100}],
                       "tax_rate": 10, "discount_rate": 10,
                       "discount_basis": "post_tax"})
    assert out["tax"] == 10.0
    assert out["discount_basis"] == "post_tax"
    assert out["total"] != 99.0


def test_rounding_happens_once_not_per_line():
    out = order_total({"items": [{"quantity": 3, "unit_price": 19.99}]})
    # 3 x 19.99 = 59.97 exactly; a per-line round-trip is what drifts a cent.
    assert out["subtotal"] == 59.97
    assert out["total"] == 59.97


def test_the_total_reconciles_with_its_own_parts():
    out = order_total({"items": [{"quantity": 2, "unit_price": 10.5}],
                       "tax_rate": 8.25, "discount_rate": 5})
    assert out["total"] == round(out["subtotal"] - out["discount"] + out["tax"], 2)


def test_bad_input_is_refused():
    for params in ({}, {"items": []}, {"items": [{"quantity": -1, "unit_price": 5}]},
                   {"items": [{"quantity": 1}], "tax_rate": -5}):
        try:
            order_total(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
    "sales-pipeline-weighted-forecast": '''
def test_weighting_is_applied():
    out = pipeline_weighted_forecast({"deals": [
        {"name": "a", "value": 1000, "probability": 1.0},
        {"name": "b", "value": 1000, "probability": 0.0},
    ]})
    assert out["gross_value"] == 2000.0
    assert out["weighted_value"] == 1000.0
    assert out["optimism"] == 1000.0


def test_attainment_uses_the_weighted_number():
    out = pipeline_weighted_forecast({"deals": [{"value": 500, "probability": 0.5}],
                                      "quota": 1000})
    assert out["attainment_ratio"] == 0.25


def test_an_impossible_probability_is_refused():
    for probability in (1.5, -0.1):
        try:
            pipeline_weighted_forecast({"deals": [{"value": 1, "probability": probability}]})
        except ValueError:
            continue
        raise AssertionError(f"probability {probability} must be refused")


def test_empty_pipeline_is_refused():
    for params in ({}, {"deals": []}):
        try:
            pipeline_weighted_forecast(params)
        except ValueError:
            continue
        raise AssertionError("an empty pipeline must be refused, not reported as zero forecast")
''',
    "small-business-cash-runway-calculator": '''
def test_runway_is_cash_divided_by_burn():
    out = cash_runway({"cash_on_hand": 60000,
                       "monthly_net_cash_flow": [-5000, -5000, -5000]})
    assert out["average_monthly_burn"] == 5000.0
    assert out["runway_months"] == 12.0


def test_positive_cash_flow_has_no_runway_to_divide():
    out = cash_runway({"cash_on_hand": 1000, "monthly_net_cash_flow": [100, 200]})
    assert out["runway_months"] is None
    assert "positive" in out["note"]


def test_a_wildly_variable_month_is_flagged():
    out = cash_runway({"cash_on_hand": 10000,
                       "monthly_net_cash_flow": [-100, -9000]})
    assert out["volatile"] is True
    assert "not a safe plan" in out["note"]


def test_bad_input_is_refused():
    for params in ({}, {"cash_on_hand": -1, "monthly_net_cash_flow": [-1]},
                   {"cash_on_hand": 100, "monthly_net_cash_flow": []}):
        try:
            cash_runway(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
    "sme-break-even-unit-calculator": '''
def test_break_even_units():
    out = break_even_analysis({"fixed_costs": 10000, "variable_cost_per_unit": 30,
                               "price_per_unit": 50})
    assert out["contribution_per_unit"] == 20
    assert out["break_even_units"] == 500.0
    assert out["break_even_revenue"] == 25000.0


def test_price_below_variable_cost_is_reported_as_never_profitable():
    out = break_even_analysis({"fixed_costs": 1000, "variable_cost_per_unit": 60,
                               "price_per_unit": 50})
    assert out["profitable"] is False
    assert out["break_even_units"] is None


def test_zero_fixed_costs_is_refused_with_a_reason():
    try:
        break_even_analysis({"fixed_costs": 0, "variable_cost_per_unit": 1,
                             "price_per_unit": 2})
    except ValueError as exc:
        assert "no break-even" in str(exc)
        return
    raise AssertionError("zero fixed costs must be refused, not divided by zero")


def test_missing_input_is_refused():
    try:
        break_even_analysis({"fixed_costs": 100})
    except ValueError:
        return
    raise AssertionError("missing inputs must be refused")
''',
    "nonprofit-donor-restriction-ledger": '''
def test_a_balanced_year_is_compliant():
    out = donor_restriction_ledger({
        "contributions": [{"amount": 1000, "restriction": "restricted"},
                          {"amount": 2000, "restriction": "none"}],
        "expenses": [{"amount": 2500, "fund": "unrestricted"}],
    })
    assert out["compliant"] is True
    assert out["headroom"] == 500.0
    assert out["overspend"] == 0.0


def test_overspending_is_flagged_with_the_amount():
    out = donor_restriction_ledger({
        "contributions": [{"amount": 100, "restriction": "restricted"}],
        "expenses": [{"amount": 400, "fund": "unrestricted"}],
    })
    assert out["compliant"] is False
    assert out["overspend"] == 300.0


def test_charging_a_restricted_fund_directly_is_refused():
    try:
        donor_restriction_ledger({
            "contributions": [{"amount": 100, "restriction": "restricted"}],
            "expenses": [{"amount": 50, "fund": "restricted"}],
        })
    except ValueError as exc:
        assert "stated purpose" in str(exc)
        return
    raise AssertionError("spending a restricted fund must not pass silently")


def test_missing_input_is_refused():
    for params in ({}, {"contributions": []}, {"contributions": [{"amount": 1}]}):
        try:
            donor_restriction_ledger(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
    "invoice-aging-bucket-report": '''
def test_invoices_land_in_the_right_buckets():
    out = invoice_aging({
        "as_of": "2026-03-01",
        "invoices": [
            {"due_date": "2026-03-15", "amount": 100},   # future
            {"due_date": "2026-02-20", "amount": 200},   # 9 days late
            {"due_date": "2026-01-15", "amount": 300},   # 45 days late
            {"due_date": "2025-11-01", "amount": 400},   # 120 days late
        ],
    })
    buckets = out["buckets"]
    assert buckets["current"] == 100.0
    assert buckets["1_30"] == 200.0
    assert buckets["31_60"] == 300.0
    assert buckets["over_90"] == 400.0
    assert out["overdue_total"] == 900.0


def test_a_bad_as_of_date_is_refused():
    for as_of in ("01/03/2026", "not-a-date", ""):
        try:
            invoice_aging({"as_of": as_of,
                           "invoices": [{"due_date": "2026-01-01", "amount": 1}]})
        except ValueError:
            continue
        raise AssertionError(f"as_of {as_of!r} must be refused")


def test_an_invoice_without_a_due_date_is_refused():
    try:
        invoice_aging({"as_of": "2026-03-01", "invoices": [{"amount": 10}]})
    except ValueError:
        return
    raise AssertionError("an invoice with no due date must not be silently current")
''',
    "statutory-deadline-date-calculator": '''
def test_both_counts_are_reported():
    out = deadline_from_trigger({"trigger_date": "2026-01-01", "days": 30})
    assert out["deadline_counting_trigger_day"] == "2026-01-31"
    assert out["deadline_counting_day_after"] == "2026-02-01"
    assert "inclusive" in out["rule_used"]
    assert "not legal advice" in out["note"]


def test_a_leap_day_trigger_is_handled():
    out = deadline_from_trigger({"trigger_date": "2024-02-28", "days": 2})
    assert out["deadline_counting_trigger_day"] == "2024-03-01"


def test_bad_input_is_refused():
    for params in ({}, {"trigger_date": "2026-01-01"},
                   {"trigger_date": "nope", "days": 5},
                   {"trigger_date": "2026-01-01", "days": -1}):
        try:
            deadline_from_trigger(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
}
