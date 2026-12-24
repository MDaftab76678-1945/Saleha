"""Tool policy profiles: narrow what an agent may do before it starts.

Profiles are static declarations (not a second approval gate): they decide
which tools exist and whether writes are even enabled, while the approval
gate still applies to anything risky that survives. ``trusted`` keeps the
existing behaviour; ``readonly`` and ``standard`` narrow it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

READ_ONLY_TOOLS: Tuple[str, ...] = (
    "list_dir",
    "read_file",
    "get_file_outline",
    "find_symbols",
    "find_callees",
    "goto_definition",
    "find_references",
    "inspect_symbol",
    "get_document_symbols",
    "search_repo",
    "scout_symbols",
    "find_importers",
    "diagnose_causal_fault",
    "disassemble_bytecode",
)

WRITE_TOOLS: Tuple[str, ...] = (
    "patch_file",
    "write_file",
    "run_code",
    "run_tests",
    "run_command",
    "run_aiep_native_task",
    "rollback_to_checkpoint",
)

STANDARD_EXTRA_TOOLS: Tuple[str, ...] = (
    "spawn_subagents",
    "spawn_background",
    "check_task",
    "cancel_task",
    "list_tasks",
)


@dataclass(frozen=True)
class PolicyProfile:
    name: str
    allow_write: bool
    allowed_tools: Optional[Tuple[str, ...]]
    description: str = ""


PROFILES: Dict[str, PolicyProfile] = {
    "readonly": PolicyProfile(
        name="readonly",
        allow_write=False,
        allowed_tools=READ_ONLY_TOOLS,
        description="Inspect the repository only; no file writes and no code execution.",
    ),
    "standard": PolicyProfile(
        name="standard",
        allow_write=True,
        allowed_tools=READ_ONLY_TOOLS + WRITE_TOOLS + STANDARD_EXTRA_TOOLS,
        description="Normal coding tools (read/write/test/subagents); approval gate still applies.",
    ),
    "trusted": PolicyProfile(
        name="trusted",
        allow_write=True,
        allowed_tools=None,
        description="Unrestricted tool set exposed to the loop; approval gate still applies.",
    ),
}


def get_profile(name: str) -> PolicyProfile:
    key = (name or "").strip().lower()
    if key not in PROFILES:
        raise ValueError(
            f"unknown policy profile '{name}'; choose one of: {', '.join(sorted(PROFILES))}")
    return PROFILES[key]


def normalize_tool_list(tools: Optional[Iterable[str]]) -> Optional[List[str]]:
    if tools is None:
        return None
    return list(dict.fromkeys(str(t).strip() for t in tools if str(t).strip()))


def apply_profile(
    profile: PolicyProfile,
    requested_tools: Optional[Sequence[str]] = None,
    allow_write: bool = False,
) -> Tuple[Optional[List[str]], bool]:
    """Narrow requested tools and write flag to fit the profile.

    Returns ``(allowed_tools, allow_write)``. When the profile enumerates
    tools, an explicit request is intersected with it; a request that leaves
    nothing falls back to the profile's own list instead of handing the loop
    an empty tool set that behaves like no restriction.
    """
    effective_write = bool(allow_write and profile.allow_write)
    requested = normalize_tool_list(requested_tools)
    if profile.allowed_tools is None:
        return requested, effective_write
    allowed = list(profile.allowed_tools)
    if not effective_write:
        allowed = [t for t in allowed if t not in WRITE_TOOLS]
    if requested is not None:
        narrowed = [t for t in requested if t in allowed]
        if narrowed:
            allowed = narrowed
    return allowed, effective_write
