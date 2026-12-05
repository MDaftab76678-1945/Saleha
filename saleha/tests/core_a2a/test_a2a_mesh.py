"""Unit tests for A2A AgentCard discovery, task lifecycle state transitions, and router coordination."""

import pytest

from saleha.core.a2a import (
    A2ACoordinator,
    A2AInvalidStateTransitionError,
    A2ASpecialistAgent,
    A2ATask,
    AgentCard,
    AgentSkill,
    TaskState,
)


def test_agent_card_serialization() -> None:
    skill = AgentSkill(
        id="audit_pr",
        name="Audit Pull Request",
        description="Audits PR for vulnerabilities",
        tags=["security", "compliance"],
        examples=["Audit PR #101"],
    )
    card = AgentCard(
        name="Security Auditor",
        description="Audits codebases",
        url="https://auditor.agents.internal/a2a",
        version="1.0.0",
        skills=[skill],
    )
    data = card.to_dict()
    assert data["name"] == "Security Auditor"
    assert data["skills"][0]["id"] == "audit_pr"

    json_str = card.to_json()
    reconstructed = AgentCard.from_json(json_str)
    assert reconstructed.name == card.name
    assert reconstructed.url == card.url
    assert len(reconstructed.skills) == 1
    assert reconstructed.skills[0].id == "audit_pr"


def test_task_lifecycle_transitions() -> None:
    task = A2ATask(
        task_id="task_001",
        initiator_agent_id="coordinator",
        assigned_agent_url="https://agent.local",
        skill_id="audit_pr",
        input_payload={"pr": 12},
    )
    assert task.state == TaskState.SUBMITTED
    assert not task.is_terminal()

    # submitted -> working
    task.transition_to(TaskState.WORKING, "Started work")
    assert task.state == TaskState.WORKING

    # working -> input_required
    task.transition_to(TaskState.INPUT_REQUIRED, "Need more info")
    assert task.state == TaskState.INPUT_REQUIRED

    # input_required -> working
    task.transition_to(TaskState.WORKING, "Got input")
    assert task.state == TaskState.WORKING

    # working -> auth_required
    task.transition_to(TaskState.AUTH_REQUIRED, "Critical risk gate")
    assert task.state == TaskState.AUTH_REQUIRED

    # auth_required -> working
    task.transition_to(TaskState.WORKING, "Human approved")
    assert task.state == TaskState.WORKING

    # working -> completed
    task.transition_to(TaskState.COMPLETED, "Done")
    assert task.state == TaskState.COMPLETED
    assert task.is_terminal()

    # completed -> working is invalid
    with pytest.raises(A2AInvalidStateTransitionError):
        task.transition_to(TaskState.WORKING)


@pytest.mark.asyncio
async def test_a2a_coordinator_and_specialist_agent() -> None:
    coordinator = A2ACoordinator()
    specialist = A2ASpecialistAgent(
        agent_id="agent.code.auditor",
        name="Auditor Agent",
        description="Static security analyzer",
        url="https://auditor.agents.internal/a2a",
    )

    skill = AgentSkill(
        id="scan_code",
        name="Scan Code",
        description="Performs AST scan",
        tags=["ast", "security"],
        examples=["Scan repo"],
    )

    def scan_handler(t: A2ATask) -> dict:
        t.add_artifact("report_01", "application/json", "uri://artifacts/report_01.json")
        return {"vulns": 0, "status": "CLEAN"}

    specialist.register_skill(skill, scan_handler, allowed_tools=["ast_parse"])
    coordinator.register_agent(specialist)

    # Discovery verification
    discovered = coordinator.find_agent_for_skill("scan_code")
    assert discovered is not None
    assert discovered.agent_id == "agent.code.auditor"

    card = coordinator.get_agent_card("agent.code.auditor")
    assert card is not None
    assert card.name == "Auditor Agent"

    # Task creation & dispatch
    task = coordinator.create_task("coordinator", "scan_code", {"path": "src/"})
    assert task.state == TaskState.SUBMITTED

    dispatched = await coordinator.dispatch_task(task)
    assert dispatched.state == TaskState.COMPLETED
    assert dispatched.output_payload == {"vulns": 0, "status": "CLEAN"}
    assert len(dispatched.artifacts) == 1
    assert dispatched.artifacts[0].id == "report_01"
