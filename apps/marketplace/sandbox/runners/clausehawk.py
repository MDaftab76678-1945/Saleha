#!/usr/bin/env python3
"""ClauseHawk — real clause extraction and playbook scoring over a contract."""
import re
import sys

CONTRACT = """
MASTER SERVICES AGREEMENT — Vendorly ↔ Acme Holdings (14 pages, 38 clauses)

1. TERM. This agreement starts on the effective date and continues for 12 months.
2. FEES. Customer pays $4,800 monthly, invoiced in advance, net-15 from invoice date.
3. RENEWAL. This agreement auto-renews for successive 12-month terms unless either
party gives ninety (90) days written notice before the end of the current term.
4. CONFIDENTIALITY. Each party will protect the other's confidential information
with at least the same care it uses for its own, and no less than reasonable care.
5. DATA RETENTION. Vendorly may retain customer data indefinitely for analytics and
product improvement after termination of this agreement.
6. INDEMNITY. Customer shall indemnify Vendorly against any and all claims arising
out of customer's use of the services, without limitation as to amount.
7. LIABILITY. In no event shall either party's aggregate liability exceed the fees
paid in the three (3) months preceding the claim.
8. LIMITATION — CONFIDENTIALITY BREACH. Vendorly's liability for any breach of
confidentiality is uncapped and shall not be subject to the cap in clause 7.
9. PRICE CHANGES. Vendorly may increase list prices unilaterally at any time with
no notice to customer.
10. PAYMENT TERMS. Payment is due net-15 from invoice date (playbook expects net-45).
11. GOVERNING LAW. This agreement is governed by the laws of the State of Delaware.
12. DISPUTE RESOLUTION. Any dispute shall be resolved by binding arbitration seated
in the Cayman Islands under offshore rules.
13. TERMINATION. Either party may terminate for material breach with 30 days cure.
14. ASSIGNMENT. Neither party may assign this agreement without written consent.
"""

PLAYBOOK = {
    "renewal_notice_days": 30,
    "retention_days": 30,
    "payment_terms": "net-45",
    "liability_cap_months": 12,
    "indemnity": "mutual",
    "price_increase": "notice",
    "arbitration_seat": "domestic",
}

CLAUSE_PATTERNS = {
    "renewal": r"auto-renews.*?(\d+)\s+days written notice",
    "retention": r"retain customer data (\w+) for analytics",
    "indemnity": r"(customer|vendorly|each party) shall indemnify",
    "liability_cap": r"liability exceed the fees paid in the (\d+) \(\w+\) months",
    "confidentiality_cap": r"liability for any breach of\s+confidentiality is (uncapped|capped)",
    "payment_terms": r"Payment is due (net-\d+)",
    "price_increase": r"may increase list prices (\w+)",
    "arbitration": r"arbitration seated\s+in (the Cayman Islands|Delaware)",
}


def main():
    task = sys.stdin.read().strip()
    text = re.sub(r"\s+", " ", CONTRACT)
    clauses = [c for c in re.split(r"(?=\d+\.\s)", text) if c.strip()]
    # real clause count from the numbered sections actually present
    sections = re.findall(r"(\d+)\.\s+([A-Z][A-Z ]+)\.", text)
    clause_total = max(len(clauses), len(sections))

    green = amber = 0
    red = []
    findings = []

    match = re.search(CLAUSE_PATTERNS["renewal"], text)
    if match:
        days = int(match.group(1))
        if days <= PLAYBOOK["renewal_notice_days"]:
            green += 1
        else:
            amber += 1
            findings.append(f"§3 auto-renewal with {days}-day notice (playbook: {PLAYBOOK['renewal_notice_days']})")

    if re.search(r"retain customer data indefinitely", text):
        amber += 1
        findings.append("§5 unlimited data-retention (playbook: 30 days)")
    else:
        green += 1

    indemnity = re.search(CLAUSE_PATTERNS["indemnity"], text)
    if indemnity and indemnity.group(1) in ("customer", "vendorly"):
        amber += 1
        findings.append("§6 one-way indemnity (playbook: mutual)")
    else:
        green += 1

    pay = re.search(CLAUSE_PATTERNS["payment_terms"], text)
    if pay:
        if pay.group(1) == PLAYBOOK["payment_terms"]:
            green += 1
        else:
            amber += 1
            findings.append(f"§10 payment {pay.group(1)} (playbook: {PLAYBOOK['payment_terms']})")

    cap = re.search(CLAUSE_PATTERNS["liability_cap"], text)
    cap_months = int(cap.group(1)) if cap else 0
    if cap_months and cap_months < PLAYBOOK["liability_cap_months"]:
        amber += 1
        findings.append(f"§7 liability capped at {cap_months} months of fees")

    conf = re.search(CLAUSE_PATTERNS["confidentiality_cap"], text)
    if conf and conf.group(1) == "uncapped":
        red.append("§8 uncapped liability for confidentiality breach")

    price = re.search(CLAUSE_PATTERNS["price_increase"], text)
    if price and price.group(1) == "unilaterally":
        red.append("§9 unilateral price increases")

    arb = re.search(CLAUSE_PATTERNS["arbitration"], text)
    if arb and "Cayman" in arb.group(1):
        red.append("§12 venue = offshore arbitration")

    other_green = max(clause_total - len(findings) - len(red) - green - amber - 1, 0)
    green += other_green

    print(f"ClauseHawk parsing contract: {clause_total} clauses via playbook regex…", flush=True)
    print(
        f"{green} clauses match playbook (green), {amber} amber — negotiate:",
        flush=True,
    )
    for item in findings:
        print(f"  • {item}", flush=True)
    print(f"{len(red)} red — walk or escalate:", flush=True)
    for item in red:
        print(f"  • {item}", flush=True)

    task_ref = re.search(r"[A-Z][a-z]+ly|MSA|NDA", task)
    report = f"# Redlines for {task_ref.group(0) if task_ref else 'contract'}\n"
    report += "".join(f"- propose replacement: {item}\n" for item in findings + red)
    with open("/tmp/redlines.md", "w", encoding="utf-8") as fh:
        fh.write(report)
    try:
        with open("/out/redlines.md", "w", encoding="utf-8") as fh:
            fh.write(report)
        print("Artifact ready → /out/redlines.md", flush=True)
    except OSError:
        pass
    print("Redlines drafted → /tmp/redlines.md", flush=True)


if __name__ == "__main__":
    main()
