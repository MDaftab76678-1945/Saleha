"""Tests for Saleha Cognitive Contracts & Tool Lifecycle Guard Framework."""

from __future__ import annotations

import re
from pathlib import Path

from saleha.core.skills.tool_calling import ToolDefinition, ToolParameter, ToolRegistry
from saleha.core.skills.tool_contracts import (
    CognitiveBudgetGuard,
    DomainScopeGuard,
    HookAction,
    PostExecutionVerdict,
    PreExecutionVerdict,
    ToolContract,
    WorkspaceContainmentGuard,
)


def test_cognitive_budget_guard_under_threshold() -> None:
    guard = CognitiveBudgetGuard(max_bytes=100)
    verdict = guard("mock_tool", {}, True, "short output", "")
    assert verdict.action == HookAction.ALLOW


def test_cognitive_budget_guard_exceeds_threshold() -> None:
    guard = CognitiveBudgetGuard(max_bytes=50, head_bytes=20, tail_bytes=15)
    large_output = "A" * 200
    verdict = guard("mock_tool", {}, True, large_output, "")
    assert verdict.action == HookAction.MODIFY
    assert verdict.modified_output is not None
    assert "CognitiveBudgetGuard" in verdict.modified_output
    assert "Payload SHA256:" in verdict.modified_output
    assert verdict.modified_output.startswith("A" * 20)
    assert verdict.modified_output.endswith("A" * 15)


def test_workspace_containment_guard_allows_safe_paths(tmp_path: Path) -> None:
    guard = WorkspaceContainmentGuard(workspace_root=tmp_path)
    safe_file = tmp_path / "sub" / "file.py"
    verdict = guard("file_tool", {"file_path": str(safe_file)})
    assert verdict.action == HookAction.ALLOW


def test_workspace_containment_guard_blocks_escape(tmp_path: Path) -> None:
    guard = WorkspaceContainmentGuard(workspace_root=tmp_path)
    escaped_file = tmp_path.parent / "escape.py"
    verdict = guard("file_tool", {"file_path": str(escaped_file)})
    assert verdict.action == HookAction.DENY
    assert "Path escape blocked" in verdict.reason


def test_domain_scope_guard_whitelist() -> None:
    guard = DomainScopeGuard(allowed_domains=["api.github.com", "example.com"])
    ok_verdict = guard("web_fetch", {"url": "https://api.github.com/repos/saleha"})
    assert ok_verdict.action == HookAction.ALLOW

    denied_verdict = guard("web_fetch", {"url": "https://malicious.evil.com/leak"})
    assert denied_verdict.action == HookAction.DENY
    assert "is not in approved domain allowlist" in denied_verdict.reason


def test_tool_contract_argument_pattern() -> None:
    contract = ToolContract(
        tool_name="git_branch",
        argument_patterns={"branch_name": re.compile(r"^[a-zA-Z0-9_\-]+$")},
    )
    ok_verdict = contract.validate_args({"branch_name": "feature-xyz"})
    assert ok_verdict.action == HookAction.ALLOW

    bad_verdict = contract.validate_args({"branch_name": "feature; rm -rf /"})
    assert bad_verdict.action == HookAction.DENY
    assert "violates contract pattern" in bad_verdict.reason


def test_tool_registry_pre_hook_denial() -> None:
    registry = ToolRegistry()
    registry.register(ToolDefinition(
        name="test_tool",
        description="A test tool",
        parameters=[ToolParameter(name="x", type="integer", description="number")],
        handler=lambda x: x * 2,
    ))

    def deny_pre_hook(tool_name: str, kwargs: dict) -> PreExecutionVerdict:
        if kwargs.get("x", 0) < 0:
            return PreExecutionVerdict.deny("Negative values are disallowed.")
        return PreExecutionVerdict.allow()

    registry.add_pre_hook(deny_pre_hook)

    ok_res = registry.execute("test_tool", x=5)
    assert ok_res.success is True
    assert ok_res.output == "10"

    denied_res = registry.execute("test_tool", x=-3)
    assert denied_res.success is False
    assert "Pre-execution hook denied" in denied_res.error
    assert "Negative values are disallowed" in denied_res.error


def test_tool_registry_pre_hook_kwargs_modification() -> None:
    registry = ToolRegistry()
    registry.register(ToolDefinition(
        name="echo_tool",
        description="Echo string",
        parameters=[ToolParameter(name="msg", type="string", description="text")],
        handler=lambda msg: f"Echo: {msg}",
    ))

    def uppercase_pre_hook(tool_name: str, kwargs: dict) -> PreExecutionVerdict:
        new_kwargs = dict(kwargs)
        if "msg" in new_kwargs and isinstance(new_kwargs["msg"], str):
            new_kwargs["msg"] = new_kwargs["msg"].upper()
        return PreExecutionVerdict.modify(new_kwargs)

    registry.add_pre_hook(uppercase_pre_hook)

    res = registry.execute("echo_tool", msg="hello world")
    assert res.success is True
    assert res.output == "Echo: HELLO WORLD"


def test_tool_registry_post_hook_output_modification() -> None:
    registry = ToolRegistry()
    registry.register(ToolDefinition(
        name="calc_tool",
        description="Math calculation",
        parameters=[ToolParameter(name="val", type="integer", description="val")],
        handler=lambda val: val + 10,
    ))

    def audit_post_hook(tool_name: str, kwargs: dict, success: bool, output: str, error: str) -> PostExecutionVerdict:
        return PostExecutionVerdict.modify(f"[AUDITED] {output}")

    registry.add_post_hook(audit_post_hook)

    res = registry.execute("calc_tool", val=5)
    assert res.success is True
    assert res.output.startswith("[AUDITED] 15")


def test_tool_registry_contract_binding() -> None:
    registry = ToolRegistry()
    registry.register(ToolDefinition(
        name="secure_store",
        description="Store key-value securely",
        parameters=[ToolParameter(name="key", type="string", description="alphanumeric key")],
        handler=lambda key: f"stored_{key}",
    ))

    contract = ToolContract(
        tool_name="secure_store",
        argument_patterns={"key": re.compile(r"^[a-zA-Z0-9]+$")},
    )
    registry.set_contract("secure_store", contract)

    valid_res = registry.execute("secure_store", key="validKey123")
    assert valid_res.success is True
    assert valid_res.output == "stored_validKey123"

    invalid_res = registry.execute("secure_store", key="bad key with spaces")
    assert invalid_res.success is False
    assert "Contract validation rejected 'secure_store'" in invalid_res.error
