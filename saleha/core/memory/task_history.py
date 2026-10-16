"""
Saleha Core: Task History (New file)

Records every task run in full -- what the goal was, which model ran, whether it
succeeded, how many attempts it took, and what the final code was.

File format: JSONL (one line per task), so a corrupt file is less damaging --
if one line is bad, the rest of the history still reads.

Default location: ~/.saleha/history.jsonl

Usage:
    history = TaskHistory()
    history.log(goal="...", model="qwen2.5-coder:3b", success=True,
                attempts=1, code="...")
    recent = history.recent(5)          # last 5 tasks
    failed = history.failed_tasks()     # only the failures
"""

import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from saleha.core.platform.path_utils import get_saleha_home

DEFAULT_HISTORY_PATH = str(get_saleha_home() / "history.jsonl")


@dataclass
class TaskRecord:
    timestamp: str
    goal: str
    model: str
    success: bool
    attempts: int
    code: str
    error: Optional[str] = None
    extra: Optional[Dict[str, Any]] = None


class TaskHistory:
    def __init__(self, path: str = DEFAULT_HISTORY_PATH):
        self.path = path

    def log(
        self,
        goal: str,
        model: str,
        success: bool = True,
        attempts: int = 1,
        code: str = "",
        error: Optional[str] = None,
        **kwargs: Any,
    ):
        record = TaskRecord(
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            goal=goal,
            model=model,
            success=success,
            attempts=attempts,
            code=code,
            error=error,
            extra=kwargs if kwargs else None,
        )
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        # Append-only -- one task per line, so no read-modify-write race
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")

    def _read_all(self) -> List[TaskRecord]:
        if not os.path.exists(self.path):
            return []
        records = []
        with open(self.path, "r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    valid_keys = {"timestamp", "goal", "model", "success", "attempts", "code", "error", "extra"}
                    extra_data = {k: v for k, v in data.items() if k not in valid_keys}
                    base_data = {k: v for k, v in data.items() if k in valid_keys}
                    if extra_data:
                        base_data["extra"] = {**(base_data.get("extra") or {}), **extra_data}
                    records.append(TaskRecord(**base_data))
                except (json.JSONDecodeError, TypeError) as e:
                    # A single corrupt line should not break history parsing -- skip and warn.
                    # Output to stderr rather than stdout so that commands like `saleha history --json`
                    # do not have their JSON output corrupted (real bug:
                    # a pre-fix TaskRecord schema on a divergent branch had no
                    # `extra` field, so decoding an extra-field record raised
                    # TypeError here, and the warning text landed inside JSON stdout).
                    print(f"[TaskHistory] warning: skipping corrupt line {line_num}: {e}", file=sys.stderr)
        return records

    def recent(self, n: int = 10) -> List[TaskRecord]:
        if n <= 0:
            return []
        return self._read_all()[-n:]

    def failed_tasks(self) -> List[TaskRecord]:
        return [r for r in self._read_all() if not r.success]

    def all(self) -> List[TaskRecord]:
        return self._read_all()

    def summary(self, n: int = 10) -> str:
        records = self.recent(n)
        if not records:
            return "No task history yet."
        lines = [f"Last {len(records)} tasks:"]
        for r in records:
            status = "OK" if r.success else "FAIL"
            lines.append(
                f"  {status} [{r.timestamp}] ({r.model}, {r.attempts} attempt(s)): {r.goal[:60]}"
            )
        return "\n".join(lines)


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        demo_path = os.path.join(tmp, "history.jsonl")
        history = TaskHistory(path=demo_path)

        history.log(
            goal="Create a function to add two numbers",
            model="qwen2.5-coder:3b",
            success=True,
            attempts=1,
            code="def add(a, b): return a + b",
        )
        history.log(
            goal="Create a broken REST API",
            model="qwen3.5:4b",
            success=False,
            attempts=3,
            code="",
            error="SyntaxError on line 4",
        )

        print(history.summary())
        print(f"\nFailed tasks: {len(history.failed_tasks())}")

        # Prove persistence across a fresh instance
        history2 = TaskHistory(path=demo_path)
        print("\nReloaded from disk:")
        print(history2.summary())