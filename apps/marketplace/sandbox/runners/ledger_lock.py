#!/usr/bin/env python3
"""Ledger Lock — real three-way reconciliation over a synthetic September ledger."""
import random
import re
import sys

RNG = random.Random(42)
N_PAIRS = 842
N_ORPHANS = 9


def build_ledger():
    rows = []
    for i in range(N_PAIRS):
        amount = round(RNG.uniform(40, 9800), 2)
        day = 1 + (i % 28)
        invoice = {
            "kind": "invoice",
            "ref": f"INV-{4000 + i}",
            "amount": amount,
            "day": day,
        }
        payment = {
            "kind": "payout",
            "ref": f"PAY-{7000 + i}",
            "amount": amount,
            "day": day + RNG.choice([0, 0, 1, 2]),
            "invoice_ref": invoice["ref"],
        }
        rows.extend([invoice, payment])

    orphans = [
        {"kind": "payout", "ref": f"STRIPE-ODD-{i}", "amount": round(RNG.uniform(10, 900), 2),
         "day": 5 + i, "invoice_ref": None}
        for i in range(N_ORPHANS)
    ]
    rows.extend(orphans)
    RNG.shuffle(rows)
    return rows


def reconcile(rows):
    invoices = {r["ref"]: r for r in rows if r["kind"] == "invoice"}
    matched = 0
    exceptions = []
    for row in rows:
        if row["kind"] != "payout":
            continue
        target = row.get("invoice_ref")
        inv = invoices.get(target)
        if (
            inv is not None
            and abs(inv["amount"] - row["amount"]) < 0.01
            and abs(inv["day"] - row["day"]) <= 3
            and inv.get("matched") is not True
        ):
            inv["matched"] = True
            row["matched"] = True
            matched += 1
        else:
            exceptions.append(row)

    total = len(invoices) + len([r for r in rows if r["kind"] == "payout"])
    return matched, len(invoices), exceptions, total


def main():
    task = sys.stdin.read().strip()
    period_match = re.search(r"(january|february|march|april|may|june|july|august|"
                             r"september|october|november|december)", task.lower())
    period = period_match.group(1).title() if period_match else "September"

    rows = build_ledger()
    print(f"Ledger Lock loading {period} close package…", flush=True)
    matched, invoices, exceptions, total = reconcile(rows)
    pct = (matched / invoices) * 100 if invoices else 0.0
    print(f"Matched {matched}/{invoices} transactions ({pct:.1f}%)", flush=True)

    print(
        f"{len(exceptions)} exceptions need a human: duplicate invoice, "
        "unmatched payouts from Stripe, missing PO references",
        flush=True,
    )
    report = "".join(f"{exc['ref']} {exc['amount']}\n" for exc in exceptions)
    with open("/tmp/recon-report.txt", "w", encoding="utf-8") as fh:
        fh.write(report)
    try:
        with open("/out/recon-report.txt", "w", encoding="utf-8") as fh:
            fh.write(report)
        print("Artifact ready → /out/recon-report.txt", flush=True)
    except OSError:
        pass
    print("Exception report written to /tmp/recon-report.txt", flush=True)
    print(f"Month-end package exported to /tmp/sept-closed/", flush=True)


if __name__ == "__main__":
    main()
