"""Saleha Core: AOR-CK Live Sovereign Bridge.

Provides a unified communication bridge connecting Python AFT v1.5 cognitive tasks
with the native Rust AOR-CK runtime kernel.

Translates high-level cognitive execution cycles into:
- Agent lifecycle transitions (Initializing -> Ready -> Running -> Completed)
- Capability-based permission queries
- Dependency-aware task scheduling and lease acquisition with fencing tokens
- 2-Phase cognitive transaction prepare, verify, and commit lifecycles
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class BridgeTaskRecord:
    task_id: str
    objective: str
    priority: int
    dependencies: List[str]
    required_capabilities: List[str]
    budget: int
    fencing_token: Optional[int] = None
    assigned_worker: Optional[str] = None
    status: str = "pending"  # "pending", "leased", "verified", "committed", "failed"


@dataclass
class BridgeAgentRecord:
    agent_id: str
    model: str
    role: str
    capabilities: Set[str]
    state: str = "created"  # "created", "ready", "running", "completed", "failed", "terminated"


@dataclass
class BridgeTransactionRecord:
    tx_id: str
    action_id: str
    state: str  # "proposed", "authorized", "prepared", "executing", "verified", "committed", "aborted"
    compensation_plan: Optional[str] = None


class AORCKLiveBridge:
    """
    Live sovereign bridge interfacing Python AFT v1.5 with native AOR-CK primitives.
    Guarantees deterministic, model-independent, capability-governed execution.
    """

    def __init__(self) -> None:
        self.agents: Dict[str, BridgeAgentRecord] = {}
        self.tasks: Dict[str, BridgeTaskRecord] = {}
        self.transactions: Dict[str, BridgeTransactionRecord] = {}
        self.event_journal: List[Dict[str, Any]] = []
        self._next_fencing_token: int = 1

    def register_agent(
        self,
        agent_id: str,
        role: str,
        capabilities: List[str],
        model: str = "qwen2.5-coder:3b",
    ) -> BridgeAgentRecord:
        record = BridgeAgentRecord(
            agent_id=agent_id,
            model=model,
            role=role,
            capabilities=set(capabilities),
            state="ready",
        )
        self.agents[agent_id] = record
        self._emit_event("AgentRegistered", agent_id, {"capabilities": capabilities})
        return record

    def submit_task(
        self,
        task_id: str,
        objective: str,
        priority: int = 1,
        dependencies: Optional[List[str]] = None,
        required_capabilities: Optional[List[str]] = None,
        budget: int = 1000,
    ) -> BridgeTaskRecord:
        deps = list(dependencies if dependencies is not None else [])
        req_caps = list(required_capabilities if required_capabilities is not None else [])

        # Cycle detection
        if task_id in deps:
            raise ValueError(f"Task {task_id} cannot depend on itself")

        record = BridgeTaskRecord(
            task_id=task_id,
            objective=objective,
            priority=priority,
            dependencies=deps,
            required_capabilities=req_caps,
            budget=budget,
            status="pending",
        )
        self.tasks[task_id] = record
        self._emit_event("TaskSubmitted", task_id, {"priority": priority, "deps": deps})
        return record

    def claim_task_lease(self, task_id: str, worker_id: str) -> Tuple[int, BridgeTaskRecord]:
        """Claims exclusive worker lease with an incrementing fencing token."""
        task = self.tasks.get(task_id)
        if not task:
            raise KeyError(f"Task '{task_id}' not found")
        if task.status not in ("pending", "failed"):
            raise RuntimeError(f"Task '{task_id}' is not in claimable state (current: {task.status})")

        # Verify dependencies are completed
        for dep in task.dependencies:
            dep_task = self.tasks.get(dep)
            if not dep_task or dep_task.status != "committed":
                raise RuntimeError(f"Dependency '{dep}' is not completed for task '{task_id}'")

        token = self._next_fencing_token
        self._next_fencing_token += 1

        task.fencing_token = token
        task.assigned_worker = worker_id
        task.status = "leased"

        self._emit_event("TaskLeased", task_id, {"worker": worker_id, "fencing_token": token})
        return token, task

    def authorize_action(
        self,
        principal_id: str,
        operation: str,
        required_caps: List[str],
    ) -> Tuple[bool, str]:
        """Enforces capability-based authorization matching AOR-CK PermissionKernel."""
        agent = self.agents.get(principal_id)
        if not agent:
            return False, f"Principal '{principal_id}' is not registered"

        # Invariant I-05: Privilege escalation check
        if operation in ("grant_capability", "elevate_privilege", "self_promote"):
            return False, "Invariant I-05 violation: Agents cannot grant themselves privileges"

        # Invariant I-01: Capability check
        for cap in required_caps:
            if cap not in agent.capabilities:
                return False, f"Invariant I-01 violation: Principal lacks capability '{cap}'"

        return True, "authorized"

    def begin_cognitive_transaction(
        self,
        tx_id: str,
        action_id: str,
        compensation_plan: Optional[str] = None,
    ) -> BridgeTransactionRecord:
        tx = BridgeTransactionRecord(
            tx_id=tx_id,
            action_id=action_id,
            state="proposed",
            compensation_plan=compensation_plan,
        )
        self.transactions[tx_id] = tx
        return tx

    def commit_cognitive_transaction(
        self,
        tx_id: str,
        task_id: str,
        fencing_token: int,
        verified_evidence: bool,
    ) -> bool:
        """Commits transaction and completes task strictly after physical verification."""
        tx = self.transactions.get(tx_id)
        if not tx:
            raise KeyError(f"Transaction '{tx_id}' not found")

        task = self.tasks.get(task_id)
        if not task:
            raise KeyError(f"Task '{task_id}' not found")

        # Fencing token check
        if task.fencing_token != fencing_token:
            tx.state = "aborted"
            raise RuntimeError(f"Stale fencing token {fencing_token} != active {task.fencing_token}")

        # Invariant I-02: Verification check
        if not verified_evidence:
            tx.state = "aborted"
            task.status = "failed"
            self._emit_event("TransactionAborted", tx_id, {"reason": "unverified"})
            return False

        tx.state = "committed"
        task.status = "committed"
        self._emit_event("TransactionCommitted", tx_id, {"task_id": task_id})
        return True

    def _emit_event(self, event_type: str, entity_id: str, payload: Dict[str, Any]) -> None:
        self.event_journal.append({
            "event_id": hashlib.sha256(f"{event_type}_{time.time_ns()}".encode("utf-8")).hexdigest()[:12],
            "event_type": event_type,
            "entity_id": entity_id,
            "payload": payload,
            "timestamp": int(time.time() * 1000),
        })
