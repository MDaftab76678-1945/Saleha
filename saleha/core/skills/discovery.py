"""Progressive disclosure for the skill catalog.

Agent Skills' central idea is progressive disclosure: put every skill's name
and description in context at startup (about 100 tokens each), and load a
skill's full body only when a task matches it. Saleha has the second half -- a
matched skill's work order goes into the prompt -- but never built the first
half, because there was never a need for it at 1,000 skills.

At the catalog's current size there is. `AGENTS.md` warns that 3B/4B models
have small context and that whole multi-file dumps must never go into one
prompt. A 3B model with a 4K window cannot hold 1,000+ descriptions, let alone
their bodies. So the index is built to a token budget and *says what it left
out*: a truncated catalog that does not admit it is truncated is the same
fabrication this repo has spent its history removing, just with a smaller
stake.

Selection is by domain balance and keyword coverage, not by catalog order, so
the skills that survive truncation are the ones that keep the most tasks
routable rather than whichever happened to be listed first.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Four characters per token is the usual rule of thumb for English text and is
# the same basis the cost governor uses. It is an estimate, and is reported as
# one.
_CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    """Estimated token count for a piece of text."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / _CHARS_PER_TOKEN))


def entry_line(name: str, description: str, domain: str) -> str:
    """One index line: the smallest thing that still lets a model route to it."""
    summary = " ".join((description or "").split())
    if len(summary) > 110:
        summary = summary[:107].rstrip() + "..."
    return f"- {domain}/{name}: {summary}"


def _priority(skill: Any, seen_domains: Dict[str, int]) -> Tuple[int, int]:
    """Rank a skill for inclusion: unseen domains first, then shorter entries.

    Unseen-domain-first keeps one fat domain from taking the whole budget. Among
    equals, the shorter entry is kept, because budget spent on prose is budget
    not spent on options.
    """
    domain = getattr(skill, "domain", "")
    description = getattr(skill, "description", "") or ""
    return (seen_domains.get(domain, 0), estimate_tokens(description))


def build_index(catalog: Any, token_budget: int = 2000,
                domains: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """Build a routing index that fits `token_budget`, and report what it dropped.

    Returns the rendered lines plus the counts: how many skills were available,
    how many made it in, which domains are represented, and which skills were
    left out. A caller that only reads the text still gets a useful index; a
    caller that reads the counts knows its coverage is partial.
    """
    if token_budget <= 0:
        raise ValueError("token_budget must be positive")

    available = catalog.list_skills(limit=10 ** 6)
    if domains:
        wanted = set(domains)
        available = [skill for skill in available if getattr(skill, "domain", "") in wanted]

    seen_domains: Dict[str, int] = {}
    chosen: List[Any] = []
    dropped: List[str] = []
    # The header is charged before the loop, not added afterwards: an index that
    # reports 505 tokens against a 400 budget is not respecting the budget.
    header = "# Saleha skill routing index"
    spent_on_header = estimate_tokens(header)
    used = spent_on_header

    # Round-robin across domains so a large domain cannot starve the rest, and
    # within a domain keep the shortest descriptions first.
    by_domain: Dict[str, List[Any]] = {}
    for skill in available:
        by_domain.setdefault(getattr(skill, "domain", ""), []).append(skill)
    for skills in by_domain.values():
        skills.sort(key=lambda s: estimate_tokens(getattr(skill, "description", "") or ""))

    order: List[str] = sorted(by_domain)
    positions = {domain: 0 for domain in order}
    while True:
        progressed = False
        for domain in order:
            index = positions[domain]
            skills = by_domain[domain]
            if index >= len(skills):
                continue
            progressed = True
            positions[domain] = index + 1
            skill = skills[index]
            line = entry_line(skill.name, skill.description, skill.domain)
            cost = estimate_tokens(line)
            if used + cost > token_budget:
                # Everything after this in the round is dropped too; a partial
                # round would bias the index toward whichever domain sorts first.
                dropped.extend(s.name for s in skills[index:])
                dropped.extend(
                    s.name for other in order[order.index(domain) + 1:]
                    for s in by_domain[other][positions[other]:]
                )
                break
            chosen.append(skill)
            used += cost
            seen_domains[domain] = seen_domains.get(domain, 0) + 1
        if not progressed:
            break
        if dropped:
            break

    lines = [header] + [entry_line(s.name, s.description, s.domain) for s in chosen]

    included_domains = sorted({s.domain for s in chosen})
    missing_domains = sorted(set(by_domain) - set(included_domains))
    estimated_total = used

    return {
        "lines": lines,
        "text": "\n".join(lines),
        "estimated_tokens": estimated_total,
        "token_budget": token_budget,
        "skills_available": len(available),
        "skills_included": len(chosen),
        "skills_dropped": len(dropped),
        "dropped_names": sorted(dropped)[:50],
        "domains_included": included_domains,
        "domains_missing": missing_domains,
        "estimate_basis": f"{_CHARS_PER_TOKEN} characters per token",
        "complete": not dropped,
        "note": (
            ""
            if not dropped
            else f"{len(dropped)} skill(s) did not fit the budget and are NOT routable "
                 "from this index. Raise --budget-tokens or narrow --domain to cover them."
        ),
    }


def render_for_prompt(index: Dict[str, Any]) -> str:
    """The block that goes into a model prompt, with the coverage caveat attached."""
    if not index["lines"]:
        return ""
    body = "\n".join(index["lines"])
    if index["complete"]:
        return body
    return (
        f"{body}\n"
        f"(covers {index['skills_included']} of {index['skills_available']} skills; "
        f"{index['skills_dropped']} were left out to fit {index['token_budget']} tokens)"
    )


def activate(catalog: Any, name: str) -> Dict[str, Any]:
    """Stage two: the full body for one skill, after the index picked it.

    Returning the body and its size together lets a caller log what activation
    cost, which is the number that makes the whole scheme auditable.
    """
    skill = catalog.get_skill(name)
    if skill is None:
        return {"found": False, "name": name,
                "error": f"Skill '{name}' is not in the catalog."}
    # Tested code handlers attach on first use, so asking here without loading
    # first would report False for every skill that does have one.
    loader = getattr(catalog, "_load_deterministic_handlers", None)
    if callable(loader):
        loader()
    body = skill.prompt_template or ""
    return {
        "found": True,
        "name": skill.name,
        "domain": skill.domain,
        "description": skill.description,
        "trigger_keywords": list(skill.trigger_keywords),
        "body": body,
        "estimated_tokens": estimate_tokens(body),
        "has_code_handler": name in catalog._handlers,
    }
