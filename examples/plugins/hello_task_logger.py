"""
Saleha Example Plugin: Task Logger Hook

This demonstrates how to use the Saleha plugin system -- define any
module-level function named `on_*`, and place the file in
`~/.saleha/plugins/` (or `.saleha/plugins/`). The plugin loader will automatically
discover and register it.

Available events:
  - on_task_start(goal=..., **kw)
  - on_code_generated(code=..., **kw)
  - on_test_complete(result=..., **kw)

This plugin appends each task start timestamp to ~/.saleha/plugin_task_log.jsonl.
"""

import os
import time

PLUGIN_NAME = "task-logger"


def on_task_start(goal="", **kwargs):
    log_path = os.path.join(os.path.expanduser("~"), ".saleha", "plugin_task_log.jsonl")
    try:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f'{{"ts": {time.time():.3f}, "goal": {goal!r}}}\n')
        return f"logged: {goal[:60]}"
    except OSError:
        return None
