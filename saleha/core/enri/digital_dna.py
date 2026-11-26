"""Executable Architecture Genome D = (M, T, P, K, R, V) for ENRI Core v0.1.

Supports deterministic content-addressed genomes, reversible mutations,
and rollback checkpoints without touching production state on failure.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class ENRIGenome:
    """Content-addressed architecture genome D = (M, T, P, K, R, V)."""

    modules: Tuple[str, ...]
    connections: Tuple[Tuple[str, str], ...]
    parameters: Dict[str, Any] = field(default_factory=dict)
    capabilities: Tuple[str, ...] = ()
    resource_limits: Dict[str, float] = field(default_factory=dict)
    parent_hash: str = ""
    version_hash: str = ""

    def __post_init__(self) -> None:
        if not self.modules:
            raise ValueError("ENRIGenome requires at least one module")
        if not self.version_hash:
            payload = {
                "modules": list(self.modules),
                "connections": [list(c) for c in self.connections],
                "parameters": self.parameters,
                "capabilities": list(self.capabilities),
                "resource_limits": self.resource_limits,
                "parent_hash": self.parent_hash,
            }
            digest = hashlib.sha256(
                json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
            ).hexdigest()[:16]
            object.__setattr__(self, "version_hash", digest)


class ENRIDNAManager:
    """Manages active ENRI genome lineage with reversible mutation and rollback."""

    def __init__(self, initial_genome: ENRIGenome) -> None:
        self._lineage: list[ENRIGenome] = [initial_genome]

    @property
    def active(self) -> ENRIGenome:
        """Return the currently active genome."""
        return self._lineage[-1]

    @property
    def lineage(self) -> Tuple[ENRIGenome, ...]:
        """Return the full active lineage from genesis to current."""
        return tuple(self._lineage)

    def propose_parameter_mutation(
        self,
        param_key: str,
        new_value: Any,
        extra_module: str | None = None,
    ) -> ENRIGenome:
        """Create a candidate genome without activating it."""
        cur = self.active
        params = dict(cur.parameters)
        params[param_key] = new_value
        modules = cur.modules
        if extra_module and extra_module not in modules:
            modules = modules + (extra_module,)
        return ENRIGenome(
            modules=modules,
            connections=cur.connections,
            parameters=params,
            capabilities=cur.capabilities,
            resource_limits=dict(cur.resource_limits),
            parent_hash=cur.version_hash,
        )

    def commit(self, candidate: ENRIGenome) -> None:
        """Promote a verified candidate genome onto the active lineage."""
        if candidate.parent_hash != self.active.version_hash:
            raise ValueError("Candidate parent_hash does not match active genome")
        self._lineage.append(candidate)

    def rollback(self) -> ENRIGenome:
        """Revert to the previous genome in the lineage."""
        if len(self._lineage) <= 1:
            raise RuntimeError("Cannot rollback past the genesis genome")
        self._lineage.pop()
        return self.active
