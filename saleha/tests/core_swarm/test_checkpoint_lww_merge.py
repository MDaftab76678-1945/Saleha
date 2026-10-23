"""Merge-on-save semantics of SwarmCheckpointStore (the CRDT wiring).

Pins the behaviour the LWW CRDT in ``saleha.core.swarm.crdt_state`` is
wired in for: two writers updating different parts of the same checkpoint
must converge instead of erasing each other, a stale write must lose, and a
save that did not hit disk must raise instead of looking like it did.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from saleha.core.swarm.swarm_checkpoint_store import (
    SwarmCheckpoint,
    SwarmCheckpointStore,
)


def _store(tmp_path: Path) -> SwarmCheckpointStore:
    return SwarmCheckpointStore(storage_dir=str(tmp_path / "cp"))


def test_partial_update_keeps_keys_the_second_writer_did_not_mention(
        tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.save_checkpoint(SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=["a"],
        state_payload={"x": 1, "y": 1}))
    store.save_checkpoint(SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=["a"],
        state_payload={"y": 2}))
    loaded = store.get_checkpoint("e1")
    assert loaded is not None
    assert loaded.state_payload == {"x": 1, "y": 2}


def test_stale_write_loses_to_the_value_already_on_disk(
        tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.save_checkpoint(SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=["a"],
        state_payload={"flag": True}))
    on_disk_versions = store.get_checkpoint("e1")
    assert on_disk_versions is not None
    new_stamp = on_disk_versions.state_versions["flag"]
    assert new_stamp[0] > 0

    stale = SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=["a"],
        state_payload={"flag": False},
        state_versions={"flag": [1, 0]})
    store.save_checkpoint(stale)
    loaded = store.get_checkpoint("e1")
    assert loaded is not None
    assert loaded.state_payload["flag"] is True
    # The caller's object is refreshed to what storage actually holds.
    assert stale.state_payload["flag"] is True


def test_same_object_saved_twice_writes_the_second_payload(
        tmp_path: Path) -> None:
    # The SwarmPipelineEngine pattern: one cp, payload rebuilt per stage,
    # saved again. The second save carries the save-time stamp the first
    # save just wrote; if equal stamps kept the incumbent, only the first
    # payload would ever reach disk.
    store = _store(tmp_path)
    cp = SwarmCheckpoint(execution_id="e1", goal="g", role_sequence=["a"],
                         state_payload={"k": 1})
    store.save_checkpoint(cp)
    first_stamp = store.get_checkpoint("e1").state_versions["k"]
    cp.state_payload = {"k": 2}
    store.save_checkpoint(cp)
    loaded = store.get_checkpoint("e1")
    assert loaded is not None
    assert loaded.state_payload["k"] == 2
    # The second save re-stamped the key, it did not keep the equal stamp.
    assert loaded.state_versions["k"] > first_stamp


def test_merge_is_order_independent_for_disjoint_keys(
        tmp_path: Path) -> None:
    def run(order: str) -> dict:
        store = _store(tmp_path / order)
        writes = {
            "a": {"alpha": "A"},
            "b": {"beta": "B"},
        }
        for writer in order:
            store.save_checkpoint(SwarmCheckpoint(
                execution_id="e1", goal="g", role_sequence=["x"],
                state_payload=writes[writer]))
        loaded = store.get_checkpoint("e1")
        assert loaded is not None
        return loaded.state_payload

    assert run("ab") == run("ba") == {"alpha": "A", "beta": "B"}


def test_completed_stages_union_by_stage_id_without_duplicates(
        tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.save_checkpoint(SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=["a"],
        completed_stages=[{"stage_id": "s1", "summary": "old"}]))
    store.save_checkpoint(SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=["a"],
        completed_stages=[{"stage_id": "s1", "summary": "new"},
                          {"stage_id": "s2", "summary": "second"}]))
    loaded = store.get_checkpoint("e1")
    assert loaded is not None
    assert [s["stage_id"] for s in loaded.completed_stages] == ["s1", "s2"]
    assert loaded.completed_stages[0]["summary"] == "new"


def test_legacy_file_without_versions_loses_to_a_fresh_write(
        tmp_path: Path) -> None:
    store = _store(tmp_path)
    os.makedirs(store.storage_dir, exist_ok=True)
    legacy = {"execution_id": "e1", "goal": "g", "role_sequence": [],
              "state_payload": {"k": "old"}, "status": "in_progress",
              "created_at": 1.0, "updated_at": 1.0}
    with open(store._get_path("e1"), "w", encoding="utf-8") as fh:
        json.dump(legacy, fh)

    store.save_checkpoint(SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=[],
        state_payload={"k": "new"}))
    loaded = store.get_checkpoint("e1")
    assert loaded is not None
    assert loaded.state_payload["k"] == "new"
    # The save stamps every incoming key, so future merges are ordered.
    assert loaded.state_versions["k"][0] > 0


def test_reload_modify_resave_keeps_all_keys(tmp_path: Path) -> None:
    # The resume_swarm pattern: load, change a scalar, save again.
    store = _store(tmp_path)
    store.save_checkpoint(SwarmCheckpoint(
        execution_id="e1", goal="g", role_sequence=["a"],
        state_payload={"tests_ran": True, "code_generated": True}))
    cp = store.get_checkpoint("e1")
    assert cp is not None
    cp.status = "completed"
    store.save_checkpoint(cp)
    loaded = store.get_checkpoint("e1")
    assert loaded is not None
    assert loaded.status == "completed"
    assert loaded.state_payload == {"tests_ran": True, "code_generated": True}


def test_unserialisable_payload_raises_instead_of_silently_not_saving(
        tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(TypeError):
        store.save_checkpoint(SwarmCheckpoint(
            execution_id="e1", goal="g", role_sequence=["a"],
            state_payload={"bad": object()}))
    assert store.get_checkpoint("e1") is None


def test_failed_replace_raises_and_leaves_no_tmp_file(tmp_path: Path) -> None:
    store = _store(tmp_path)
    os.makedirs(store.storage_dir, exist_ok=True)
    # A directory where the checkpoint file should go makes os.replace fail.
    os.makedirs(store._get_path("e1"), exist_ok=True)
    with pytest.raises(OSError):
        store.save_checkpoint(SwarmCheckpoint(
            execution_id="e1", goal="g", role_sequence=["a"]))
    assert not os.path.exists(store._get_path("e1") + ".tmp")
