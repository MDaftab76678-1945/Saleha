"""A2A Router and Specialist Agent Runtime conforming to Google A2A Protocol v1.0.

Provides discovery via AgentCards, task delegation, and execution coordination.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Callable, Dict, List, Optional

from saleha.core.a2a.agent_card import AgentCard, AgentSkill
from saleha.core.a2a.task_lifecycle import A2ATask, TaskState


class A2ASpecialistAgent:
    """Specialist agent exposing an A2A AgentCard and executing tasks."""

    def __init__(
        self,
        agent_id: str,
        name: str,
        description: str,
        url: str,
        version: str = "1.0.0",
    ) -> None:
        self.agent_id = agent_id
        self.name = name
        self.description = description
        self.url = url
        self.version = version
        self._skills: Dict[str, AgentSkill] = {}
        self._handlers: Dict[str, Callable[[A2ATask], Any]] = {}
        self._allowed_tools: Dict[str, List[str]] = {}

    def register_skill(
        self,
        skill: AgentSkill,
        handler: Callable[[A2ATask], Any],
        allowed_tools: Optional[List[str]] = None,
    ) -> None:
        self._skills[skill.id] = skill
        self._handlers[skill.id] = handler
        self._allowed_tools[skill.id] = list(allowed_tools or [])

    def get_agent_card(self) -> AgentCard:
        return AgentCard(
            name=self.name,
            description=self.description,
            url=self.url,
            version=self.version,
            skills=list(self._skills.values()),
        )

    def get_skill_tools(self, skill_id: str) -> List[str]:
        return self._allowed_tools.get(skill_id, [])

    async def execute_task(self, task: A2ATask) -> A2ATask:
        if task.skill_id not in self._handlers:
            task.transition_to(TaskState.FAILED, f"Skill '{task.skill_id}' not supported")
            task.error_message = f"Skill '{task.skill_id}' not supported"
            return task

        handler = self._handlers[task.skill_id]
        task.transition_to(TaskState.WORKING, "Executing skill handler")
        try:
            result = handler(task)
            if hasattr(result, "__await__"):
                result = await result
            task.output_payload = result if isinstance(result, dict) else {"result": result}
            task.transition_to(TaskState.COMPLETED, "Skill handler completed")
            return task
        except Exception as exc:
            task.error_message = str(exc)
            # Do not transition if already in terminal or auth_required state
            if not task.is_terminal() and task.state != TaskState.AUTH_REQUIRED:
                task.transition_to(TaskState.FAILED, f"Execution error: {exc}")
            raise


class A2ACoordinator:
    """Coordinates agent discovery, task routing, and A2A multi-agent lifecycles."""

    def __init__(self) -> None:
        self._agents: Dict[str, A2ASpecialistAgent] = {}
        self._cards: Dict[str, AgentCard] = {}
        self._tasks: Dict[str, A2ATask] = {}

    def register_agent(self, agent: A2ASpecialistAgent) -> AgentCard:
        card = agent.get_agent_card()
        self._agents[agent.agent_id] = agent
        self._cards[agent.agent_id] = card
        return card

    def get_agent(self, agent_id: str) -> Optional[A2ASpecialistAgent]:
        return self._agents.get(agent_id)

    def get_agent_card(self, agent_id: str) -> Optional[AgentCard]:
        return self._cards.get(agent_id)

    def list_agent_cards(self) -> List[AgentCard]:
        return list(self._cards.values())

    def find_agent_for_skill(self, skill_id: str) -> Optional[A2ASpecialistAgent]:
        for agent_id, card in self._cards.items():
            for skill in card.skills:
                if skill.id == skill_id:
                    return self._agents[agent_id]
        return None

    def create_task(
        self,
        initiator_id: str,
        skill_id: str,
        payload: Dict[str, Any],
        task_id: Optional[str] = None,
    ) -> A2ATask:
        agent = self.find_agent_for_skill(skill_id)
        url = agent.url if agent else ""
        tid = task_id or f"task_{uuid.uuid4().hex[:10]}"
        task = A2ATask(
            task_id=tid,
            initiator_agent_id=initiator_id,
            assigned_agent_url=url,
            skill_id=skill_id,
            input_payload=payload,
        )
        self._tasks[tid] = task
        return task

    def get_task(self, task_id: str) -> Optional[A2ATask]:
        return self._tasks.get(task_id)

    async def dispatch_task(self, task: A2ATask) -> A2ATask:
        agent = self.find_agent_for_skill(task.skill_id)
        if not agent:
            task.transition_to(TaskState.FAILED, f"No agent found for skill '{task.skill_id}'")
            task.error_message = f"No agent found for skill '{task.skill_id}'"
            return task
        return await agent.execute_task(task)
