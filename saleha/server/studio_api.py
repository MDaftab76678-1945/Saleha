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

import json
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
            "source": getattr(p, "source", "builtin"),
            "editable": getattr(p, "source", "builtin") == "custom",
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
    if (model or "auto") == "auto" and (profile.llm_routing or {}).get("model"):
        model = str(profile.llm_routing["model"])  # the agent's own choice of model
    work = ProfileAgent(profile, model=model or "auto").work(task.strip())
    result = asdict(work)
    result["agent"] = {"id": profile.id, "name": profile.name}
    result["seconds"] = round(time.time() - started, 1)
    _remember(f"{profile.name}: {task.strip()}", work.model_used or model, work.success, work.content, work.error)
    return result


TOOL_PROTOCOL = """You can use tools. To use one, reply with ONLY this block and nothing else:
```tool_call
{"tool": "<tool name>", "arguments": {<arguments as JSON>}}
```
You will get the tool's result back. Use as many tools as you need, one per reply.
When you have what you need, write your final answer for the user with no tool_call block.
Never invent a tool result; if a tool fails, say so or try another way."""

MAX_TOOL_OUTPUT = 4000


def _tool_catalog(names: List[str]) -> str:
    from saleha.core.skills.tool_calling import global_tool_registry
    lines = []
    for name in names:
        tool = global_tool_registry.get(name)
        if tool is None:
            continue
        schema = tool.to_json_schema()["parameters"]
        lines.append(f"- {name}: {tool.description}\n  arguments: {json.dumps(schema.get('properties', {}))}"
                     f"{' required: ' + ', '.join(schema.get('required', [])) if schema.get('required') else ''}")
    return "\n".join(lines)


TOOL_SEARCH_LIMIT = 15


def available_tools_for(profile: Any, requested: Optional[List[str]], task: str = "") -> List[str]:
    """The tools an agent may use in this run: those asked for (or, if none were
    named, the agent's allowed tools plus every running MCP tool), that exist.

    Named tools are always kept whole. But an unnamed pool keeps growing --
    MCP servers, computer tools, custom tools -- and stuffing every definition
    into the prompt buries the model and burns context (the same wall OpenAI
    hit before adding Tool Search). Past the limit the pool is ranked by word
    overlap with the task and only the best fit go in.
    """
    from saleha.core.skills.tool_calling import global_tool_registry
    tools = {t.name: t for t in global_tool_registry.list_tools()}
    if requested:
        wanted = list(requested)
    else:
        wanted = list(getattr(profile, "allowed_tools", None) or []) + sorted(n for n in tools if n.startswith("mcp__"))
    seen: List[str] = []
    for n in wanted:
        if n in tools and n not in seen:
            seen.append(n)
    if not requested and len(seen) > TOOL_SEARCH_LIMIT and task.strip():
        words = {w.lower() for w in task.replace("_", " ").split() if len(w) > 2}

        def score(name: str) -> int:
            tool = tools[name]
            hay = f"{name} {tool.description}".lower().replace("_", " ")
            return sum(1 for w in words if w in hay)

        ranked = sorted(seen, key=lambda n: (-score(n), n))
        seen = sorted(ranked[:TOOL_SEARCH_LIMIT])
    return seen


def run_agent_with_tools(agent_id: str, task: str, model: str = "auto", tools: Optional[List[str]] = None,
                         max_steps: int = 6, agent_factory: Any = None) -> Dict[str, Any]:
    """An agent that can call tools (built-in, custom and MCP) while it works.

    Each step: the model either asks for one tool call (```tool_call {...}```),
    which is run for real and its result shown to the model, or gives its final
    answer. Every call and its real output is returned in `steps`. The final
    answer goes through the same program checks as a plain agent answer.
    """
    from saleha.agents import artifact_check as ac
    from saleha.core.platform.agent_profile_loader import ProfileAgent, profile_registry
    from saleha.core.skills.tool_calling import ToolCallingLoop, global_tool_registry

    if not (task or "").strip():
        raise ValueError("task is empty")
    profile = profile_registry.get(agent_id)
    if profile is None:
        raise LookupError(f"no agent named {agent_id!r}")
    if (model or "auto") == "auto" and (profile.llm_routing or {}).get("model"):
        model = str(profile.llm_routing["model"])
    allowed = available_tools_for(profile, tools, task)
    agent = (agent_factory or ProfileAgent)(profile, model=model or "auto")
    parser = ToolCallingLoop(global_tool_registry)
    started = time.time()
    steps: List[Dict[str, Any]] = []
    transcript = (
        f"{task.strip()}\n\n{TOOL_PROTOCOL}\n\nTools you can use:\n{_tool_catalog(allowed) or '(none)'}"
    )
    content, model_used, error = "", "", ""
    for _ in range(max(1, max_steps)):
        resp = agent.think(transcript)
        model_used = resp.model_used or model_used
        if not resp.success:
            error = resp.error_message or "the model gave no answer"
            break
        call = parser.parse_tool_call(resp.content or "")
        if call is None:
            content = resp.content or ""
            break
        step: Dict[str, Any] = {"tool": call.tool_name, "arguments": call.arguments}
        if call.tool_name not in allowed:
            step.update(ok=False, output=f"Tool '{call.tool_name}' is not available in this run. Available: {', '.join(allowed) or 'none'}.")
        else:
            res = global_tool_registry.execute(call.tool_name, **(call.arguments or {}))
            step.update(ok=res.success, output=(res.output if res.success else res.error)[:MAX_TOOL_OUTPUT])
        steps.append(step)
        transcript += (
            f"\n\nYou called {call.tool_name} with {json.dumps(call.arguments)}.\n"
            f"Result ({'ok' if step['ok'] else 'error'}):\n{step['output']}\n\nContinue."
        )
    else:
        error = f"Stopped after {max_steps} tool calls without a final answer."

    checks = ac.check_answer(content, no_placeholders=True) if content else []
    prose_only = len(checks) == 1 and checks[0].name == "answer has content" and checks[0].status == ac.PASS
    result = {
        "agent": {"id": profile.id, "name": profile.name},
        "content": content,
        "success": bool(content) and not error,
        "model_used": model_used,
        "checks": ac.as_dicts(checks),
        "verified": None if (not content or prose_only) else ac.verdict(checks),
        "repair_rounds": 0,
        "error": error,
        "steps": steps,
        "tools_offered": allowed,
        "seconds": round(time.time() - started, 1),
    }
    _remember(f"{profile.name} (with tools): {task.strip()}", model_used or model, result["success"], content, error)
    return result


EFFORT_STEPS = {"low": 2, "medium": 6, "high": 12}
APPROVAL_TIMEOUT = 300.0
# Cliff compaction: past this many chars of step history, older steps become
# one-line stubs (newest COMPACT_KEEP stay verbatim). Chars, not tokens: no
# tokenizer on the hot path, and chars bound tokens from above.
COMPACT_BUDGET = 12000
COMPACT_KEEP = 2


class AgentJobs:
    """Long agent runs as background jobs with live events.

    One streamed answer beats staring at a spinner: every token the model
    writes, every tool it calls and every approval it needs is an event the
    page shows as it happens. POST /api/agents/start runs one, GET
    /api/agents/stream?id= follows it, POST /api/agents/cancel stops it and
    POST /api/agents/approve answers a tool approval.

    Cancelling stops the run between steps. A model call already in flight
    (usually seconds) is left to finish; nothing new starts after it.
    """

    MAX_JOBS = 20

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._jobs: Dict[str, Dict[str, Any]] = {}

    def _emit(self, job: Dict[str, Any], type: str, **fields: Any) -> None:
        with self._cond:
            job["events"].append({"i": len(job["events"]),
                                  "t": round(time.time() - job["started"], 1),
                                  "type": type, **fields})
            self._cond.notify_all()

    def start(self, agent_id: str, task: str, model: str = "auto", tools: Optional[List[str]] = None,
              max_steps: Optional[int] = None, effort: str = "medium", require_approval: bool = False,
              goal: bool = False, computer: bool = False, plan: bool = False,
              agent_factory: Any = None) -> str:
        """Start a run in a thread and return its job id.

        Raises ValueError for an empty task, LookupError for an unknown agent.
        """
        from saleha.core.platform.agent_profile_loader import profile_registry

        if not (task or "").strip():
            raise ValueError("task is empty")
        if profile_registry.get(agent_id) is None:
            raise LookupError(f"no agent named {agent_id!r}")
        steps = EFFORT_STEPS.get((effort or "medium").lower(), EFFORT_STEPS["medium"])
        if goal:
            steps = max(steps, 12)
        if max_steps is not None:
            steps = max(1, min(int(max_steps), 12))
        job_id = uuid.uuid4().hex[:12]
        job = {"id": job_id, "agent_id": agent_id, "task": task.strip(), "status": "running",
               "events": [], "result": None, "error": "", "started": time.time(), "finished": None,
               "cancel_requested": False, "approval": None, "auto_approve": False,
               "options": {"model": model or "auto", "tools": tools, "max_steps": steps,
                           "effort": effort, "require_approval": require_approval, "goal": goal,
                           "computer": computer, "plan": plan}}
        with self._cond:
            self._jobs[job_id] = job
            while len(self._jobs) > self.MAX_JOBS:
                del self._jobs[next(iter(self._jobs))]
        threading.Thread(target=self._run, args=(job, agent_factory), daemon=True).start()
        return job_id

    def cancel(self, job_id: str) -> bool:
        """Ask a running (or approval-waiting) job to stop. True when it was alive."""
        with self._cond:
            job = self._jobs.get(job_id)
            if job is None or job["status"] not in ("running", "awaiting_approval"):
                return False
            job["cancel_requested"] = True
            self._cond.notify_all()
            return True

    def approve(self, job_id: str, approved: bool, for_all: bool = False) -> str:
        """Answer a pending tool approval. Returns the job's status afterwards."""
        with self._cond:
            job = self._jobs.get(job_id)
            if job is None:
                raise LookupError(f"no job '{job_id}'")
            job["approval"] = bool(approved)
            if approved and for_all:
                job["auto_approve"] = True
            self._cond.notify_all()
            return str(job["status"])

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            snapshot = dict(job)
            snapshot["events"] = list(job["events"])
            for key in ("approval",):
                snapshot.pop(key, None)
        end = snapshot["finished"] or time.time()
        snapshot["seconds"] = round(end - snapshot["started"], 1)
        return snapshot

    def wait_events(self, job_id: str, after: int, timeout: float = 25.0) -> Optional[List[Dict[str, Any]]]:
        """Events after index `after`, waiting up to `timeout` for new ones. None: no such job."""
        deadline = time.time() + max(1.0, timeout)
        with self._cond:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            while len(job["events"]) <= after and job["status"] in ("running", "awaiting_approval"):
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                self._cond.wait(timeout=remaining)
            return list(job["events"][after + 1:])

    # -- the run itself ------------------------------------------------------
    def _run(self, job: Dict[str, Any], agent_factory: Any) -> None:
        from saleha.agents import artifact_check as ac
        from saleha.core.platform.agent_profile_loader import ProfileAgent, profile_registry
        from saleha.core.skills.tool_calling import ToolCallingLoop, global_tool_registry

        opts = job["options"]
        try:
            profile = profile_registry.get(job["agent_id"])
            if profile is None:
                raise LookupError(f"no agent named {job['agent_id']!r}")
            model = opts["model"]
            if model == "auto" and (profile.llm_routing or {}).get("model"):
                model = str(profile.llm_routing["model"])
            allowed = available_tools_for(profile, opts["tools"], job["task"])
            if opts.get("computer"):
                from saleha.core.platform.computer import COMPUTER_TOOLS
                registered = {t.name for t in global_tool_registry.list_tools()}
                for name in COMPUTER_TOOLS:
                    if name in registered and name not in allowed:
                        allowed.append(name)
            agent = (agent_factory or ProfileAgent)(profile, model=model)
            parser = ToolCallingLoop(global_tool_registry)
            # No tools for this run: plain task, no tool protocol for small
            # models to misfire on (they invent tool calls for plain chat).
            head = (f"{job['task']}\n\n{TOOL_PROTOCOL}\n\nTools you can use:\n{_tool_catalog(allowed) or '(none)'}" if allowed
                    else job["task"])
            if opts["goal"]:
                head += "\n\nKeep going until the goal is done. Use tools instead of asking."
            content, thinking, model_used, error = "", "", "", ""
            steps: List[Dict[str, Any]] = []
            tools_offered = allowed
            compacted_chars = 0
            compacted_announced = 0

            def transcript() -> str:
                # Cliff compaction (research-backed, no extra model calls):
                # step outputs pile up fast (4k chars each). Past the budget
                # older steps become one-line stubs; the newest stay verbatim.
                # Stubs are never re-compacted: each cliff is built from the
                # live steps, so nothing drifts across rounds.
                nonlocal compacted_chars, compacted_announced
                blocks = [
                    (f"\n\nYou called {s['tool']} with {json.dumps(s['arguments'])}.\n"
                     f"Result ({'ok' if s['ok'] else 'error'}):\n{s['output']}\n\nContinue.")
                    for s in steps
                ]
                if sum(len(b) for b in blocks) > COMPACT_BUDGET and len(blocks) > COMPACT_KEEP:
                    keep = blocks[-COMPACT_KEEP:]
                    dropped = blocks[:-COMPACT_KEEP]
                    compacted_chars = sum(len(b) for b in dropped)
                    stub = "".join(
                        f"\n\n[Earlier: called {s['tool']} ({'ok' if s['ok'] else 'error'})"
                        f" with {json.dumps(s['arguments'])} — output compacted.]"
                        for s in steps[:len(steps) - COMPACT_KEEP])
                    blocks = [stub, *keep]
                if compacted_chars > compacted_announced:
                    compacted_announced = compacted_chars
                    self._emit(job, "compacted", removed_chars=compacted_chars)
                return head + "".join(blocks)

            def on_token(piece: str) -> None:
                self._emit(job, "token", text=piece)

            def on_thinking(piece: str) -> None:
                self._emit(job, "thinking", text=piece)

            # Only Thinking mode (effort high) lets the model reason at
            # length; everything else answers directly, in seconds not minutes.
            use_think = str(opts.get("effort") or "").lower() == "high"

            def think(text: str, token_fn: Any = None) -> Any:
                stream_fn = getattr(agent, "think_stream", None)
                if callable(stream_fn):
                    try:
                        return stream_fn(text, on_token=token_fn or on_token,
                                         on_thinking=on_thinking, think=use_think)
                    except TypeError:
                        return stream_fn(text, on_token=token_fn or on_token,
                                         on_thinking=on_thinking)
                return agent.think(text)  # a factory without streaming: one silent answer

            def cancelled() -> bool:
                return bool(job["cancel_requested"])

            plan_text = ""
            if opts.get("plan") and not cancelled():
                # Plan mode: the model writes numbered steps first, the person
                # approves them, and only then does anything run. Plan tokens
                # stream as plan_token events, never into the answer.
                def on_plan_token(piece: str) -> None:
                    self._emit(job, "plan_token", text=piece)

                planned = think(f"{job['task']}\n\nWrite a short numbered plan (at most 5 steps) "
                                f"for this task. Plan only: no tool calls, no final answer yet.",
                                token_fn=on_plan_token)
                if not planned.success:
                    self._finish_error(job, planned.error_message or "the model gave no answer")
                    return
                plan_text = planned.content or ""
                self._emit(job, "plan", text=plan_text)
                verdict = self._ask_approval(job, "plan", {"plan": plan_text})
                if verdict is None:
                    self._finish_error(job, "Nobody answered the plan, so the run stopped.")
                    return
                if not verdict:
                    self._finish_error(job, "The plan was not approved.")
                    return
                head += f"\n\nApproved plan:\n{plan_text}\n\nFollow it step by step."

            for _ in range(max(1, opts["max_steps"])):
                if cancelled():
                    break
                resp = think(transcript())
                model_used = resp.model_used or model_used
                if not resp.success:
                    error = resp.error_message or "the model gave no answer"
                    break
                call = parser.parse_tool_call(resp.content or "") if allowed else None
                if call is None:
                    content = resp.content or ""
                    break
                step: Dict[str, Any] = {"tool": call.tool_name, "arguments": call.arguments}
                if call.tool_name not in allowed:
                    step.update(ok=False, output=f"Tool '{call.tool_name}' is not available in this run. Available: {', '.join(allowed) or 'none'}.")
                elif opts["require_approval"] and not job["auto_approve"]:
                    verdict = self._ask_approval(job, call.tool_name, call.arguments or {})
                    if verdict is None:
                        error = "Nobody answered the tool approval, so the run stopped."
                        steps.append({**step, "ok": False, "output": error})
                        break
                    if not verdict:
                        step.update(ok=False, output="The person said no to this tool call.")
                    else:
                        res = global_tool_registry.execute(call.tool_name, **(call.arguments or {}))
                        step.update(ok=res.success, output=(res.output if res.success else res.error)[:MAX_TOOL_OUTPUT])
                else:
                    res = global_tool_registry.execute(call.tool_name, **(call.arguments or {}))
                    step.update(ok=res.success, output=(res.output if res.success else res.error)[:MAX_TOOL_OUTPUT])
                steps.append(step)
                self._emit(job, "step", **step)
            else:
                if opts["goal"] and not cancelled() and not error:
                    # Goal mode gets one last streamed word instead of giving up.
                    final = think(transcript() + "\n\nWrap up now: write the final answer for the user.")
                    if final.success and not parser.parse_tool_call(final.content or ""):
                        content = final.content or ""
                    else:
                        error = f"Stopped after {opts['max_steps']} tool calls without a final answer."
                else:
                    error = f"Stopped after {opts['max_steps']} tool calls without a final answer."

            if cancelled() and not content:
                self._finish_cancelled(job)
                return
            thinking = "".join(e["text"] for e in job["events"] if e["type"] == "thinking")
            checks = ac.check_answer(content, no_placeholders=True) if content else []
            prose_only = len(checks) == 1 and checks[0].name == "answer has content" and checks[0].status == ac.PASS
            result = {
                "agent": {"id": profile.id, "name": profile.name},
                "content": content,
                "thinking": thinking,
                "success": bool(content) and not error,
                "model_used": model_used,
                "checks": ac.as_dicts(checks),
                "verified": None if (not content or prose_only) else ac.verdict(checks),
                "repair_rounds": 0,
                "error": error,
                "steps": steps,
                "tools_offered": tools_offered,
                "compacted_chars": compacted_chars,
                "seconds": round(time.time() - job["started"], 1),
            }
            with self._cond:
                job["result"] = result
                job["status"] = "done"
                job["finished"] = time.time()
            self._emit(job, "done", result=result)
            _remember(f"{profile.name} (live{', with tools' if steps or opts['tools'] else ''}): {job['task']}",
                      model_used or model, result["success"], content, error)
        except Exception as exc:  # reported to the page, never swallowed
            with self._cond:
                job["error"] = f"{type(exc).__name__}: {exc}"
                job["status"] = "error"
                job["finished"] = time.time()
            self._emit(job, "error", message=job["error"])

    def _ask_approval(self, job: Dict[str, Any], tool: str, arguments: Dict[str, Any]) -> Optional[bool]:
        """Pause for a person: True approved, False denied, None timed out/cancelled."""
        with self._cond:
            if job["cancel_requested"]:
                return None
            job["approval"] = None
            job["status"] = "awaiting_approval"
        self._emit(job, "approval_request", tool=tool, arguments=arguments)
        deadline = time.time() + APPROVAL_TIMEOUT
        with self._cond:
            while job["approval"] is None and not job["cancel_requested"]:
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                self._cond.wait(timeout=remaining)
            verdict = job["approval"]
            job["approval"] = None
            if job["status"] == "awaiting_approval":
                job["status"] = "running"
            return None if verdict is None else bool(verdict)

    def _finish_cancelled(self, job: Dict[str, Any]) -> None:
        with self._cond:
            job["status"] = "cancelled"
            job["finished"] = time.time()
        self._emit(job, "status", state="cancelled")

    def _finish_error(self, job: Dict[str, Any], message: str) -> None:
        with self._cond:
            job["error"] = message
            job["status"] = "error"
            job["finished"] = time.time()
        self._emit(job, "error", message=message)


agent_jobs = AgentJobs()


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
