"""SwarmClusterNode: in-memory peer registry for the Saleha Swarm.

Honest scope: this module keeps a local registry of peer nodes and their
capabilities. It has no network transport and no execution backend -- it
cannot run a job on a peer or locally. `dispatch_job` is bookkeeping only
and reports NOT EXECUTED; peer `status`/`last_heartbeat` reflect the moment
of registration and are never refreshed by this module.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class ClusterPeer:
    """Represents a connected peer compute node in the Saleha Swarm."""
    node_id: str
    ip_address: str
    port: int
    cpu_cores: int
    ram_gb: float
    status: str  # active, idle, busy
    last_heartbeat: float = field(default_factory=time.time)


@dataclass
class DispatchedJobResult:
    """Represents the execution result of a dispatched distributed job."""
    job_id: str
    target_node_id: str
    task_type: str  # test_suite, slm_training, ast_verification
    success: bool
    execution_time_ms: float
    output: str


class SwarmClusterNode:
    """Local registry of cluster peers: register, inspect status, queue job records."""

    def __init__(self, node_id: Optional[str] = None):
        self.node_id = node_id or f"node-{uuid.uuid4().hex[:8]}"
        self.peers: Dict[str, ClusterPeer] = {
            self.node_id: ClusterPeer(
                node_id=self.node_id,
                ip_address="127.0.0.1",
                port=8765,
                cpu_cores=8,
                ram_gb=16.0,
                status="active",
            )
        }

    def register_peer(self, ip_address: str, port: int = 8765, cpu_cores: int = 8, ram_gb: float = 16.0) -> ClusterPeer:
        """Registers a new peer node to the cluster."""
        peer_id = f"node-{uuid.uuid4().hex[:8]}"
        peer = ClusterPeer(
            node_id=peer_id,
            ip_address=ip_address,
            port=port,
            cpu_cores=cpu_cores,
            ram_gb=ram_gb,
            status="active",
        )
        self.peers[peer_id] = peer
        return peer

    def dispatch_job(self, task_type: str, payload: str) -> DispatchedJobResult:
        """Records a job as queued; nothing is executed (no backend is wired).

        Returns `success=False` with a NOT EXECUTED output. The execution
        time is the real elapsed time of this bookkeeping call -- no synthetic
        offsets are added. Raises ValueError on empty task_type/payload so a
        malformed call fails loudly instead of producing a reassuring record.
        """
        if not task_type or not task_type.strip():
            raise ValueError("task_type must be a non-empty string")
        if not payload or not payload.strip():
            raise ValueError("payload must be a non-empty string")
        start = time.perf_counter()
        target_node = list(self.peers.values())[0]
        job_id = f"job-{uuid.uuid4().hex[:6]}"

        duration = (time.perf_counter() - start) * 1000

        return DispatchedJobResult(
            job_id=job_id,
            target_node_id=target_node.node_id,
            task_type=task_type,
            success=False,
            execution_time_ms=round(duration, 2),
            output=(
                f"[Cluster Node: {target_node.node_id}] NOT EXECUTED: job {job_id} "
                f"of type {task_type} was recorded in the local registry only. "
                "SwarmClusterNode has no execution backend, so no sandbox ran "
                "and the payload was not dispatched to any peer."
            ),
        )

    def get_cluster_status(self) -> Dict[str, Any]:
        """Returns statistics on active cluster nodes."""
        return {
            "local_node_id": self.node_id,
            "total_nodes": len(self.peers),
            "total_cluster_cores": sum(p.cpu_cores for p in self.peers.values()),
            "total_cluster_ram_gb": sum(p.ram_gb for p in self.peers.values()),
            "peers": [
                {
                    "node_id": p.node_id,
                    "ip": f"{p.ip_address}:{p.port}",
                    "cores": p.cpu_cores,
                    "ram": f"{p.ram_gb} GB",
                    "status": p.status,
                }
                for p in self.peers.values()
            ],
        }


swarm_cluster = SwarmClusterNode()
