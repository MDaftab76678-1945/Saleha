"""Unit tests for AG-UI event streaming and A2UI collaborative workspace state store."""

from saleha.core.ui import (
    A2UIStateStore,
    AGUIEvent,
    AGUIEventType,
    CollaborativeWorkspaceState,
)


def test_agui_event_formatting() -> None:
    event = AGUIEvent(
        event_type=AGUIEventType.TOOL_CALL_START,
        session_id="sess_100",
        task_id="task_200",
        payload={"tool": "deploy_prod", "args": {"env": "prod"}},
    )
    sse = event.to_sse()
    assert sse.startswith("event: TOOL_CALL_START\n")
    assert '"tool": "deploy_prod"' in sse
    assert '"sessionId": "sess_100"' in sse
    assert sse.endswith("\n\n")


def test_a2ui_shared_state_store_deltas_and_subscriptions() -> None:
    store = A2UIStateStore(session_id="sess_alpha")
    received_events = []
    store.subscribe(lambda ev: received_events.append(ev))

    # Goal update
    store.set_active_goal("Deploy resilient payment service")
    assert store.state.active_goal == "Deploy resilient payment service"
    assert store.state.version == 2

    # Task state patch
    store.update_task_state("task_01", {"status": "working", "assignedAgent": "deployer"})
    assert "task_01" in store.state.task_graph
    assert store.state.task_graph["task_01"]["status"] == "working"
    assert store.state.version == 3

    # Human approval interrupt
    store.request_human_approval(
        task_id="task_01",
        action_id="act_01",
        requested_by_agent="deployer",
        tool_name="deploy_prod",
        risk_level="critical",
        payload_preview={"cluster": "k8s-prod"},
    )
    assert "task_01" in store.state.pending_human_approvals
    assert store.state.pending_human_approvals["task_01"]["riskLevel"] == "critical"

    # Human approval resolution
    resolved = store.resolve_human_approval("task_01", approved=True)
    assert resolved is not None
    assert "task_01" not in store.state.pending_human_approvals

    # Shared data update
    store.update_shared_data("budget_limit_usd", 500)
    assert store.state.shared_data["budget_limit_usd"] == 500

    # Ensure all events were captured
    assert len(received_events) >= 5
    assert any(e.event_type == AGUIEventType.INTERRUPT_APPROVAL_REQUIRED for e in received_events)
