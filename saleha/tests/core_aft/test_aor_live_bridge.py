"""Ground-truth physical verification of AOR-CK Live Sovereign Bridge."""

from __future__ import annotations

import pytest

from saleha.core.aft.aor_live_bridge import AORCKLiveBridge


def test_bridge_agent_registration_and_task_submission() -> None:
    """Assert bridge registers agents and submits tasks with event journal audit trail."""
    bridge = AORCKLiveBridge()
    agent = bridge.register_agent("coder_1", role="engineer", capabilities=["code_exec", "read_memory"])
    assert agent.agent_id == "coder_1"
    assert "code_exec" in agent.capabilities

    task = bridge.submit_task("t_build", objective="Compile binary", priority=2)
    assert task.task_id == "t_build"
    assert task.status == "pending"
    assert len(bridge.event_journal) == 2


def test_bridge_task_lease_fencing_tokens() -> None:
    """Assert claiming task lease assigns an exclusive worker and incremented fencing token."""
    bridge = AORCKLiveBridge()
    bridge.submit_task("t_1", objective="Job 1")

    token1, task1 = bridge.claim_task_lease("t_1", worker_id="worker_alpha")
    assert token1 == 1
    assert task1.status == "leased"
    assert task1.assigned_worker == "worker_alpha"

    # Already leased task cannot be claimed simultaneously
    with pytest.raises(RuntimeError):
        bridge.claim_task_lease("t_1", worker_id="worker_beta")


def test_bridge_dependency_ordering_enforcement() -> None:
    """Assert dependent task cannot be leased until predecessor is committed."""
    bridge = AORCKLiveBridge()
    bridge.submit_task("t_base", objective="Base schema")
    bridge.submit_task("t_downstream", objective="Downstream migration", dependencies=["t_base"])

    # Downstream cannot be leased before base is committed
    with pytest.raises(RuntimeError, match="Dependency 't_base' is not completed"):
        bridge.claim_task_lease("t_downstream", worker_id="worker_alpha")

    # Complete base task
    tok_base, _ = bridge.claim_task_lease("t_base", worker_id="worker_alpha")
    bridge.begin_cognitive_transaction("tx_base", "act_base")
    assert bridge.commit_cognitive_transaction("tx_base", "t_base", tok_base, verified_evidence=True)

    # Now downstream can be leased
    tok_down, task_down = bridge.claim_task_lease("t_downstream", worker_id="worker_alpha")
    assert tok_down > tok_base
    assert task_down.status == "leased"


def test_bridge_authorization_and_escalation_guard() -> None:
    """Assert bridge rejects unauthorized actions and privilege escalation attempts."""
    bridge = AORCKLiveBridge()
    bridge.register_agent("agent_read", role="reader", capabilities=["read_only"])

    # Unauthorized capability
    ok, reason = bridge.authorize_action("agent_read", "delete_db", ["admin_write"])
    assert not ok
    assert "Invariant I-01 violation" in reason

    # Privilege escalation
    ok_esc, reason_esc = bridge.authorize_action("agent_read", "grant_capability", [])
    assert not ok_esc
    assert "Invariant I-05 violation" in reason_esc


def test_bridge_transaction_commit_and_stale_fencing_rejection() -> None:
    """Assert unverified commit is refused (I-02) and stale fencing token aborts transaction."""
    bridge = AORCKLiveBridge()
    bridge.submit_task("t_verify", objective="Verify kernel")
    token, _ = bridge.claim_task_lease("t_verify", worker_id="worker_alpha")

    bridge.begin_cognitive_transaction("tx_verify", "act_verify")

    # 1. Unverified evidence refused (I-02)
    assert not bridge.commit_cognitive_transaction("tx_verify", "t_verify", token, verified_evidence=False)
    assert bridge.tasks["t_verify"].status == "failed"

    # 2. Stale fencing token rejected
    bridge.tasks["t_verify"].status = "pending"
    new_token, _ = bridge.claim_task_lease("t_verify", worker_id="worker_beta")
    bridge.begin_cognitive_transaction("tx_new", "act_verify_2")

    with pytest.raises(RuntimeError, match="Stale fencing token"):
        # Attempting to commit using the old stale token
        bridge.commit_cognitive_transaction("tx_new", "t_verify", fencing_token=token, verified_evidence=True)
