"""Load the bundled `agent_*.md` personas into the skill catalog.

These files carry real expertise -- a role statement, goals, binding constraints
and worked examples in the body -- and until now no execution path read them.
Loading each one as a catalog skill makes a persona reachable the way any other
skill is: `search_skills` finds it, and `execute_skill` hands its full
specification to a model.

Only one of the bundled personas ships a `system_prompt`, so the rest have
their role assembled from their goals and constraints instead of being loaded
with an empty instruction block.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from saleha.core.skills.skill_catalog import AgentSkillMetadata

PERSONA_DOMAIN = "persona"
PERSONA_GLOB = "agent_*.md"

_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", re.DOTALL)
_WORD = re.compile(r"[a-z0-9]+")
_MAX_KEYWORDS = 12

# Words that match half the catalog and therefore help nobody find a persona.
_KEYWORD_STOPWORDS = frozenset(
    {
        "and", "the", "for", "with", "every", "all", "any", "must", "not", "use",
        "via", "into", "from", "that", "this", "then", "than", "when", "will",
        "should", "each", "before", "under", "over", "within", "while", "also",
        "new", "one", "two", "per", "are", "was", "its", "has", "have", "been",
        "role", "goal", "goals", "skill", "agent", "engineer", "persona", "file",
    }
)


def split_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Return the frontmatter mapping and the markdown body.

    A file with absent or unparseable frontmatter is not an error: it returns an
    empty mapping and the whole text as the body, so the persona still loads.
    """
    match = _FRONTMATTER.match(text)
    if not match:
        return {}, text.strip()
    try:
        import yaml

        data = yaml.safe_load(match.group(1))
    except Exception:
        return {}, text.strip()
    if not isinstance(data, dict):
        return {}, text.strip()
    return data, match.group(2).strip()


def _as_list(value: Any) -> List[str]:
    """Frontmatter lists arrive as list, string, or nothing at all."""
    if value is None:
        return []
    if isinstance(value, str):
        stripped = value.strip()
        return [stripped] if stripped else []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def build_persona_prompt(meta: Dict[str, Any], body: str) -> str:
    """Render a persona file into the instruction block a model actually receives."""
    sections: List[str] = []
    system_prompt = str(meta.get("system_prompt") or "").strip()
    if system_prompt:
        sections.append(system_prompt)

    goals = _as_list(meta.get("goals"))
    if goals:
        sections.append("GOALS:\n" + "\n".join(f"- {goal}" for goal in goals))

    constraints = _as_list(meta.get("constraints"))
    if constraints:
        sections.append(
            "CONSTRAINTS (binding -- a deliverable violating one of these is wrong):\n"
            + "\n".join(f"- {item}" for item in constraints)
        )

    tools = _as_list(meta.get("allowed_tools"))
    if tools:
        sections.append("TOOLS AVAILABLE:\n" + ", ".join(tools))

    if body:
        sections.append("SPECIFICATION AND WORKED EXAMPLES:\n" + body)

    if not sections:
        sections.append("(this persona file carried no instruction content)")
    return "\n\n".join(sections)


def persona_keyword_set(display_name: str, goals: List[str]) -> List[str]:
    """Keywords that make a persona findable, drawn from its title and its goals."""
    words = _WORD.findall(display_name.lower())
    for goal in goals:
        words.extend(_WORD.findall(goal.lower()))
    ordered: List[str] = []
    for word in words:
        if len(word) < 3 or word in _KEYWORD_STOPWORDS or word in ordered:
            continue
        ordered.append(word)
    return ordered[:_MAX_KEYWORDS]


def persona_skill_from_file(path: Path) -> AgentSkillMetadata:
    """Build a catalog skill from one `agent_*.md` file."""
    meta, body = split_frontmatter(path.read_text(encoding="utf-8"))

    raw_id = str(meta.get("id") or path.stem).strip()
    name = re.sub(r"\W+", "_", raw_id).strip("_").lower()
    display_name = str(meta.get("name") or raw_id.replace("_", " ")).strip()

    goals = _as_list(meta.get("goals"))
    constraints = _as_list(meta.get("constraints"))
    keywords = persona_keyword_set(display_name, goals + constraints) or [name]
    if name not in keywords:
        keywords.insert(0, name)

    description = display_name
    if goals:
        description = f"{display_name} -- {goals[0]}"
    elif not body:
        description = f"{display_name} (no instruction content in this file)"

    prompt_template = build_persona_prompt(meta, body)

    return AgentSkillMetadata(
        name=name,
        domain=PERSONA_DOMAIN,
        description=description,
        trigger_keywords=keywords,
        input_schema={
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": f"Work for the {display_name} persona"},
                "context": {"type": "object", "description": "Optional execution parameters"},
            },
            "required": ["task"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "success": {"type": "boolean"},
                "result": {"type": "string"},
                "artifacts": {"type": "array"},
            },
        },
        tags=[PERSONA_DOMAIN, str(meta.get("type") or "agent_profile")],
        prompt_template=prompt_template,
    )


def load_persona_skills(catalog: Any, skills_dir: Path | str | None = None) -> List[str]:
    """Register every bundled persona in `catalog`. Returns the names registered."""
    directory = Path(skills_dir) if skills_dir else Path(__file__).resolve().parents[2] / "skills"
    loaded: List[str] = []
    if not directory.is_dir():
        return loaded
    for path in sorted(directory.glob(PERSONA_GLOB)):
        skill = persona_skill_from_file(path)
        catalog.register_skill(skill)
        loaded.append(skill.name)
    return loaded