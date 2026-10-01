"""
The studio's working endpoints: use an agent, and fix a repository's failing tests.

Kept out of web_server.py so each piece can be tested on its own:

  agents_payload()          what GET /api/agents returns -- the real roster
  run_agent(id, task)       POST /api/agents/run -- one agent answers, checked by program
  fix_jobs.start(...)       POST /api/fix -- `saleha fix` on a repo, in the background
  fix_jobs.get(job_id)      GET /api/fix/<id> -- its progress so far, then its result

A fix can take minutes, so it runs in a thread and the page polls; every
event fix_repo reports is kept, in order, for the page to show as it comes.
"""

from __future__ import annotations

import os
import threading
import time
import uuid
from typing import Any, Dict, List, Optional


def _summary(profile: Any) -> str:
    """The first sentence of a profile's instructions, for a one-line description."""
    text = " ".join((getattr(profile, "system_prompt", "") or "").split())
    if not text:
        goals = getattr(profile, "goals", None) or []
        return goals[0] if goals else ""
    end = text.find(". ")
    return text[: end + 1] if 0 < end < 240 else text[:240]


def agents_payload() -> List[Dict[str, Any]]:
    """Every agent profile the registry has, as the studio shows it."""
    from saleha.core.platform.agent_profile_loader import profile_registry

    out = []
    for p in profile_registry.list_profiles():
        goals = list(getattr(p, "goals", None) or [])
        out.append({
            "id": p.id,
            "name": p.name,
            "summary": _summary(p),
            "goals": goals[:4],
            "tools": list(getattr(p, "allowed_tools", None) or []),
            # Older clients read these two names.
            "persona": p.name,
            "specialties": goals[:3],
        })
    return sorted(out, key=lambda a: a["name"].lower())


def run_agent(agent_id: str, task: str, model: str = "auto") -> Dict[str, Any]:
    """One answer from one agent, with the program checks run on it.

    Raises LookupError for an unknown agent and ValueError for an empty task.
    """
    from dataclasses import asdict

    from saleha.core.platform.agent_profile_loader import ProfileAgent, profile_registry

    if not (task or "").strip():
        raise ValueError("task is empty")
    profile = profile_registry.get(agent_id)
    if profile is None:
        raise LookupError(f"no agent named {agent_id!r}")
    started = time.time()
    work = ProfileAgent(profile, model=model or "auto").work(task.strip())
    result = asdict(work)
    result["agent"] = {"id": profile.id, "name": profile.name}
    result["seconds"] = round(time.time() - started, 1)
    _remember(f"{profile.name}: {task.strip()}", work.model_used or model, work.success, work.content, work.error)
    return result


def _remember(goal: str, model: str, success: bool, code: str = "", error: str = "") -> None:
    """Put a studio run in the task history the History view and /api/admin read."""
    try:
        from saleha.core.memory.task_history import TaskHistory
        TaskHistory().log(goal=goal[:300], model=model or "", success=success, attempts=1,
                          code=code or "", error=error or None)
    except Exception:
        pass  # history is a record of the run, never a reason for it to fail


class FixJobs:
    """`saleha fix` runs started from the studio, one thread each, newest kept."""

    MAX_JOBS = 20

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[str, Dict[str, Any]] = {}

    def start(self, repo: str, model: Optional[str] = None, use_model: bool = True,
              harden: bool = False) -> str:
        """Start a fix of `repo` and return its job id. Raises ValueError for a bad path."""
        repo = os.path.abspath(os.path.expanduser((repo or "").strip()))
        if not repo or not os.path.isdir(repo):
            raise ValueError(f"not a folder on this machine: {repo}")
        job_id = uuid.uuid4().hex[:12]
        job = {"id": job_id, "repo": repo, "status": "running", "events": [], "result": None,
               "error": "", "started": time.time(), "finished": None,
               "options": {"model": model or "", "use_model": use_model, "harden": harden}}
        with self._lock:
            self._jobs[job_id] = job
            while len(self._jobs) > self.MAX_JOBS:
                del self._jobs[next(iter(self._jobs))]
        threading.Thread(target=self._run, args=(job, model, use_model, harden), daemon=True).start()
        return job_id

    def _run(self, job: Dict[str, Any], model: Optional[str], use_model: bool, harden: bool) -> None:
        from saleha.core.loop import fix_flow

        def on_event(ev: Dict[str, Any]) -> None:
            with self._lock:
                job["events"].append({"t": round(time.time() - job["started"], 1),
                                      "stage": str(ev.get("stage", "")),
                                      "message": str(ev.get("message") or ev.get("observation") or "")[:500]})
        try:
            res = fix_flow.fix_repo(job["repo"], model=model or None, use_model=use_model,
                                    harden_tests=harden, on_event=on_event)
            with self._lock:
                job["result"] = res.to_dict()
                job["status"] = "done"
            _remember(f"Fix tests in {os.path.basename(job['repo']) or job['repo']} -- {res.verdict}", res.model,
                      res.verdict in (fix_flow.FIXED, fix_flow.ALREADY_PASSING), res.diff,
                      "" if res.ok else res.reason)
        except Exception as exc:  # reported to the page, never swallowed
            with self._lock:
                job["error"] = f"{type(exc).__name__}: {exc}"
                job["status"] = "error"
        finally:
            with self._lock:
                job["finished"] = time.time()

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            snapshot = dict(job)
            snapshot["events"] = list(job["events"])
        end = snapshot["finished"] or time.time()
        snapshot["seconds"] = round(end - snapshot["started"], 1)
        return snapshot


fix_jobs = FixJobs()
