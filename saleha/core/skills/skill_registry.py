"""
Saleha Core: Skill Registry (New -- plugin-style extensibility)

Skills register here, and any caller (orchestrator, CLI) can ask
`find_skill(task)` whether any skill fits the job.

To add a skill:
    from core.skill_base import Skill, SkillResult
    from core.skill_registry import registry

    class MySkill(Skill):
        name = "my_skill"
        description = "..."
        def can_handle(self, task): ...
        def execute(self, task): ...

    registry.register(MySkill())

That is all -- orchestrator.py is never touched.
"""

from typing import List, Optional

from saleha.core.skills.skill_base import Skill


class SkillRegistry:
    def __init__(self):
        self._skills: List[Skill] = []

    def register(self, skill: Skill):
        if any(existing.name == skill.name for existing in self._skills):
            return
        self._skills.append(skill)

    def list_skills(self) -> List[Skill]:
        return list(self._skills)

    def find_skill(self, task: str) -> Optional[Skill]:
        """Return the first skill capable of handling this task, or None if none match."""
        for skill in self._skills:
            try:
                if skill.can_handle(task):
                    return skill
            except (TypeError, ValueError, AttributeError):
                # If one skill's can_handle crashes, do not break the whole registry -- skip it.
                continue
        return None


# Global registry -- single shared instance across Saleha.
registry = SkillRegistry()


def load_builtin_skills():
    """Load built-in skills bundled with Saleha. To add a new built-in skill,
    import and register it here."""
    from saleha.skills.calculator_skill import CalculatorSkill
    from saleha.skills.datetime_skill import DateTimeSkill
    from saleha.skills.git_skill import GitSkill
    from saleha.skills.unit_converter_skill import UnitConverterSkill
    registry.register(CalculatorSkill())
    registry.register(UnitConverterSkill())
    registry.register(DateTimeSkill())
    registry.register(GitSkill())


if __name__ == "__main__":
    load_builtin_skills()
    print("Registered skills:")
    for s in registry.list_skills():
        print(f"  - {s.name}: {s.description}")

    test_task = "What is 12 * 8?"
    found = registry.find_skill(test_task)
    print(f"\nTask: '{test_task}'")
    print(f"Matched skill: {found.name if found else 'None (normal pipeline)'}")
    if found:
        result = found.execute(test_task)
        print(f"Result: {result.output}")