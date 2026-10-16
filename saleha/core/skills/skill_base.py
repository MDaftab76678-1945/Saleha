"""
Saleha Core: Skill Base (New -- plugin-style extensibility)

Saleha's agents (Planner, Coder, Tester, Reviewer) are currently all hardcoded,
so adding a capability means editing orchestrator.py directly. This "Skill"
pattern removes that: any new small specialised tool (a "calculator skill" that
solves simple math straight from Python with no LLM call) can inherit from this
base class, live in its own file, and register itself -- the orchestrator is
never touched.

Design: every Skill declares two things --
  1. can_handle(task) -- "is this task mine?"
  2. execute(task) -- "then do it"
The orchestrator (or any caller) asks the registry first, "can any skill handle
this task?" If yes, that skill runs directly (no LLM call, fast and reliable).
If no, the normal Plan->Code->Test pipeline runs as before.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SkillResult:
    success: bool
    output: str
    error: str = ""


class Skill(ABC):
    """Base class that every new skill inherits from."""

    name: str = "unnamed_skill"
    description: str = "No description provided."

    @abstractmethod
    def can_handle(self, task: str) -> bool:
        """Determine if this task is within the skill's scope. Must be a fast check
        (no LLM calls, keyword/pattern matching only)."""
        raise NotImplementedError

    @abstractmethod
    def execute(self, task: str) -> SkillResult:
        """Handle the task and return a SkillResult."""
        raise NotImplementedError