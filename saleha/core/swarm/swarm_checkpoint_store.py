"""
Saleha Core: Swarm State Checkpoint Store & Session Resume Engine

Persists multi-agent DAG execution states to disk (WAL JSON / SQLite) to enable
instant session resumption without re-running finished stages ($0 token waste).

Writes are merge-on-save, not blind overwrite: ``state_payload`` resolves per
key through the LWW CRDT engine in ``saleha.core.swarm.crdt_state`` with
timestamps persisted alongside the values, and ``completed_stages`` unions by
``stage_id``. Two writers that each update part of the state no longer erase
each other's keys, and the converged file does not depend on the order the
writers ran. Scalar fields (goal, status, ...) stay whole-field
last-writer-wins. This narrows lost updates for read-modify-write sequences;
it is not a cross-process file lock.
"""

from __future__ import annotations

import contextlib
import itertools
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Tuple

from saleha.core.swarm.crdt_state import CRDTStateStore, MonotonicTimestamp

# Per-process sequence for timestamp ties inside the same wall-clock ns.
_LWW_SEQUENCE = itertools.count()


@dataclass
class SwarmCheckpoint:
    execution_id: str
    goal: str
    role_sequence: list[str]
    completed_stages: list[dict[str, Any]] = field(default_factory=list)
    state_payload: dict[str, Any] = field(default_factory=dict)
    # LWW timestamp per state_payload key, as [wall_clock_ns, sequence].
    # Written by the store at save time and read back on load: a key whose
    # caller stamp equals the disk stamp is re-stamped as a fresh write, an
    # explicitly older stamp loses to what is on disk.
    state_versions: dict[str, list[int]] = field(default_factory=dict)
    status: str = "in_progress"  # "in_progress", "completed", "failed"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


def _to_crdt(payload: Dict[str, Any],
             versions: Dict[str, List[int]]) -> CRDTStateStore:
    """Project a JSON payload into an LWW register store.

    Keys with no persisted version get timestamp (0, 0): legacy files then
    lose to any fresh write, which preserves the old overwrite behaviour for
    them instead of letting stale bytes beat the caller.
    """
    store = CRDTStateStore()
    for key, value in payload.items():
        wall_ns, seq = 0, 0
        raw = versions.get(key)
        if isinstance(raw, (list, tuple)) and len(raw) == 2:
            wall_ns, seq = int(raw[0]), int(raw[1])
        store.mutate(
            key.encode("utf-8"),
            json.dumps(value).encode("utf-8"),
            MonotonicTimestamp(wall_ns, seq),
        )
    return store


def _from_crdt(store: CRDTStateStore) -> Tuple[Dict[str, Any], Dict[str, List[int]]]:
    """Convert a merged register store back into payload + version map."""
    payload: Dict[str, Any] = {}
    versions: Dict[str, List[int]] = {}
    for key_bytes, reg in store.snapshot().items():
        key = key_bytes.decode("utf-8")
        payload[key] = json.loads(reg.value.decode("utf-8"))
        versions[key] = [reg.timestamp.wall_clock_ns, reg.timestamp.sequence]
    return payload, versions


def _merge_stages(existing: List[Dict[str, Any]],
                  incoming: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Union stage records by stage_id; an incoming record for a known id
    replaces the stored one (last writer wins), new ids append."""
    merged = list(existing)
    index: Dict[str, int] = {}
    for pos, stage in enumerate(merged):
        if isinstance(stage, dict) and stage.get("stage_id"):
            index.setdefault(str(stage["stage_id"]), pos)
    for stage in incoming:
        stage_id = str(stage["stage_id"]) if (isinstance(stage, dict)
                                              and stage.get("stage_id")) else None
        if stage_id is None:
            merged.append(stage)
        elif stage_id in index:
            merged[index[stage_id]] = stage
        else:
            index[stage_id] = len(merged)
            merged.append(stage)
    return merged


@contextlib.contextmanager
def _tmp_write_guard(tmp_path: str, file_path: str) -> Iterator[None]:
    """Atomic tmp-then-replace write; on failure remove the partial tmp and
    re-raise. Errors are not suppressed -- a save that did not happen must
    not look like one that did."""
    try:
        yield
    except Exception:
        with contextlib.suppress(OSError):
            os.remove(tmp_path)
        raise


class SwarmCheckpointStore:
    """Persistent Storage for Swarm Execution Checkpoints."""

    def __init__(self, storage_dir: Optional[str] = None):
        self.storage_dir = storage_dir or os.path.join(".saleha", "checkpoints")

    def _ensure_storage(self) -> None:
        """Creates the checkpoint directory. Called before a write, never on
        construction: the module-level singleton below is built at import
        time, so doing this in __init__ made merely importing this module
        create `.saleha/checkpoints/` in the caller's current directory --
        in any repository the user happened to be standing in."""
        os.makedirs(self.storage_dir, exist_ok=True)

    def _get_path(self, execution_id: str) -> str:
        return os.path.join(self.storage_dir, f"checkpoint_{execution_id}.json")

    def save_checkpoint(self, checkpoint: SwarmCheckpoint) -> None:
        """Persist a checkpoint, merging with whatever is on disk.

        ``state_payload`` merges per key through the LWW CRDT and
        ``completed_stages`` unions by stage_id, so two writers that each
        update part of the state no longer erase each other's keys; scalar
        fields take the incoming values. Per incoming key the stamp rule is:

        - no caller stamp, or a caller stamp identical to what is on disk
          (re-saving the same object, or editing a loaded checkpoint in
          place) -> stamped now: this save is a fresh write event;
        - caller stamp strictly older than disk -> honoured, and loses: a
          stale copy must not clobber a newer write;
        - caller stamp strictly newer -> honoured (an already-ordered
          externally merged write).

        The re-stamp rule matters: without it a second save of the same
        object compared equal stamps, the incumbent won, and only the first
        save's payload ever reached disk.

        A payload value that is not JSON-serialisable, or an IO failure,
        raises: both used to be swallowed by blanket exception suppression,
        so a caller saw a "saved" run that never hit disk.
        """
        checkpoint.updated_at = time.time()
        existing = self.get_checkpoint(checkpoint.execution_id)

        incoming_payload = dict(checkpoint.state_payload)
        incoming_versions = dict(checkpoint.state_versions)
        disk_versions = existing.state_versions if existing is not None else {}
        now_ns: Optional[int] = None
        for key in incoming_payload:
            caller_stamp = incoming_versions.get(key)
            disk_stamp = disk_versions.get(key)
            if caller_stamp is None or caller_stamp == disk_stamp:
                if now_ns is None:
                    now_ns = time.time_ns()
                incoming_versions[key] = [now_ns, next(_LWW_SEQUENCE)]

        if existing is not None:
            merged_store = _to_crdt(existing.state_payload, disk_versions)
            merged_store.merge(_to_crdt(incoming_payload, incoming_versions))
            state_payload, state_versions = _from_crdt(merged_store)
            completed_stages = _merge_stages(existing.completed_stages,
                                             checkpoint.completed_stages)
        else:
            state_payload = incoming_payload
            state_versions = incoming_versions
            completed_stages = list(checkpoint.completed_stages)

        # Fail loudly if the payload cannot be encoded at all.
        json.dumps(state_payload)

        self._ensure_storage()
        file_path = self._get_path(checkpoint.execution_id)
        tmp_path = f"{file_path}.tmp"
        data = {
            "execution_id": checkpoint.execution_id,
            "goal": checkpoint.goal,
            "role_sequence": checkpoint.role_sequence,
            "completed_stages": completed_stages,
            "state_payload": state_payload,
            "state_versions": state_versions,
            "status": checkpoint.status,
            "created_at": checkpoint.created_at,
            "updated_at": checkpoint.updated_at,
        }
        with _tmp_write_guard(tmp_path, file_path):
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp_path, file_path)
        # Reflect what is now on disk so the caller's object matches storage.
        checkpoint.state_payload = state_payload
        checkpoint.state_versions = state_versions
        checkpoint.completed_stages = completed_stages

    def get_checkpoint(self, execution_id: str) -> Optional[SwarmCheckpoint]:
        file_path = self._get_path(execution_id)
        if not os.path.isfile(file_path):
            return None
        with contextlib.suppress(Exception), open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return SwarmCheckpoint(
                execution_id=data.get("execution_id", ""),
                goal=data.get("goal", ""),
                role_sequence=data.get("role_sequence", []),
                completed_stages=data.get("completed_stages", []),
                state_payload=data.get("state_payload", {}),
                state_versions=data.get("state_versions", {}),
                status=data.get("status", "in_progress"),
                created_at=data.get("created_at", time.time()),
                updated_at=data.get("updated_at", time.time()),
            )
        return None

    def list_checkpoints(self, status: Optional[str] = None) -> list[SwarmCheckpoint]:
        results: list[SwarmCheckpoint] = []
        if not os.path.isdir(self.storage_dir):
            return results
        for fname in os.listdir(self.storage_dir):
            if fname.startswith("checkpoint_") and fname.endswith(".json"):
                exec_id = fname[len("checkpoint_"):-len(".json")]
                cp = self.get_checkpoint(exec_id)
                if cp and (status is None or cp.status == status):
                    results.append(cp)
        results.sort(key=lambda x: x.updated_at, reverse=True)
        return results

    def delete_checkpoint(self, execution_id: str) -> bool:
        file_path = self._get_path(execution_id)
        if os.path.isfile(file_path):
            with contextlib.suppress(OSError):
                os.remove(file_path)
                return True
        return False


class _LazyCheckpointStore:
    """Defers construction until the singleton is actually used, so importing
    this module does not bind a storage path relative to the importer's cwd."""

    __slots__ = ("_impl",)

    def __init__(self) -> None:
        self._impl: Optional[SwarmCheckpointStore] = None

    def _get(self) -> SwarmCheckpointStore:
        if self._impl is None:
            self._impl = SwarmCheckpointStore()
        return self._impl

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get(), name)


# Global Singleton Instance
checkpoint_store = _LazyCheckpointStore()
