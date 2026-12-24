import os

from saleha.core.harness.approval_gate import (
    DANGEROUS_ACTIONS,
    ApprovalGate,
    approve,
    get_mode,
    requires_approval,
)


def test_approve() -> None:
    os.environ['SALEHA_APPROVAL'] = 'dangerous'
    assert approve('shell_exec', 'Run dangerous command') is False

    def mock_confirm(_prompt: str) -> bool:
        return True
    assert approve('file_write', 'Write to file', confirmer=mock_confirm) is True

def test_approval_gate() -> None:
    approval_gate = ApprovalGate(mode='always')
    assert approval_gate.get_mode() == 'always'
    for action_type in DANGEROUS_ACTIONS:
        assert approval_gate.requires_approval(action_type) is True

    # This assertion used to pass only because test_approve -- which runs
    # first in this file -- sets SALEHA_APPROVAL='dangerous' and never
    # restores it. The test was relying on another test's leaked state to
    # establish its own precondition. conftest.py now restores that variable
    # around every test, which removed the leak and exposed the dependency.
    #
    # `check()` honours the constructor mode as of pass 60; with no mode set
    # it resolves through the environment exactly as before, which is the
    # production path (the module singleton is built with no mode).
    prev = os.environ.get('SALEHA_APPROVAL')
    os.environ['SALEHA_APPROVAL'] = 'dangerous'
    try:
        approval_gate = ApprovalGate()
        for action_type in ['file_write', 'file_patch']:
            # Non-TTY, so an action needing approval is denied fail-closed.
            assert approval_gate.check(action_type, 'Write to file') is False
    finally:
        if prev is None:
            os.environ.pop('SALEHA_APPROVAL', None)
        else:
            os.environ['SALEHA_APPROVAL'] = prev

def test_get_mode_with_env_var() -> None:
    os.environ['SALEHA_APPROVAL'] = 'all'
    assert get_mode() == 'always'

def test_requires_approval_with_env_var() -> None:
    os.environ['SALEHA_APPROVAL'] = 'dangerous'
    for action_type in DANGEROUS_ACTIONS:
        assert requires_approval(action_type) is True

def test_approve_with_env_var() -> None:
    os.environ['SALEHA_APPROVAL'] = 'dangerous'
    assert approve('shell_exec', 'Run dangerous command') is False


def test_constructor_mode_is_honoured_by_check() -> None:
    """check() used to delegate to the module-level approve(), which reads
    SALEHA_APPROVAL -- so `mode=` was ignored and an instance built as the
    strictest setting auto-approved everything when the env was unset.

    That failure was fail-OPEN: requires_approval() said the action was gated
    while check() waved it through. The two halves of one object disagreed."""
    prev = os.environ.get('SALEHA_APPROVAL')
    os.environ.pop('SALEHA_APPROVAL', None)
    try:
        strict = ApprovalGate(mode='always')
        assert strict.requires_approval('file_write') is True
        # Non-TTY, no confirmer -> denied. Previously this returned True.
        assert strict.check('file_write', 'w') is False

        risky = ApprovalGate(mode='dangerous')
        assert risky.requires_approval('file_write') is True
        assert risky.check('file_write', 'w') is False

        relaxed = ApprovalGate(mode='off')
        assert relaxed.requires_approval('file_write') is False
        assert relaxed.check('file_write', 'w') is True
    finally:
        if prev is None:
            os.environ.pop('SALEHA_APPROVAL', None)
        else:
            os.environ['SALEHA_APPROVAL'] = prev


def test_no_mode_instance_still_tracks_the_environment() -> None:
    """The production path: the module singleton is built with no mode, so
    fixing the override must not change how it behaves."""
    prev = os.environ.get('SALEHA_APPROVAL')
    try:
        for env, expected in (('off', True), ('dangerous', False), ('always', False)):
            os.environ['SALEHA_APPROVAL'] = env
            gate = ApprovalGate()
            assert gate.check('file_write', 'w') is expected, env
            # and it must agree with the module-level function it replaced
            assert gate.check('file_write', 'w') is approve('file_write', 'w'), env
    finally:
        if prev is None:
            os.environ.pop('SALEHA_APPROVAL', None)
        else:
            os.environ['SALEHA_APPROVAL'] = prev


def test_check_still_accepts_an_injected_confirmer() -> None:
    prev = os.environ.get('SALEHA_APPROVAL')
    os.environ.pop('SALEHA_APPROVAL', None)
    try:
        gate = ApprovalGate(mode='always')
        assert gate.check('file_write', 'w', confirmer=lambda _p: True) is True
        assert gate.check('file_write', 'w', confirmer=lambda _p: False) is False
    finally:
        if prev is None:
            os.environ.pop('SALEHA_APPROVAL', None)
        else:
            os.environ['SALEHA_APPROVAL'] = prev


def test_normalize_action() -> None:
    from saleha.core.harness.approval_gate import normalize_action

    assert normalize_action("file_delete") == "file_delete"
    assert normalize_action("fs:file_delete") == "file_delete"
    assert normalize_action("tools.file_write") == "file_write"
    assert normalize_action("tool_call:git.git_reset_hard") == "git_reset_hard"


def test_get_action_risk_level() -> None:
    from saleha.core.harness.approval_gate import get_action_risk_level

    assert get_action_risk_level("git_reset_hard") == "critical"
    assert get_action_risk_level("vault_write") == "critical"
    assert get_action_risk_level("fs:file_delete") == "critical"
    assert get_action_risk_level("shell_exec") == "dangerous"
    assert get_action_risk_level("tools.file_write") == "dangerous"
    assert get_action_risk_level("read_file") == "standard"
    assert get_action_risk_level("list_dir") == "standard"


def test_approval_decision_history() -> None:
    gate = ApprovalGate(mode="always")
    gate.clear_history()

    # Confirmed action
    gate.check("file_write", "create a test file", confirmer=lambda _p: True)
    # Denied action
    gate.check("shell_exec", "run bash script", confirmer=lambda _p: False)

    history = gate.get_history()
    assert len(history) == 2
    assert history[0].action_type == "file_write"
    assert history[0].approved is True
    assert history[0].reason == "user_confirmed"

    assert history[1].action_type == "shell_exec"
    assert history[1].approved is False
    assert history[1].reason == "user_denied_or_non_tty"

    gate.clear_history()
    assert len(gate.get_history()) == 0


def test_namespaced_requires_approval() -> None:
    gate = ApprovalGate(mode="dangerous")
    assert gate.requires_approval("fs:file_delete") is True
    assert gate.requires_approval("tools.file_write") is True
    assert gate.requires_approval("tools.read_file") is False


# ---------------------------------------------------------------------------
# The naming drift that left a hole in `dangerous` mode.
#
# Measured before the fix: agentic_loop.py asked approval for "file_write" and
# files.py asked for "write_file". Only "file_write" was in DANGEROUS_ACTIONS,
# so the same file write was gated through one call site and waved through the
# other. "run_code" was not gated at all, so executing code had no prompt in
# front of it. Both call sites did call approve() -- the call was made and the
# gate said no.
# ---------------------------------------------------------------------------


def test_aliases_are_gated_exactly_like_their_canonical_name() -> None:
    from saleha.core.harness.approval_gate import canonical_action

    gate = ApprovalGate(mode="dangerous")
    for alias, canonical in (("write_file", "file_write"), ("read_file", "file_read"),
                             ("exec_shell", "shell_exec"), ("execute_code", "run_code"),
                             ("git_reset", "git_reset_hard")):
        assert canonical_action(alias) == canonical, alias
        assert gate.requires_approval(alias) == gate.requires_approval(canonical), alias


def test_run_code_is_gated_in_dangerous_mode() -> None:
    """Executing arbitrary code is at least as serious as writing a file."""
    from saleha.core.harness.approval_gate import get_action_risk_level

    gate = ApprovalGate(mode="dangerous")
    assert gate.requires_approval("run_code") is True
    assert get_action_risk_level("run_code") == "dangerous"
    assert "run_code" in DANGEROUS_ACTIONS


def test_write_file_and_file_write_are_both_gated() -> None:
    gate = ApprovalGate(mode="dangerous")
    assert gate.requires_approval("write_file") is True
    assert gate.requires_approval("file_write") is True


def test_unregistered_privileged_action_fails_closed() -> None:
    """A new call site inventing a name must not silently bypass the gate.

    Fail-closed is the behaviour the repo's own security persona calls for
    ("Fail closed on ambiguous authorization findings"). Read-only and benign
    names stay ungated, or `dangerous` mode would be unusable.
    """
    gate = ApprovalGate(mode="dangerous")
    for name in ("overwrite_file", "exec_sql", "truncate_table", "wipe_logs",
                 "sudo_escalate", "deploy_prod", "disable_audit"):
        assert gate.requires_approval(name) is True, name

    for name in ("read_file", "list_dir", "search_repo", "summarize_text",
                 "make_coffee", "render_chart"):
        assert gate.requires_approval(name) is False, name


def test_off_mode_stays_off_for_everything() -> None:
    """Fail-closed applies to `dangerous`, not to the documented default."""
    gate = ApprovalGate(mode="off")
    for name in ("run_code", "write_file", "overwrite_file", "shell_exec"):
        assert gate.requires_approval(name) is False, name


def test_unregistered_action_is_reported_as_such() -> None:
    from saleha.core.harness.approval_gate import canonical_action, unregistered_action

    assert unregistered_action("overwrite_file") is True
    assert unregistered_action("write_file") is False
    assert canonical_action("overwrite_file") == ""
    assert canonical_action("write_file") == "file_write"


def test_every_dangerous_action_resolves_to_a_canonical_name() -> None:
    """A gated name nobody can resolve would gate nothing."""
    from saleha.core.harness.approval_gate import canonical_action

    for action in DANGEROUS_ACTIONS:
        assert canonical_action(action) == action, action




def test_default_and_invalid_modes_require_dangerous_action_approval() -> None:
    previous = os.environ.get("SALEHA_APPROVAL")
    try:
        os.environ.pop("SALEHA_APPROVAL", None)
        assert get_mode() == "dangerous"
        assert requires_approval("shell_exec") is True
        assert requires_approval("file_write") is True
        os.environ["SALEHA_APPROVAL"] = "unrecognized-mode"
        assert get_mode() == "dangerous"
        assert requires_approval("run_code") is True
    finally:
        if previous is None:
            os.environ.pop("SALEHA_APPROVAL", None)
        else:
            os.environ["SALEHA_APPROVAL"] = previous


def test_invalid_constructor_mode_fails_closed() -> None:
    gate = ApprovalGate(mode="definitely-not-a-mode")
    assert gate.get_mode() == "dangerous"
    assert gate.requires_approval("shell_exec") is True
    assert gate.check("shell_exec", "dangerous action") is False
