#!/usr/bin/env python3
"""Ticket Triage AI — real KB-overlap classification of a synthetic support queue."""
import random
import re
import sys

KB = [
    ("reset your password from the login screen", "password reset login forgot"),
    ("refund lands in 5-7 business days", "refund money back charge billing"),
    ("invite teammates from Settings → Members", "invite member team add user"),
    ("export reports as CSV from the dashboard", "export csv download report"),
    ("SAML setup requires a business plan", "sso saml login provider enterprise"),
    ("rate limits reset every minute", "rate limit 429 throttle api"),
    ("change your plan anytime in billing", "plan upgrade downgrade pricing billing"),
    ("webhooks retry with exponential backoff", "webhook retry failed delivery"),
    ("clear cache and retry the sync job", "sync stuck cache retry"),
    ("delete a workspace from workspace settings", "delete remove workspace close account"),
]

TICKET_SEEDS = [
    "I cannot log in, password reset email never arrived",
    "Please refund last month's charge",
    "How do I invite my team?",
    "CSV export button is greyed out",
    "Need SAML for our org",
    "API returns 429 every few minutes",
    "Upgrade to the business plan please",
    "Webhook deliveries keep failing",
    "Sync has been stuck since morning",
    "Close this workspace permanently",
    "Where can I download my invoices?",
    "Two charges on my card this month",
    "Add a new seat to our subscription",
    "Cannot find the export option",
    "Which IdPs are supported?",
    "Rate limited during migration",
    "What does the pro plan include?",
    "Webhook signature verification fails",
    "Calendar sync stopped working",
    "Remove my colleague from the team",
]

rng = random.Random(11)


def tokenise(text):
    return set(re.findall(r"[a-z']+", text.lower())) - {
        "the", "a", "an", "is", "are", "to", "of", "for", "on", "my", "i", "please",
    }


def kb_score(ticket_tokens, entry_tokens):
    if not ticket_tokens or not entry_tokens:
        return 0.0
    return len(ticket_tokens & entry_tokens) / len(ticket_tokens)


def main():
    task = sys.stdin.read().strip()
    want = re.findall(r"\d+", task)
    queue_size = int(want[0]) if want and int(want[0]) <= 200 else 37

    queue = []
    for i in range(queue_size):
        base = TICKET_SEEDS[i % len(TICKET_SEEDS)]
        noise = rng.choice(["", " thanks", " asap", " again", " for the demo"])
        queue.append(base + noise)

    auto = 0
    routed = 0
    escalated = 0
    for ticket in queue:
        ticket_tokens = tokenise(ticket)
        best = max(
            (kb_score(ticket_tokens, tokenise(answer + " " + keywords))
             for answer, keywords in KB),
            default=0.0,
        )
        if best >= 0.55:
            auto += 1
        elif best >= 0.3:
            routed += 1
        else:
            escalated += 1

    print(f"Ticket Triage AI ingesting {queue_size} open tickets…", flush=True)
    print(
        f"{queue_size} new tickets processed: {auto} answered from knowledge base, "
        f"{routed} routed to owners, {escalated} escalated to humans",
        flush=True,
    )
    print(
        f"Zero human touches needed for the {auto} auto-resolved "
        f"(KB coverage {100 * auto / queue_size:.0f}%)",
        flush=True,
    )

    report = (
        f"{queue_size} tickets: {auto} auto / {routed} routed / {escalated} escalated\n\n"
        + "".join(f"- {t}\n" for t in queue[:10])
    )
    try:
        with open("/out/queue-report.txt", "w", encoding="utf-8") as fh:
            fh.write(report)
        print("Artifact ready → /out/queue-report.txt", flush=True)
    except OSError:
        pass


if __name__ == "__main__":
    main()
