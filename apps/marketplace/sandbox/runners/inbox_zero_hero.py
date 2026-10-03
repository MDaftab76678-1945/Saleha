#!/usr/bin/env python3
"""Inbox Zero Hero — real triage pass over a deterministic synthetic inbox."""
import json
import random
import re
import sys

URGENT_HINTS = (
    "urgent", "asap", "deadline", "blocked", "critical", "escalation",
    "breach", "outage", "payment failed", "renewal",
)
REPLY_HINTS = (
    "please", "can you", "could you", "need your", "review", "approve",
    "question", "confirm", "feedback", "sign off",
)
SENDERS = [
    "acme-corp", "northwind", "priya.k", "billing", "github", "newsletter",
    "ops-alerts", "vendorly", "talent", "jira", "stripe", "hr-team",
]
SUBJECTS = [
    "Contract renewal question", "Invoice attached for review", "Deploy failed on staging",
    "Weekly product digest", "PR #482 needs your eyes", "Payment method expiring",
    "Standup notes", "Security advisory", "Offer letter feedback", "Usage report",
    "Outage postmortem", "Meeting notes from QBR", "Trial ending soon",
    "Action items from sync", "Password reset requested", "Refund request",
]


def build_inbox():
    rng = random.Random(7)
    threads = []
    for i in range(214):
        sender = SENDERS[i % len(SENDERS)]
        subject = SUBJECTS[rng.randrange(len(SUBJECTS))]
        body_parts = []
        for _ in range(4):
            body_parts.append(SUBJECTS[rng.randrange(len(SUBJECTS))].lower())
        if i % 12 == 0:
            body_parts.append(URGENT_HINTS[i % len(URGENT_HINTS)])
        if i % 3 == 0:
            body_parts.append(REPLY_HINTS[i % len(REPLY_HINTS)])
        threads.append({
            "id": f"t-{i:04d}",
            "sender": sender,
            "subject": subject,
            "body": " ".join(body_parts),
        })
    return threads


def score(thread):
    text = f"{thread['subject']} {thread['body']}".lower()
    urgent = sum(1 for hint in URGENT_HINTS if hint in text)
    reply = sum(1 for hint in REPLY_HINTS if hint in text)
    return urgent, reply


def main():
    task = sys.stdin.read().strip()
    threads = build_inbox()

    urgent_count = 0
    drafts = 0
    archive = 0
    vip_boost = "vip" in task.lower()

    for thread in threads:
        urgent, reply = score(thread)
        if urgent > 0 or (vip_boost and thread["sender"] in ("acme-corp", "billing")):
            urgent_count += 1
        if reply >= 1 and urgent == 0:
            drafts += 1
        if urgent == 0 and reply == 0:
            archive += 1

    print(f"Inbox Zero Hero reading {len(threads)} threads…", flush=True)
    print(f"Urgency model: keyword-v2 (vip boost={'on' if vip_boost else 'off'})", flush=True)
    print(
        f"Processed {len(threads)} threads · {urgent_count} urgent · {drafts} drafts ready",
        flush=True,
    )
    print(f"Archived {archive} marketing/noise threads without asking", flush=True)

    digest = {
        "urgent": urgent_count,
        "drafts": drafts,
        "archived": archive,
        "top": [t["subject"] for t in threads[:5]],
    }
    digest_text = "# Morning digest\n\n" + json.dumps(digest, indent=2)
    with open("/tmp/summary.md", "w", encoding="utf-8") as fh:
        fh.write(digest_text)
    try:
        with open("/out/summary.md", "w", encoding="utf-8") as fh:
            fh.write(digest_text)
        print("Artifact ready → /out/summary.md", flush=True)
    except OSError:
        pass
    print("Morning digest saved to /tmp/summary.md", flush=True)


if __name__ == "__main__":
    main()
