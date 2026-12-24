"""Atomic JSON persistence with honest failure logging.

A crash while writing a session or background-task state must never leave a
half-written JSON file that reads as "no sessions" or, worse, as a completed
task. Writes go to a sibling temp file and ``os.replace`` swaps them in.
Failure is logged and reported as ``False``; it is never silently swallowed.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


def atomic_write_json(
    path: Path | str,
    payload: Any,
    *,
    log: Optional[logging.Logger] = None,
) -> bool:
    """Write JSON to ``path`` atomically. Returns False (and logs) on OSError."""
    target = Path(path)
    log = log or logger
    tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, target)
        return True
    except OSError:
        log.warning("could not write %s", target, exc_info=True)
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            log.warning("could not remove temp file %s", tmp, exc_info=True)
        return False


def read_json(path: Path | str, *, log: Optional[logging.Logger] = None) -> Any:
    """Read JSON, returning None on missing/corrupt files and logging corruption."""
    target = Path(path)
    log = log or logger
    if not target.is_file():
        return None
    try:
        with open(target, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError, ValueError):
        log.warning("could not read JSON from %s", target, exc_info=True)
        return None
