"""Append-only JSONL audit trail for agent actions.

Every tool call made by an ``AgentLoop`` can be recorded here so that a run's
behavior can be reviewed after the fact. Writes are serialized with a lock and
failure to write is logged and reported via the return value, never silently
swallowed.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)


class AuditTrail:
    def __init__(self, path: Union[str, Path]) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def record(self, event_type: str, **fields: Any) -> bool:
        entry: Dict[str, Any] = {"ts": time.time(), "event": event_type}
        entry.update(fields)
        line = json.dumps(entry, ensure_ascii=True, default=str)
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
                return True
            except OSError:
                logger.warning("could not append audit event to %s", self.path,
                               exc_info=True)
                return False

    def read(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        if not self.path.is_file():
            return []
        entries: List[Dict[str, Any]] = []
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                for line_no, line in enumerate(fh, start=1):
                    stripped = line.strip()
                    if not stripped:
                        continue
                    try:
                        item = json.loads(stripped)
                    except json.JSONDecodeError:
                        logger.warning("audit trail %s line %d is not valid JSON",
                                       self.path, line_no)
                        continue
                    if isinstance(item, dict):
                        entries.append(item)
        except OSError:
            logger.warning("could not read audit trail %s", self.path, exc_info=True)
            return []
        if limit is not None and limit >= 0:
            return entries[-limit:] if limit else []
        return entries
