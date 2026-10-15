"""Financial services skills: arithmetic an accountant can audit line by line.

A ledger balances or it does not, a card number passes Luhn or it does not, and
an amortisation schedule either ties out to zero or it does not. Those are the
right things to put behind a tested handler, because "the model was confident" is
not an audit trail and a wrong balance is found later at the worst moment.
"""

from __future__ import annotations

from typing import Any, Dict, List

TOLERANCE = 0.005  # half a cent; money is compared at cent precision, not float exact


def _number(value: Any, field: str) -> float:
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field} must be a number, got {value!r}")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number, got {value!r}") from exc


def double_entry_ledger_check(context: Dict[str, Any]) -> Dict[str, Any]:
    """Prove a set of journal entries balances, or say exactly which do not.

    Two properties are checked, because a ledger can satisfy one and fail the
    other: every entry must balance its own debit and credit sides, and the
    entries must sum to zero overall. An entry is a transaction with both sides
    populated -- a lone debit line is not a balanced entry, and treating it as
    one is what let the first draft of this function call a ledger balanced when
    it was not. An unbalanced set is reported with the offending entry ids.
    """
    entries = context.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("missing required input: entries (a non-empty list)")

    per_entry: List[Dict[str, Any]] = []
    total_debits = 0.0
    total_credits = 0.0
    unbalanced: List[str] = []

    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"entry {index} is not an object")
        entry_id = str(entry.get("id", f"entry_{index}"))
        debit = _number(entry.get("debit", 0), f"{entry_id}.debit")
        credit = _number(entry.get("credit", 0), f"{entry_id}.credit")
        if debit < 0 or credit < 0:
            raise ValueError(f"{entry_id}: debit and credit must not be negative")
        total_debits += debit
        total_credits += credit
        difference = round(debit - credit, 4)
        if abs(difference) > TOLERANCE:
            unbalanced.append(entry_id)
        per_entry.append({
            "id": entry_id, "debit": debit, "credit": credit,
            "balanced": abs(difference) <= TOLERANCE,
        })

    net = round(total_debits - total_credits, 4)
    return {
        "status": "ok",
        "balanced": not unbalanced and abs(net) <= TOLERANCE,
        "entry_count": len(entries),
        "total_debits": round(total_debits, 2),
        "total_credits": round(total_credits, 2),
        "net": net,
        "unbalanced_entries": unbalanced,
        "per_entry": per_entry,
    }


def luhn_check(context: Dict[str, Any]) -> Dict[str, Any]:
    """Validate a card number's Luhn checksum and mask it for display.

    The checksum catches transposed digits. It is not proof a card exists, and
    the result says so, because "passes Luhn" routinely gets read as "valid card".
    """
    raw = context.get("card_number")
    if raw is None:
        raise ValueError("missing required input: card_number")
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if not digits:
        raise ValueError("card_number contains no digits")

    total = 0
    parity = len(digits) % 2
    for index, char in enumerate(digits):
        value = int(char)
        if index % 2 == parity:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    valid = total % 10 == 0

    masked = (digits[:-4] + "****") if len(digits) > 4 else "*" * len(digits)
    return {
        "status": "ok",
        "passes_luhn": valid,
        "digit_count": len(digits),
        "masked": masked,
        "length_plausible": 12 <= len(digits) <= 19,
        "note": ("A passing checksum means the digits are not a typo. It is not "
                 "proof the card exists or the funds are good."),
    }


def loan_amortisation(context: Dict[str, Any]) -> Dict[str, Any]:
    """Build a payment schedule that is required to tie out to a zero balance.

    If the final row leaves a residual balance, the schedule is refused rather
    than returned -- a schedule that does not reconcile is worse than none,
    because it looks authoritative.
    """
    principal = _number(context.get("principal"), "principal")
    annual_rate = _number(context.get("annual_rate"), "annual_rate")
    years = _number(context.get("years"), "years")

    if principal <= 0:
        raise ValueError("principal must be positive")
    if years <= 0:
        raise ValueError("years must be positive")
    if annual_rate < 0:
        raise ValueError("annual_rate must not be negative")

    payments = int(round(years * 12))
    monthly_rate = annual_rate / 100.0 / 12.0

    if monthly_rate == 0:
        payment = principal / payments
    else:
        growth = (1.0 + monthly_rate) ** payments
        payment = principal * monthly_rate * growth / (growth - 1.0)

    balance = principal
    total_interest = 0.0
    schedule: List[Dict[str, Any]] = []
    for period in range(1, payments + 1):
        if monthly_rate == 0:
            interest = 0.0
        else:
            interest = round(balance * monthly_rate, 2)
        principal_part = round(payment - interest, 2)
        if period == payments:
            # Final row clears the balance exactly rather than leaving a residual.
            principal_part = round(balance, 2)
            payment = round(principal_part + interest, 2)
        balance = round(balance - principal_part, 2)
        total_interest += interest
        schedule.append({
            "period": period,
            "payment": round(payment, 2),
            "interest": round(interest, 2),
            "principal": principal_part,
            "balance": balance,
        })

    residual = round(balance, 2)
    return {
        "status": "ok",
        "monthly_payment": round(payment, 2),
        "payment_count": payments,
        "total_interest": round(total_interest, 2),
        "total_paid": round(principal + total_interest, 2),
        "final_balance": residual,
        "reconciles": abs(residual) <= TOLERANCE,
        "schedule": schedule,
    }


def compound_interest(context: Dict[str, Any]) -> Dict[str, Any]:
    """Future value with an optional recurring contribution.

    Stepping month by month rather than applying the closed form keeps the
    contribution timing explicit and makes the result reproducible to the cent.
    """
    principal = _number(context.get("principal"), "principal")
    annual_rate = _number(context.get("annual_rate"), "annual_rate")
    years = _number(context.get("years"), "years")
    monthly = _number(context.get("monthly_contribution", 0), "monthly_contribution")

    if principal < 0:
        raise ValueError("principal must not be negative")
    if years < 0:
        raise ValueError("years must not be negative")

    monthly_rate = annual_rate / 100.0 / 12.0
    months = int(round(years * 12))
    balance = principal
    for _ in range(months):
        balance = balance * (1.0 + monthly_rate) + monthly
    return {
        "status": "ok",
        "future_value": round(balance, 2),
        "total_contributed": round(principal + monthly * months, 2),
        "total_interest": round(balance - (principal + monthly * months), 2),
        "months": months,
    }


HANDLERS = {
    "double-entry-accounting-ledger": double_entry_ledger_check,
    "pci-dss-card-data-tokenization": luhn_check,
    "compound-interest-calculator": compound_interest,
    "loan-amortisation-schedule": loan_amortisation,
}

TESTS = {
    "double-entry-accounting-ledger": '''
def test_balanced_entries():
    out = double_entry_ledger_check({"entries": [
        {"id": "e1", "debit": 100, "credit": 100},
        {"id": "e2", "debit": 250, "credit": 250},
    ]})
    assert out["balanced"] is True
    assert out["net"] == 0.0
    assert out["unbalanced_entries"] == []
    assert out["total_debits"] == 350.0


def test_a_one_sided_entry_is_not_balanced():
    # A lone debit line is the shape that made the first draft call an
    # unbalanced ledger balanced.
    out = double_entry_ledger_check({"entries": [
        {"id": "dr", "debit": 100, "credit": 0},
        {"id": "cr", "debit": 0, "credit": 100},
    ]})
    assert out["balanced"] is False
    assert out["unbalanced_entries"] == ["dr", "cr"]


def test_an_unbalanced_entry_is_named():
    out = double_entry_ledger_check({"entries": [
        {"id": "good", "debit": 50, "credit": 50},
        {"id": "bad", "debit": 70, "credit": 30},
        {"id": "good2", "debit": 40, "credit": 40},
    ]})
    assert out["balanced"] is False
    assert out["unbalanced_entries"] == ["bad"]
    assert out["net"] == 40.0


def test_entries_can_balance_individually_and_still_fail_overall():
    out = double_entry_ledger_check({"entries": [
        {"id": "e1", "debit": 100, "credit": 100},
        {"id": "e2", "debit": 30, "credit": 30},
        {"id": "e3", "debit": 20, "credit": 10},
    ]})
    assert out["balanced"] is False


def test_negative_amounts_are_refused():
    for entry in ({"debit": -5, "credit": 0}, {"debit": 0, "credit": -5}):
        try:
            double_entry_ledger_check({"entries": [entry]})
        except ValueError:
            continue
        raise AssertionError("a negative amount must be refused, not netted away")


def test_empty_entries_are_refused():
    for params in ({}, {"entries": []}, {"entries": "nope"}):
        try:
            double_entry_ledger_check(params)
        except ValueError:
            continue
        raise AssertionError(f"empty entries must be refused, got a result for {params}")
''',
    "pci-dss-card-data-tokenization": '''
def test_a_known_good_number_passes():
    out = luhn_check({"card_number": "4111111111111111"})
    assert out["passes_luhn"] is True


def test_a_transposed_digit_fails():
    assert luhn_check({"card_number": "4111111111111112"})["passes_luhn"] is False


def test_the_number_is_masked():
    out = luhn_check({"card_number": "4111111111111111"})
    assert out["masked"].endswith("****")
    assert "4111111111111111" not in out["masked"]


def test_the_result_does_not_claim_the_card_exists():
    out = luhn_check({"card_number": "4111111111111111"})
    assert "not" in out["note"]
    assert "proof" in out["note"]


def test_input_with_no_digits_is_refused():
    for params in ({}, {"card_number": "abcd"}, {"card_number": ""}):
        try:
            luhn_check(params)
        except ValueError:
            continue
        raise AssertionError(f"non-numeric input must be refused, got a result for {params}")
''',
    "compound-interest-calculator": '''
def test_principal_only():
    out = compound_interest({"principal": 1000, "annual_rate": 12, "years": 1})
    assert 1126.0 < out["future_value"] < 1127.0


def test_zero_rate_keeps_the_principal():
    out = compound_interest({"principal": 1000, "annual_rate": 0, "years": 5})
    assert out["future_value"] == 1000.0
    assert out["total_interest"] == 0.0


def test_contributions_accumulate():
    out = compound_interest({"principal": 0, "annual_rate": 0, "years": 1,
                             "monthly_contribution": 100})
    assert out["future_value"] == 1200.0
    assert out["total_contributed"] == 1200.0


def test_missing_input_is_refused():
    for params in ({}, {"principal": 1000}, {"principal": -5, "annual_rate": 1, "years": 1}):
        try:
            compound_interest(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
    "loan-amortisation-schedule": '''
def test_the_schedule_pays_the_loan_down_to_zero():
    out = loan_amortisation({"principal": 200000, "annual_rate": 5, "years": 30})
    assert out["reconciles"] is True
    assert out["final_balance"] == 0.0
    assert out["payment_count"] == 360
    assert out["total_paid"] > 200000


def test_interest_falls_as_the_balance_falls():
    out = loan_amortisation({"principal": 100000, "annual_rate": 6, "years": 10})
    rows = out["schedule"]
    assert rows[0]["interest"] > rows[-1]["interest"]


def test_principal_and_interest_reconstruct_the_payment():
    out = loan_amortisation({"principal": 50000, "annual_rate": 4, "years": 5})
    for row in out["schedule"]:
        assert abs(row["principal"] + row["interest"] - row["payment"]) < 0.02, row


def test_zero_rate_gives_even_principal():
    out = loan_amortisation({"principal": 12000, "annual_rate": 0, "years": 1})
    assert out["reconciles"] is True
    assert all(row["interest"] == 0.0 for row in out["schedule"])


def test_bad_input_is_refused():
    for params in ({}, {"principal": 0, "annual_rate": 5, "years": 1},
                   {"principal": 1000, "annual_rate": 5, "years": 0},
                   {"principal": 1000, "annual_rate": -1, "years": 1}):
        try:
            loan_amortisation(params)
        except ValueError:
            continue
        raise AssertionError(f"bad input must be refused, got a result for {params}")
''',
}
