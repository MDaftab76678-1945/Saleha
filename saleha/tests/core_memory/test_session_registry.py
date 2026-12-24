"""Session store v2: named sessions, atomic writes, legacy migration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from saleha.core.memory.session_registry import SessionRegistry, new_session_id
from saleha.core.memory.session_store import SessionState


def test_create_get_roundtrip_and_defaults(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    state = registry.create("fix the parser\nsecond line", model="m")

    assert state.session_id.startswith("s-")
    assert state.title == "fix the parser"
    assert state.status == "in_progress"
    assert state.created_at > 0
    loaded = registry.get(state.session_id)
    assert loaded is not None
    assert loaded.goal == "fix the parser\nsecond line"
    assert loaded.model == "m"
    assert loaded.session_id == state.session_id


def test_create_rejects_empty_goal(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    with pytest.raises(ValueError):
        registry.create("   ")


def test_list_sorted_newest_first_and_skips_corrupt(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    first = registry.create("first goal")
    second = registry.create("second goal")
    first.updated_at = 100.0
    registry.save(first)
    second.updated_at = 200.0
    registry.save(second)
    (registry.sessions_dir / "broken.json").write_text("{not json", encoding="utf-8")

    summaries = registry.list()
    assert [item["session_id"] for item in summaries] == [
        second.session_id, first.session_id]
    assert summaries[0]["title"] == "second goal"


def test_get_rejects_path_traversal_and_unknown(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    assert registry.get("../outside") is None
    assert registry.get("does-not-exist") is None
    assert registry.delete("../outside") is False


def test_delete_existing_and_missing(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    state = registry.create("delete me")
    assert registry.delete(state.session_id) is True
    assert registry.get(state.session_id) is None
    assert registry.delete(state.session_id) is False


def test_latest_filters_by_status(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    done = registry.create("done goal", status="completed")
    done.updated_at = 50.0
    registry.save(done)
    pending = registry.create("pending goal", status="in_progress")
    assert registry.latest() is not None
    assert registry.latest().session_id == pending.session_id
    assert registry.latest(status="completed").session_id == done.session_id


def test_save_is_atomic_and_leaves_no_temp_files(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    state = registry.create("atomic")
    for i in range(5):
        state.attempts = i + 1
        assert registry.save(state)
    files = [p.name for p in registry.sessions_dir.iterdir()]
    assert files == [f"{state.session_id}.json"]
    raw = json.loads((registry.sessions_dir / files[0]).read_text(encoding="utf-8"))
    assert raw["attempts"] == 5


def test_legacy_migration_is_idempotent_and_preserves_source(tmp_path: Path) -> None:
    legacy = tmp_path / "session.json"
    legacy.write_text(json.dumps({
        "goal": "interrupted task",
        "attempts": 2,
        "max_attempts": 3,
        "current_code": "value = 42",
        "status": "in_progress",
    }), encoding="utf-8")
    registry = SessionRegistry(tmp_path)

    created = registry.migrate_legacy()
    assert created is not None
    assert created.startswith("legacy-")
    migrated = registry.get(created)
    assert migrated is not None
    assert migrated.goal == "interrupted task"
    assert migrated.attempts == 2
    assert migrated.title.startswith("[legacy]")
    assert legacy.is_file()
    assert registry.migrate_legacy() is None


def test_legacy_migration_ignores_empty_or_missing(tmp_path: Path) -> None:
    registry = SessionRegistry(tmp_path)
    assert registry.migrate_legacy() is None
    (tmp_path / "session.json").write_text(
        json.dumps({"goal": "", "current_code": "", "status": "completed"}),
        encoding="utf-8")
    assert registry.migrate_legacy() is None


def test_session_state_from_dict_tolerates_legacy_shape() -> None:
    state = SessionState.from_dict({"goal": "old", "status": "failed"})
    assert state.goal == "old"
    assert state.status == "failed"
    assert state.session_id == ""
    assert state.created_at > 0


def test_new_session_id_is_safe_stem() -> None:
    value = new_session_id()
    assert value.startswith("s-")
    assert "/" not in value and "\\" not in value
