"""
Saleha Core: Emergent Swarm Behavior & Collusion Detector (EmergenceDetector)

Monitors multi-agent handoff graphs to detect:
1. Gini Inequality: unbalanced message volume across agents.
2. Circular Deadlocks: ping-pong loops (Agent A -> Agent B -> Agent A).
3. Auto-remediation hints when either fires.

## The wiring gap this module used to have

The detection logic below was always real -- the Gini coefficient is the
standard formula and the ping-pong check does look at the recorded graph. But
nothing in the repo ever called `record_message()`, so the module-level
singleton was permanently empty, and `saleha emergence-check` printed

    "Swarm communication is idle and healthy."

on every run, on every machine, no matter what the agents had just done. It was
reporting the health of an empty list. `ARCHITECTURE.md` flagged this on
2026-09-06 as "template in this wiring"; it stayed that way until 2026-09-07.

Two things were missing, and both are fixed:

**Nobody recorded.** `TeamOrchestrator.run_team_workflow` runs a real handoff
chain (PM -> Designer -> Coder -> Security -> QA) plus a Debugger/Executor
self-healing loop, which is exactly the graph this detector describes. Those
handoffs are now recorded as they happen.

**Nothing persisted.** Even with recording, `emergence-check` runs in a
separate process from the workflow it is asking about, so an in-memory
singleton would still be empty at the moment the question is asked. Events are
now appended to `~/.saleha/swarm_messages.jsonl` and the CLI reads that.

An empty history no longer claims health. It reports that there is nothing to
judge, which is a different statement -- see `EmergenceHealthReport.has_data`.
"""

from __future__ import annotations

import contextlib
import json
import os
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Optional

from saleha.core.platform.path_utils import get_saleha_home

DEFAULT_HISTORY_PATH = str(get_saleha_home() / "swarm_messages.jsonl")

# Cap on how many events a single evaluation reads back. A long-running
# project can append a lot; the health question is about recent dynamics.
MAX_REPLAY_EVENTS = 2000


@dataclass
class SwarmMessageEvent:
    """Represents a message sent between swarm agents."""
    sender_id: str
    recipient_id: str
    message_content: str
    step_index: int
    # Groups events from one workflow run, so a report can say whether a
    # deadlock happened in this run or is left over from an old one.
    run_id: str = ""

    def to_json(self) -> str:
        return json.dumps({
            "sender": self.sender_id,
            "recipient": self.recipient_id,
            # Only a short excerpt is persisted: the graph shape is what gets
            # analysed, and full agent output would put generated code and
            # prompts on disk for no analytical gain.
            "content": (self.message_content or "")[:200],
            "step": self.step_index,
            "run_id": self.run_id,
        })

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> SwarmMessageEvent:
        return cls(
            sender_id=str(d.get("sender", "")),
            recipient_id=str(d.get("recipient", "")),
            message_content=str(d.get("content", "")),
            step_index=int(d.get("step", 0) or 0),
            run_id=str(d.get("run_id", "")),
        )


@dataclass
class EmergenceHealthReport:
    """Consolidated health and safety evaluation of swarm communication dynamics."""
    is_healthy: bool
    total_messages: int
    gini_coefficient: float
    circular_deadlocks_detected: list[str] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)
    remediation_action: str = "none"
    summary: str = ""
    # False when there were no recorded messages at all. `is_healthy` is then
    # meaningless -- an empty graph has no dynamics to be healthy or unhealthy
    # about, and reporting it as healthy is what made this command useless.
    has_data: bool = True
    agent_count: int = 0
    run_count: int = 0
    gnn_patterns: list[dict[str, Any]] = field(default_factory=list)


class EmergenceDetector:
    """Monitors emergent properties and prevents rogue collusion in agent swarms."""

    def __init__(
        self,
        gini_threshold: float = 0.75,
        max_cycle_len: int = 4,
        history_path: Optional[str] = None,
        persist: bool = False,
        enable_gnn: bool = True,
    ) -> None:
        """
        `persist=True` appends every recorded message to `history_path` (default
        `~/.saleha/swarm_messages.jsonl`) so a later process can evaluate it.
        `enable_gnn=True` activates C++23 GraphSAGE layer and AVX SIMD Gini calculation.
        """
        self.gini_threshold = gini_threshold
        self.max_cycle_len = max_cycle_len
        self.message_history: list[SwarmMessageEvent] = []
        self.history_path = history_path or DEFAULT_HISTORY_PATH
        self.persist = persist
        self._lock = threading.Lock()
        self.enable_gnn = enable_gnn
        self._gnn_bridge: Optional[Any] = None
        if self.enable_gnn:
            try:
                from saleha.core.swarm.gnn_emergence_bridge import GNNEmergenceBridge
                self._gnn_bridge = GNNEmergenceBridge()
            except Exception:
                self._gnn_bridge = None

    def record_message(self, sender: str, recipient: str, content: str,
                       step: int, run_id: str = "") -> None:
        """Records an agent-to-agent interaction."""
        event = SwarmMessageEvent(sender, recipient, content, step, run_id)
        with self._lock:
            self.message_history.append(event)
            if self.persist:
                self._append(event)

    def _append(self, event: SwarmMessageEvent) -> None:
        """
        Append one event to the JSONL history.

        Recording is observability, never the job: a failure to write must not
        break the workflow being observed, so this swallows I/O errors rather
        than propagating them into an agent pipeline.
        """
        with contextlib.suppress(OSError):
            os.makedirs(os.path.dirname(self.history_path), exist_ok=True)
            with open(self.history_path, "a", encoding="utf-8") as fh:
                fh.write(event.to_json() + "\n")

    def load_history(self, limit: int = MAX_REPLAY_EVENTS) -> int:
        """
        Replace in-memory history with the last `limit` persisted events.

        Returns how many were loaded. A missing or unreadable file loads
        nothing and returns 0 -- the caller then reports "no data", which is
        honest, instead of "healthy", which is not.
        """
        try:
            with open(self.history_path, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
        except (OSError, ValueError):
            return 0

        events: list[SwarmMessageEvent] = []
        for line in lines[-limit:]:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(SwarmMessageEvent.from_dict(json.loads(line)))
            except (ValueError, TypeError, AttributeError):
                # A truncated final line (killed mid-write) must not sink the
                # whole history.
                continue
        with self._lock:
            self.message_history = events
        return len(events)

    def calculate_gini(self, counts: list[int]) -> float:
        """Calculates Gini coefficient across agent activity counts (0.0=equal, 1.0=monopoly)."""
        if not counts or sum(counts) == 0:
            return 0.0
        if self._gnn_bridge is not None:
            try:
                return self._gnn_bridge.calculate_gini([float(c) for c in counts])
            except Exception:
                pass
        sorted_counts = sorted(counts)
        n = len(sorted_counts)
        numer = sum((i + 1) * val for i, val in enumerate(sorted_counts))
        denom = n * sum(sorted_counts)
        gini = (2.0 * numer) / denom - (n + 1.0) / n
        return max(0.0, min(1.0, round(gini, 3)))

    def _analyze_gnn_topology(
        self, agent_activity: dict[str, int]
    ) -> tuple[list[str], list[dict[str, Any]]]:
        """Runs GraphSAGE analysis on agent interaction topology."""
        if self._gnn_bridge is None or len(self.message_history) <= 1:
            return [], []

        try:
            agent_names = list(agent_activity.keys())
            agent_map = {name: idx for idx, name in enumerate(agent_names)}
            tot = max(1, len(self.message_history))
            nodes = [
                (idx, [float(agent_activity[name]) / tot, 1.0] + [0.0] * 6)
                for name, idx in agent_map.items()
            ]
            edge_counts: dict[tuple[int, int], float] = defaultdict(float)
            for m in self.message_history:
                if m.sender_id in agent_map and m.recipient_id in agent_map:
                    u = agent_map[m.sender_id]
                    v = agent_map[m.recipient_id]
                    edge_counts[(u, v)] += 1.0
            edges = [(u, v, w) for (u, v), w in edge_counts.items()]
            if not nodes or not edges:
                return [], []

            gnn_patterns = self._gnn_bridge.analyze_graph(nodes, edges)
            gnn_anomalies: list[str] = []
            for pat in gnn_patterns:
                ptype = str(pat.get("type", ""))
                pconf = float(pat.get("confidence", 0.0) or 0.0)
                if ptype in ("CASCADE_FAILURE", "BEHAVIORAL_DIVERGENCE", "ANOMALOUS_SWARM") and pconf >= 0.7:
                    gnn_anomalies.append(f"GNN Detected {ptype} (confidence: {pconf:.2f})")
            return gnn_anomalies, gnn_patterns
        except Exception:
            return [], []

    def evaluate_swarm_health(self) -> EmergenceHealthReport:
        """Audits the recorded message graph for deadlocks, runaway token usage, and Gini skew."""
        if not self.message_history:
            return EmergenceHealthReport(
                is_healthy=False,
                has_data=False,
                total_messages=0,
                gini_coefficient=0.0,
                remediation_action="none",
                summary=(
                    "No swarm activity recorded, so there is nothing to judge. "
                    "Run a multi-agent workflow (`saleha team \"<goal>\"`) "
                    "first; handoffs are recorded as they happen."
                ),
            )

        agent_activity: dict[str, int] = defaultdict(int)
        for msg in self.message_history:
            agent_activity[msg.sender_id] += 1

        gini = self.calculate_gini(list(agent_activity.values()))

        # Check for circular ping-pong loops in recent history
        deadlocks: list[str] = []
        recent = self.message_history[-10:]
        for i in range(len(recent) - 2):
            m1 = recent[i]
            m2 = recent[i + 1]
            m3 = recent[i + 2]
            if (m1.sender_id == m2.recipient_id == m3.sender_id) and (m1.recipient_id == m2.sender_id == m3.recipient_id):
                deadlocks.append(f"Ping-Pong Deadlock between '{m1.sender_id}' and '{m1.recipient_id}'")

        anomalies: list[str] = []
        if gini > self.gini_threshold:
            anomalies.append(f"High communication inequality (Gini: {gini} > {self.gini_threshold})")
        if deadlocks:
            anomalies.extend(deadlocks)

        # GNN GraphSAGE Emergence Topology Analysis
        gnn_anomalies, gnn_patterns = self._analyze_gnn_topology(agent_activity)
        anomalies.extend(gnn_anomalies)

        is_healthy = len(anomalies) == 0
        remediation = "break_deadlock_and_yield_to_orchestrator" if not is_healthy else "none"

        runs = {m.run_id for m in self.message_history if m.run_id}
        summary = (
            f"Swarm Dynamics ({len(self.message_history)} messages across "
            f"{len(agent_activity)} agents"
            + (f", {len(runs)} run(s)" if runs else "") + "): "
            f"Gini={gini}, Deadlocks={len(deadlocks)} -> "
            f"{'HEALTHY' if is_healthy else 'ANOMALY DETECTED'}"
        )

        return EmergenceHealthReport(
            is_healthy=is_healthy,
            has_data=True,
            total_messages=len(self.message_history),
            gini_coefficient=gini,
            circular_deadlocks_detected=deadlocks,
            anomalies=anomalies,
            remediation_action=remediation,
            summary=summary,
            agent_count=len(agent_activity),
            run_count=len(runs),
            gnn_patterns=gnn_patterns,
        )

    def close(self) -> None:
        """Releases native GNN resources if held."""
        if self._gnn_bridge is not None:
            with contextlib.suppress(Exception):
                self._gnn_bridge.destroy()
            self._gnn_bridge = None

    def clear(self, wipe_persisted: bool = False) -> None:
        """
        Clear in-memory history. With `wipe_persisted`, also truncate the
        JSONL file -- kept opt-in so an ordinary reset cannot silently destroy
        the recorded history the CLI reads.
        """
        with self._lock:
            self.message_history.clear()
        if wipe_persisted:
            with contextlib.suppress(OSError):
                os.remove(self.history_path)


# The shared recorder used by orchestrators. Persistence is on: the process
# that records is not the process that later asks.
emergence_detector = EmergenceDetector(persist=True)
