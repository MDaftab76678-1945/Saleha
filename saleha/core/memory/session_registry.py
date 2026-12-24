"""Named multi-session store (session store v2).

The legacy store kept exactly one checkpoint in ``~/.saleha/session.json``.
That is enough for a single crashed ``saleha run`` but cannot back multiple
chats, background tasks, or resuming an arbitrary earlier session.

Layout::

    <base_dir>/
        sessions/
            <session_id>.json      one SessionState per named session
        legacy_migrated.json       ids imported from the legacy checkpoint

A legacy ``session.json`` is copied (never deleted) into a named session the
first time it is seen. Every write is atomic; corrupt or missing session
files are reported as missing, never invented.
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from saleha.core.memory.session_store import SessionState
from saleha.core.platform.atomic_io import atomic_write_json, read_json

logger = logging.getLogger(__name__)

_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
_LEGACY_MARKER = "legacy_migrated.json"


def _safe_session_id(session_id: str) -> str:
    candidate = (session_id or "").strip()
    if _SESSION_ID_RE.match(candidate) and ".." not in candidate:
        return candidate
    raise ValueError(f"invalid session id: {session_id!r}")


def new_session_id() -> str:
    return f"s-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"


class SessionRegistry:
    """Named sessions stored as one JSON file each under ``sessions/``."""

    def __init__(self, base_dir: Optional[Union[str, Path]] = None) -> None:
        if base_dir is None:
            from saleha.core.platform.path_utils import get_saleha_home
            base_dir = get_saleha_home()
        self.base_dir = Path(base_dir)
        self.sessions_dir = self.base_dir / "sessions"

    def session_path(self, session_id: str) -> Path:
        return self.sessions_dir / f"{_safe_session_id(session_id)}.json"

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    def create(self, goal: str, **fields: Any) -> SessionState:
        goal_text = (goal or "").strip()
        if not goal_text:
            raise ValueError("session goal cannot be empty")
        defaults: Dict[str, Any] = {
            "session_id": new_session_id(),
            "goal": goal_text,
            "title": goal_text.splitlines()[0][:80],
            "status": "in_progress",
        }
        defaults.update({k: v for k, v in fields.items() if v is not None})
        if not defaults.get("title"):
            defaults["title"] = goal_text.splitlines()[0][:80]
        state = SessionState(**defaults)
        if not self.save(state):
            raise OSError(f"could not persist new session {state.session_id}")
        return state

    def save(self, state: SessionState) -> bool:
        if not state.session_id:
            state.session_id = new_session_id()
        if not state.title:
            state.title = (state.goal or "untitled").splitlines()[0][:80]
        state.updated_at = time.time()
        return atomic_write_json(self.session_path(state.session_id),
                                 asdict(state), log=logger)

    def get(self, session_id: str) -> Optional[SessionState]:
        try:
            path = self.session_path(session_id)
        except ValueError:
            return None
        data = read_json(path, log=logger)
        if not isinstance(data, dict):
            return None
        try:
            state = SessionState.from_dict(data)
        except (TypeError, ValueError):
            logger.warning("session file %s has invalid fields", path, exc_info=True)
            return None
        if not state.session_id:
            state.session_id = session_id
        return state

    def list(self) -> List[Dict[str, Any]]:
        """Summaries sorted newest-first; corrupt files are logged and skipped."""
        if not self.sessions_dir.is_dir():
            return []
        summaries: List[Dict[str, Any]] = []
        for path in sorted(self.sessions_dir.glob("*.json")):
            data = read_json(path, log=logger)
            if not isinstance(data, dict):
                continue
            try:
                state = SessionState.from_dict(data)
            except (TypeError, ValueError):
                logger.warning("skipping corrupt session %s", path)
                continue
            summaries.append({
                "session_id": state.session_id or path.stem,
                "title": state.title or (state.goal or "untitled").splitlines()[0][:80],
                "goal": state.goal,
                "status": state.status,
                "attempts": state.attempts,
                "updated_at": state.updated_at,
                "created_at": state.created_at,
            })
        summaries.sort(key=lambda item: item["updated_at"], reverse=True)
        return summaries

    def delete(self, session_id: str) -> bool:
        try:
            path = self.session_path(session_id)
        except ValueError:
            return False
        try:
            path.unlink()
            return True
        except FileNotFoundError:
            return False
        except OSError:
            logger.warning("could not delete session file %s", path, exc_info=True)
            return False

    def latest(self, status: Optional[str] = None) -> Optional[SessionState]:
        for summary in self.list():
            if status is not None and summary.get("status") != status:
                continue
            state = self.get(str(summary["session_id"]))
            if state is not None:
                return state
        return None

    # ------------------------------------------------------------------
    # Legacy migration
    # ------------------------------------------------------------------
    def migrate_legacy(self, legacy_path: Optional[Union[str, Path]] = None) -> Optional[str]:
        """Import the legacy single checkpoint once; never deletes it.

        Returns the created session id, or None when there was nothing new to
        import. The marker file keeps repeated calls idempotent.
        """
        if legacy_path is None:
            legacy_path = self.base_dir / "session.json"
        legacy_file = Path(legacy_path)
        if not legacy_file.is_file():
            return None
        marker_path = self.base_dir / _LEGACY_MARKER
        try:
            stamp = f"{legacy_file.stat().st_size}:{int(legacy_file.stat().st_mtime)}"
        except OSError:
            logger.warning("could not stat legacy session %s", legacy_file, exc_info=True)
            return None
        marker = read_json(marker_path, log=logger)
        if isinstance(marker, dict) and marker.get("source") == stamp:
            # Already imported this exact legacy checkpoint; the docstring
            # promises None when there is nothing new to import.
            return None
        data = read_json(legacy_file, log=logger)
        if not isinstance(data, dict):
            return None
        try:
            state = SessionState.from_dict(data)
        except (TypeError, ValueError):
            logger.warning("legacy session %s could not be parsed", legacy_file)
            return None
        if not state.goal.strip() and not state.current_code.strip():
            return None
        if not state.session_id:
            state.session_id = f"legacy-{uuid.uuid4().hex[:8]}"
        if not state.title:
            state.title = f"[legacy] {(state.goal or 'untitled').splitlines()[0][:72]}"
        if not self.save(state):
            return None
        atomic_write_json(marker_path,
                          {"source": stamp, "session_id": state.session_id},
                          log=logger)
        return state.session_id
