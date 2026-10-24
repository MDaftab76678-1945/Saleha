"""Tests for Saleha Hierarchical KV Prompt-Cache Optimization Engine."""

from __future__ import annotations

from saleha.core.cognitive.prompt_cache_hierarchy import (
    PromptCacheHierarchy,
    PromptCacheTier,
)


def test_prompt_cache_hierarchy_ordering() -> None:
    cache = PromptCacheHierarchy()

    cache.set_invariant("01_identity", "You are Saleha, an autonomous agent.")
    cache.set_invariant("02_safety", "Never fabricate test results.")
    cache.set_schema("tool_search", "Tool: file_search(pattern, path)")
    cache.set_schema("tool_exec", "Tool: shell_exec(command)")

    prompt = cache.compose_prompt("User: fix bug in file.py", include_delimiters=True)

    assert "STATIC_INVARIANTS" in prompt
    assert "WORKSPACE_SCHEMAS" in prompt
    assert "EPHEMERAL_CONTEXT" in prompt

    # Verify deterministic ordering: Tier 0 precedes Tier 1 which precedes Tier 2
    idx_identity = prompt.find("You are Saleha")
    idx_safety = prompt.find("Never fabricate test results.")
    idx_tools = prompt.find("Tool: file_search")
    idx_user = prompt.find("User: fix bug in file.py")

    assert idx_identity != -1
    assert idx_safety > idx_identity
    assert idx_tools > idx_safety
    assert idx_user > idx_tools


def test_prompt_cache_prefix_stability() -> None:
    cache = PromptCacheHierarchy()
    cache.set_invariant("identity", "System Invariants")
    cache.set_schema("schema", "Tool Definitions")

    digest_1 = cache.get_prefix_digest()

    # Changing only ephemeral context should keep the prefix digest 100% stable
    metrics_turn_1 = cache.evaluate_metrics("Turn 1 message")
    metrics_turn_2 = cache.evaluate_metrics("Turn 2 message")

    assert metrics_turn_1.prefix_digest == digest_1
    assert metrics_turn_2.prefix_digest == digest_1
    assert metrics_turn_2.is_prefix_stable is True

    # Mutating a schema must alter the digest
    cache.set_schema("new_tool", "Tool: git_commit()")
    digest_2 = cache.get_prefix_digest()
    assert digest_2 != digest_1


def test_prompt_cache_removal() -> None:
    cache = PromptCacheHierarchy()
    cache.set_invariant("rule", "Rule 1")
    assert cache.remove_invariant("rule") is True
    assert cache.remove_invariant("non_existent") is False
