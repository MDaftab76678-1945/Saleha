"""
Saleha Core: Human-In-The-Loop Approval Gate

Enforces physical boundaries on autonomous actions:

    SALEHA_APPROVAL=dangerous  (default) Require approval for dangerous actions
    SALEHA_APPROVAL=dangerous  Require interactive confirmation for high-risk actions
                               (shell_exec, run_code, file_write, file_delete, git_commit, etc.)
    SALEHA_APPROVAL=always     Require interactive confirmation for every gated action

In non-TTY environments (CI/headless scripts without active stdin), actions that require
approval fail closed (denied, returning False) unless SALEHA_APPROVAL=off is explicitly set.

How an action is matched
------------------------
Risk is decided on ONE canonical spelling per action, resolved through `_ALIASES`.
This matters because the two spellings of the same action had drifted: `agentic_loop.py`
asked approval for `file_write` while `files.py` asked for `write_file`. Only the first
was in the gated set, so under `SALEHA_APPROVAL=dangerous` the exact same write was
gated through one call site and waved through the other. A name that is registered under
any spelling is now gated under all of them.

An action that is not registered at all is gated anyway when its name contains a
privileged verb (`write`, `delete`, `exec`, `run`, `reset`, `export`, `commit`, ...).
Inventing a new call site should fail closed, not quietly bypass the gate until a test
notices -- which is how `run_code` ended up executing code with no gate in front of it.
"""

from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Set

# One canonical spelling per action. Call sites use these; anything else is
# resolved through _ALIASES, and what is left is unregistered.
CANONICAL_ACTIONS: Set[str] = {
    "shell_exec",
    "run_code",
    "file_read",
    "file_write",
    "file_patch",
    "file_delete",
    "git_commit",
    "git_push",
    "git_reset_hard",
    "vault_write",
    "vault_export",
    "forge_tool",
    "network_request",
    "package_install",
    "search_repo",
    "list_dir",
    "subagent_spawn",
}

# Spellings that mean a registered action. Keep this list when an action gains a
# second name in the wild; do not add the new spelling to DANGEROUS_ACTIONS too,
# or the drift this table exists to remove comes straight back.
_ACTION_ALIASES = {
    "write_file": "file_write",
    "read_file": "file_read",
    "patch_file": "file_patch",
    "delete_file": "file_delete",
    "exec_shell": "shell_exec",
    "shell_command": "shell_exec",
    "bash": "shell_exec",
    "execute_code": "run_code",
    "python_exec": "run_code",
    "aiep_exec": "run_code",
    "git_reset": "git_reset_hard",
    "git_pull_force": "git_reset_hard",
    "http_request": "network_request",
    "curl": "network_request",
    "pip_install": "package_install",
    "npm_install": "package_install",
    "dir_list": "list_dir",
    "grep_repo": "search_repo",
}

CRITICAL_ACTIONS: Set[str] = {
    "git_reset_hard",
    "vault_write",
    "vault_export",
    "file_delete",
}

DANGEROUS_ACTIONS: Set[str] = {
    "shell_exec",
    "run_code",
    "git_commit",
    "git_push",
    "vault_write",
    "vault_export",
    "file_delete",
    "file_write",
    "file_patch",
    "git_reset_hard",
    "forge_tool",
    "network_request",
    "package_install",
    "subagent_spawn",
}

# Substrings that make an unregistered action dangerous. Deliberately verb-shaped
# rather than name-shaped: `write_file` and `overwrite_file` are the same risk, and
# neither is a name anyone thought of in advance.
PRIVILEGED_VERBS = (
    "write", "delete", "erase", "remove", "truncate", "wipe", "purge", "destroy",
    "chmod", "chown",
    "exec", "execute", "run", "spawn", "eval", "compile",
    "reset", "revert", "force", "push", "commit", "merge", "rebase",
    "export", "install", "upload", "deploy", "publish",
    "kill", "drop", "grant", "sudo", "decrypt",
    "bypass", "disable",
)

_MODE_ALIASES = {
    "none": "off",
    "never": "off",
    "risky": "dangerous",
    "all": "always",
    "every": "always",
}
VALID_MODES = ("off", "dangerous", "always")


@dataclass
class ApprovalDecision:
    action_type: str
    description: str
    approved: bool
    reason: str
    timestamp: float = field(default_factory=time.time)


def normalize_action(action_type: str) -> str:
    """Strip any namespace or prefix: 'fs:file_delete', 'tool_call:git.git_reset_hard'."""
    clean = (action_type or "").strip().lower()
    for separator in (":", ".", "/", "->"):
        if separator in clean:
            clean = clean.split(separator)[-1]
    return clean


def canonical_action(action_type: str) -> str:
    """The registered name for an action, or '' when nothing is registered under it."""
    clean = normalize_action(action_type)
    clean = _ACTION_ALIASES.get(clean, clean)
    return clean if clean in CANONICAL_ACTIONS else ""


def _looks_privileged(action_type: str) -> bool:
    """Whether an unregistered action name describes a privileged operation."""
    name = normalize_action(action_type)
    return any(verb in name for verb in PRIVILEGED_VERBS)


def get_action_risk_level(action_type: str) -> str:
    """Classifies an action into 'critical', 'dangerous', or 'standard' risk tier."""
    canonical = canonical_action(action_type)
    if canonical in CRITICAL_ACTIONS:
        return "critical"
    if canonical in DANGEROUS_ACTIONS:
        return "dangerous"
    if not canonical and _looks_privileged(action_type):
        # Unregistered but privileged: gated anyway, and reported as unregistered so
        # the name gets fixed rather than staying a silent hole.
        return "dangerous"
    return "standard"


def unregistered_action(action_type: str) -> bool:
    """True when no canonical name is registered for this action."""
    return not canonical_action(action_type)


def get_mode() -> str:
    raw = (os.getenv("SALEHA_APPROVAL") or "dangerous").strip().lower()
    mode = _MODE_ALIASES.get(raw, raw)
    return mode if mode in VALID_MODES else "dangerous"


def _mode_requires_approval(mode: str, action_type: str) -> bool:
    if mode == "always":
        return True
    if mode == "dangerous":
        return get_action_risk_level(action_type) in ("critical", "dangerous")
    return False


def requires_approval(action_type: str) -> bool:
    return _mode_requires_approval(get_mode(), action_type)


def _cli_confirm(prompt: str) -> bool:
    """Interactive TTY confirmation; fails closed (False) in headless/non-TTY environments."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    try:
        import click
        return click.confirm(prompt, default=False)
    except Exception:
        return False


def _ask(
    action_type: str,
    description: str,
    confirmer: Optional[Callable[[str], bool]],
) -> bool:
    """Executes the confirmation callback for an action requiring explicit permission."""
    confirm = confirmer or _cli_confirm
    try:
        return confirm(f"[Saleha {action_type}] {description} -- approve?")
    except Exception:
        return False


class ApprovalGate:
    """Object-oriented interface for human-in-the-loop permission checking."""

    def __init__(self, mode: Optional[str] = None) -> None:
        if mode:
            clean = mode.strip().lower()
            self._override_mode: Optional[str] = _MODE_ALIASES.get(clean, clean)
            if self._override_mode not in VALID_MODES:
                self._override_mode = "dangerous"
        else:
            self._override_mode = None
        self.history: List[ApprovalDecision] = []

    def get_mode(self) -> str:
        return self._override_mode or get_mode()

    def requires_approval(self, action_type: str) -> bool:
        mode = self._override_mode or get_mode()
        return _mode_requires_approval(mode, action_type)

    def record_decision(
        self, action_type: str, description: str, approved: bool, reason: str
    ) -> ApprovalDecision:
        decision = ApprovalDecision(
            action_type=action_type,
            description=description,
            approved=approved,
            reason=reason,
            timestamp=time.time(),
        )
        self.history.append(decision)
        return decision

    def get_history(self) -> List[ApprovalDecision]:
        return list(self.history)

    def clear_history(self) -> None:
        self.history.clear()

    def check(
        self,
        action_type: str,
        description: str,
        confirmer: Optional[Callable[[str], bool]] = None,
    ) -> bool:
        """Permission check for a gated action, honouring instance-level mode override and tracking history."""
        if not self.requires_approval(action_type):
            self.record_decision(action_type, description, True, "mode_bypassed")
            return True
        approved = _ask(action_type, description, confirmer)
        reason = "user_confirmed" if approved else "user_denied_or_non_tty"
        self.record_decision(action_type, description, approved, reason)
        return approved


def approve(
    action_type: str,
    description: str,
    confirmer: Optional[Callable[[str], bool]] = None,
) -> bool:
    """Request permission for a gated action. Auto-approves if gating is not required."""
    return approval_gate.check(action_type, description, confirmer)


approval_gate = ApprovalGate()


