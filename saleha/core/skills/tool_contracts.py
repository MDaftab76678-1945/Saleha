"""Saleha Core: Cognitive Contracts & Tool Lifecycle Guard Architecture.

Provides formal pre- and post-execution invariant verification, cognitive load
budgeting, and extensible lifecycle hooks for Saleha's tool execution engine.

Advanced Architecture:
1. Typed Hook Protocols (Pre/Post-Execution) with explicit Verdicts (ALLOW, MODIFY, DENY, HALT).
2. Cognitive Load Budget Guard: Head/tail preservation with cryptographic fingerprinting
   to protect local models (3B/4B) from context explosion without data fabrication.
3. Workspace Containment Guard: Prohibits path-traversal escapes via pathlib resolution.
4. Domain Scope Guard: Prohibits untrusted SSRF/network access.
"""

from __future__ import annotations

import enum
import hashlib
import re
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence


class HookAction(enum.Enum):
    """Action outcome returned by a tool lifecycle hook."""
    ALLOW = "allow"
    MODIFY = "modify"
    DENY = "deny"
    HALT = "halt"


@dataclass
class PreExecutionVerdict:
    """Outcome of pre-tool validation."""
    action: HookAction = HookAction.ALLOW
    modified_kwargs: Optional[Dict[str, Any]] = None
    reason: str = ""

    @classmethod
    def allow(cls) -> PreExecutionVerdict:
        return cls(action=HookAction.ALLOW)

    @classmethod
    def modify(cls, new_kwargs: Dict[str, Any], reason: str = "") -> PreExecutionVerdict:
        return cls(action=HookAction.MODIFY, modified_kwargs=new_kwargs, reason=reason)

    @classmethod
    def deny(cls, reason: str) -> PreExecutionVerdict:
        return cls(action=HookAction.DENY, reason=reason)

    @classmethod
    def halt(cls, reason: str) -> PreExecutionVerdict:
        return cls(action=HookAction.HALT, reason=reason)


@dataclass
class PostExecutionVerdict:
    """Outcome of post-tool invariant checking."""
    action: HookAction = HookAction.ALLOW
    modified_output: Optional[str] = None
    reason: str = ""

    @classmethod
    def allow(cls) -> PostExecutionVerdict:
        return cls(action=HookAction.ALLOW)

    @classmethod
    def modify(cls, new_output: str, reason: str = "") -> PostExecutionVerdict:
        return cls(action=HookAction.MODIFY, modified_output=new_output, reason=reason)

    @classmethod
    def deny(cls, reason: str) -> PostExecutionVerdict:
        return cls(action=HookAction.DENY, reason=reason)


# Hook callable signatures
PreHookCallable = Callable[[str, Dict[str, Any]], PreExecutionVerdict]
PostHookCallable = Callable[[str, Dict[str, Any], bool, str, str], PostExecutionVerdict]


@dataclass
class CognitiveBudgetGuard:
    """Enforces strict token and byte ceilings to protect local model attention spans.

    Instead of blind truncation, it retains structural head and tail content, calculates
    a SHA256 integrity hash of the raw payload, and injects clear omission metrics.
    """
    max_bytes: int = 16384  # 16 KB default ceiling (~4000 tokens)
    head_bytes: int = 10240
    tail_bytes: int = 4096

    def __call__(
        self,
        tool_name: str,
        kwargs: Dict[str, Any],
        success: bool,
        output: str,
        error: str,
    ) -> PostExecutionVerdict:
        del tool_name, kwargs, success, error  # Unused in generic budget check
        raw_bytes = output.encode("utf-8", errors="replace")
        total_len = len(raw_bytes)
        if total_len <= self.max_bytes:
            return PostExecutionVerdict.allow()

        digest = hashlib.sha256(raw_bytes).hexdigest()[:16]
        head = raw_bytes[: self.head_bytes].decode("utf-8", errors="ignore")
        tail = raw_bytes[total_len - self.tail_bytes :].decode("utf-8", errors="ignore")
        omitted = total_len - self.head_bytes - self.tail_bytes

        truncated_text = (
            f"{head}\n\n"
            f"[... CognitiveBudgetGuard: {omitted} bytes omitted to protect attention budget ...]\n"
            f"[... Payload SHA256: {digest} | Total bytes: {total_len} ...]\n\n"
            f"{tail}"
        )
        return PostExecutionVerdict.modify(
            truncated_text,
            reason=f"Output exceeded {self.max_bytes} bytes; compressed with head/tail preservation.",
        )


@dataclass
class WorkspaceContainmentGuard:
    """Pre-execution guard ensuring filesystem operations never escape workspace bounds."""
    workspace_root: Path
    path_param_names: Sequence[str] = ("path", "file_path", "target_file", "filename", "filepath")
    allow_nonexistent: bool = True

    def __post_init__(self) -> None:
        self.workspace_root = self.workspace_root.resolve()

    def __call__(self, tool_name: str, kwargs: Dict[str, Any]) -> PreExecutionVerdict:
        del tool_name
        for param in self.path_param_names:
            val = kwargs.get(param)
            if not isinstance(val, str) or not val.strip():
                continue

            try:
                candidate = Path(val).expanduser()
                if not candidate.is_absolute():
                    candidate = self.workspace_root / candidate
                resolved = candidate.resolve()
            except (ValueError, OSError) as exc:
                return PreExecutionVerdict.deny(f"Malformed path for '{param}': {exc}")

            try:
                resolved.relative_to(self.workspace_root)
            except ValueError:
                return PreExecutionVerdict.deny(
                    f"Path escape blocked for '{param}': {val} is outside workspace root ({self.workspace_root})"
                )

        return PreExecutionVerdict.allow()


@dataclass
class DomainScopeGuard:
    """Pre-execution guard restricting external network requests to an approved domain whitelist."""
    allowed_domains: Sequence[str] = field(default_factory=list)
    url_param_names: Sequence[str] = ("url", "uri", "endpoint")

    def __call__(self, tool_name: str, kwargs: Dict[str, Any]) -> PreExecutionVerdict:
        del tool_name
        if not self.allowed_domains:
            return PreExecutionVerdict.allow()

        for param in self.url_param_names:
            val = kwargs.get(param)
            if not isinstance(val, str) or not val.strip():
                continue

            parsed = urllib.parse.urlparse(val)
            host = (parsed.hostname or "").lower()
            if not host:
                return PreExecutionVerdict.deny(f"Missing host in '{param}': {val}")

            matched = False
            for allowed in self.allowed_domains:
                clean_allowed = allowed.lower().lstrip(".")
                if host == clean_allowed or host.endswith(f".{clean_allowed}"):
                    matched = True
                    break

            if not matched:
                return PreExecutionVerdict.deny(
                    f"Domain '{host}' is not in approved domain allowlist: {list(self.allowed_domains)}"
                )

        return PreExecutionVerdict.allow()


@dataclass
class ToolContract:
    """Structural invariant specification bound to a specific tool definition."""
    tool_name: str
    pre_hooks: List[PreHookCallable] = field(default_factory=list)
    post_hooks: List[PostHookCallable] = field(default_factory=list)
    argument_patterns: Dict[str, re.Pattern] = field(default_factory=dict)

    def validate_args(self, kwargs: Dict[str, Any]) -> PreExecutionVerdict:
        for param, pattern in self.argument_patterns.items():
            val = kwargs.get(param)
            if val is not None and isinstance(val, str):
                if not pattern.search(val):
                    return PreExecutionVerdict.deny(
                        f"Argument '{param}' value '{val}' violates contract pattern: {pattern.pattern}"
                    )
        return PreExecutionVerdict.allow()
