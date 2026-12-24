"""Budget-aware context brain for the agent loop.

Brings two existing Saleha subsystems into the prompt at the one place the
model reads it:

- ``RepoContextPacker`` ranks repository files against the goal and packs a
  bounded outline + excerpts;
- ``MemoryStore`` surfaces earlier verified solutions that mention the goal.

Everything is optional and fail-soft with a logged warning: the loop still
runs when the repo has no index or memory is unavailable, it just has less
context. The output is capped to ``budget_chars`` so a small local model's
prompt is not blown out; when nothing relevant exists it returns ``""`` and
the prompt stays byte-identical.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


def _memory_section(goal: str, memory: Any, max_items: int, max_chars: int) -> str:
    if max_items <= 0 or max_chars <= 0:
        return ""
    entries: Any = []
    try:
        semantic = getattr(memory, "semantic_search", None)
        if callable(semantic):
            results = semantic(goal, top_k=max_items)
            if results:
                entries = [item[0] if isinstance(item, tuple) else item for item in results]
    except Exception:
        logger.warning("context brain: memory semantic search failed", exc_info=True)
    if not entries:
        try:
            search = getattr(memory, "search", None)
            if callable(search):
                entries = list(search(goal) or [])
        except Exception:
            logger.warning("context brain: memory keyword search failed", exc_info=True)
    if not entries:
        return ""

    lines: list[str] = []
    used = 0
    for entry in entries[:max_items]:
        entry_goal = " ".join(str(getattr(entry, "goal", "") or "").split())[:160]
        code = str(getattr(entry, "code", "") or "").strip()
        if len(code) > 300:
            code = code[:297] + "..."
        block = f"- {entry_goal}"
        if code:
            block += f"\n  ```\n  " + code.replace("\n", "\n  ") + "\n  ```"
        if used + len(block) > max_chars:
            break
        lines.append(block)
        used += len(block)
    return "\n".join(lines)


def build_context_brain(
    goal: str,
    root_dir: str,
    model: str = "qwen2.5-coder:3b",
    *,
    budget_chars: int = 4000,
    packer: Optional[Any] = None,
    memory: Optional[Any] = None,
    max_memory_items: int = 3,
) -> str:
    """Return a bounded context block for ``goal``, or ``""`` when none exists."""
    goal_text = (goal or "").strip()
    if not goal_text or budget_chars <= 0:
        return ""
    total_budget = int(budget_chars)
    repo_budget = max(0, int(total_budget * 0.7))
    memory_budget = max(0, total_budget - repo_budget)

    repo_section = ""
    try:
        if packer is None:
            from saleha.core.rag.repo_context_packer import RepoContextPacker
            packer = RepoContextPacker(root_dir=root_dir)
        repo_section = str(packer.pack(goal_text, budget_chars=repo_budget,
                                       model=model) or "").strip()
        if len(repo_section) > repo_budget:
            repo_section = repo_section[:repo_budget].rstrip()
    except Exception:
        logger.warning("context brain: repo context packing failed", exc_info=True)

    memory_section = ""
    try:
        if memory is None:
            from saleha.core.memory.memory_store import MemoryStore
            memory = MemoryStore()
        memory_section = _memory_section(goal_text, memory, max_memory_items,
                                         memory_budget)
    except Exception:
        logger.warning("context brain: memory lookup failed", exc_info=True)

    parts: list[str] = []
    if repo_section:
        parts.append("## Repository context (auto-selected)\n" + repo_section)
    if memory_section:
        parts.append("## Relevant memory (from earlier verified runs)\n" + memory_section)
    if not parts:
        return ""
    combined = "\n\n".join(parts)
    if len(combined) > total_budget:
        # Headers and the memory block count against the same budget. Trim the
        # repo excerpt first so remembered solutions are not the part that
        # gets squeezed out, and only cut memory if it alone does not fit.
        overflow = len(combined) - total_budget
        if repo_section and len(repo_section) > overflow + 40:
            kept = len(repo_section) - overflow - 15
            repo_section = repo_section[:kept].rstrip() + "\n...[trimmed]" if kept > 0 else ""
            parts = []
            if repo_section:
                parts.append("## Repository context (auto-selected)\n" + repo_section)
            if memory_section:
                parts.append("## Relevant memory (from earlier verified runs)\n" + memory_section)
            combined = "\n\n".join(parts)
        if len(combined) > total_budget:
            combined = combined[:max(0, total_budget - 30)].rstrip() + "\n...[context truncated]"
    return combined
