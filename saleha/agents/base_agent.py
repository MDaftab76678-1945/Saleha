"""
Saleha Agents: Base Agent (v3.1 - Model Provider Abstraction)

Talks to Ollama through `model_provider.py` instead of directly. Behavior
is identical (same URL, same payload, same timeout) -- only the backend
switch lives in one place now: to change backends, write a new provider in
model_provider.py without touching this file.
"""
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from saleha.core.platform.model_provider import MockProvider, ModelProvider, default_provider


@dataclass
class AgentResponse:
    success: bool
    content: str
    error_message: str = ""
    model_used: str = ""
    response_time: float = 0.0
    tokens_used: int = 0
    # >0 when the prompt exceeded the model's context budget and was trimmed
    # before the call. Silent truncation by the runtime is invisible; this is
    # not. A caller that cares about completeness can check it.
    context_trimmed_chars: int = 0
    # Normalized native tool calls (see saleha.core.loop.native_tools) when
    # the provider supports function calling and returned them.
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)


class BaseAgent:
    def __init__(
        self,
        role: str,
        model: str = "auto",
        provider: Optional[ModelProvider] = None,
        **kwargs: Any,
    ):
        self.role = role
        self.model_preference = model
        # Under SALEHA_TEST_MODE, any agent constructed without an explicit
        # provider AND without model="mock" gets the fast in-process
        # MockProvider instead of the real Ollama/OpenAI-compatible fallback
        # chain. A caller that passes `provider=` (a real integration test)
        # still overrides it below, unconditionally.
        if (provider is None and model != "mock"
                and os.environ.get("SALEHA_TEST_MODE") == "1"):
            self.provider: ModelProvider = MockProvider()
        else:
            self.provider = provider or default_provider  # naya: pluggable backend
        self.task_counter = 0
        # In "auto" mode the router picks only from installed models at
        # runtime (2026 catalog + adaptive candidate filtering).
        if model == "auto":
            from saleha.core.platform.smart_router import SmartRouter
            self.router = SmartRouter(probe_runtime=True)
        else:
            self.router = None
        self.total_tokens_used = 0  # v1.2: agent-lifetime token accounting
        self.temperature: Optional[float] = kwargs.get("temperature")
        # Context window to run the model with (Ollama `num_ctx`); None keeps
        # the model's own. Smaller loads faster and keeps more of the model on
        # the GPU: qwen3:8b on this 6 GB box at 40960 ran 63% on the CPU at
        # 10.2 tokens/s, at 8192 36% and 15.1 tokens/s. The context budget
        # guard trims against this window, so a prompt never overflows it
        # silently.
        self.context_window: Optional[int] = kwargs.get("context_window")
        from saleha.core.platform.kv_flash_engine import RadixPrefixCache

        self.radix_cache = RadixPrefixCache()
        self.last_prefix_match: Dict[str, Any] = {}

        # Agent Personal Computer (AgentPC): Dedicated workspace, hardware sandbox & blackbox
        from saleha.core.sandbox.agent_pc import get_agent_pc
        self.pc = get_agent_pc(
            agent_role=self.role,
            base_dir=kwargs.get("pc_workspace_dir"),
        )

    def _prepare_prefix_prompt(
        self,
        prompt: str,
        unique_task_id: str,
        previous_error_reflexion: Optional[str],
    ) -> str:
        """Keep invariant prefix at the head and place the unique task ID at the tail.

        Placing a random UUID at index 0 invalidates 100% of prefix KV-cache blocks
        across Ollama/llama.cpp calls; keeping the stable prefix first lets
        Radix/prefix caching reuse earlier prompt blocks across repair rounds.
        """
        self.last_prefix_match = self.radix_cache.match_prefix(prompt)
        self.radix_cache.insert(prompt)
        full_prompt = prompt
        if previous_error_reflexion:
            full_prompt += f"\n\n[SALEHA SELF-HEALING INSTRUCTION]:\n{previous_error_reflexion}"
        full_prompt += f"\n\n[UNIQUE TASK ID: {unique_task_id}]"
        return full_prompt

    def _options(self) -> Optional[dict]:
        """Provider options this agent sets; None leaves every default."""
        options: dict = {}
        temp = getattr(self, "temperature", None)
        if temp is not None:
            options["temperature"] = temp
        if getattr(self, "context_window", None):
            options["num_ctx"] = self.context_window
        return options or None

    def _record_tokens(self, provider_result) -> int:
        used = int(getattr(provider_result, "tokens_used", 0) or 0)
        self.total_tokens_used += used
        return used

    def think(self, prompt: str, previous_error_reflexion: Optional[str] = None,
              complexity_score: float = 0.0,
              disable_reasoning: bool = False,
              **kwargs: Any) -> AgentResponse:
        self.task_counter += 1
        start_time = time.time()

        # Smart model selection
        if self.model_preference == "auto" and self.router:
            selected_model = self.router.select_model(prompt, complexity_score)
        else:
            selected_model = self.model_preference

        unique_task_id = f"TASK-{uuid.uuid4().hex[:8]}-{self.task_counter}"
        full_prompt = self._prepare_prefix_prompt(prompt, unique_task_id, previous_error_reflexion)

        # Context budget guard. Measured on this box: a 280 KB prompt to
        # qwen2.5-coder:3b returns success=True with the answer silently
        # dropped -- Ollama cuts the middle without an error, and nothing
        # downstream can tell that from a real answer. Four agents (coder,
        # debugger, qa_lead, reviewer) interpolate {code} with no bound, so
        # the guard lives here, at the one chokepoint they all pass through.
        # Trimming is visible in the prompt and recorded on the response.
        context_trimmed_chars = 0
        try:
            from saleha.core.platform.context_budget import fit

            fitted, budget = fit(full_prompt, selected_model,
                                 reserve_output_tokens=1024,
                                 window=getattr(self, "context_window", None))
            if budget.trimmed:
                context_trimmed_chars = budget.trimmed_chars
                print(f" [{self.role}] Prompt exceeded the context budget; "
                      f"trimmed {budget.trimmed_chars} chars from the middle "
                      f"({budget.describe()}).")
                full_prompt = fitted
        except Exception:
            # A guard that breaks the call it is guarding is worse than no
            # guard: fall through with the original prompt.
            context_trimmed_chars = 0

        options = self._options()
        native_tools = kwargs.get("tools")
        if native_tools:
            options = dict(options or {})
            options["tools"] = native_tools
            if kwargs.get("tool_choice"):
                options["tool_choice"] = kwargs["tool_choice"]
        provider_result = self.provider.generate(
            model=selected_model, prompt=full_prompt, options=options,
            disable_reasoning=disable_reasoning)
        response_time = provider_result.response_time or (time.time() - start_time)

        if self.router:
            self.router.record_result(
                prompt, complexity_score, selected_model,
                response_time, provider_result.success
            )

        tokens_used = self._record_tokens(provider_result)
        pc = getattr(self, "pc", None)
        if pc and getattr(pc, "blackbox", None):
            pc.blackbox.record(
                event_type="THINK",
                stage="LLM_INFERENCE",
                payload={
                    "task_id": unique_task_id,
                    "model_used": selected_model,
                    "success": provider_result.success,
                    "response_time": response_time,
                    "tokens_used": tokens_used,
                },
                status="SUCCESS" if provider_result.success else "FAILED",
            )

        if provider_result.success:
            return AgentResponse(
                success=True,
                content=provider_result.content,
                model_used=provider_result.model_used or selected_model,
                response_time=response_time,
                tokens_used=tokens_used,
                context_trimmed_chars=context_trimmed_chars,
                tool_calls=list(getattr(provider_result, "tool_calls", []) or []),
            )
        else:
            return AgentResponse(
                success=False,
                content="",
                error_message=provider_result.error_message,
                model_used=provider_result.model_used or selected_model,
                response_time=response_time,
                context_trimmed_chars=context_trimmed_chars,
            )

    def think_stream(self, prompt: str, on_token=None,
                     previous_error_reflexion: Optional[str] = None,
                     complexity_score: float = 0.0,
                     on_thinking=None, think: bool = False) -> AgentResponse:
        """Token-level real-time streaming variant of think().

        `on_token(str)` fires on every streamed token chunk (Ollama NDJSON
        stream). The full AgentResponse is returned the same way, so callers
        can print tokens live without changing downstream logic.

        Falls back silently to non-streaming generate when the provider
        does not support streaming (graceful degradation).
        """
        self.task_counter += 1
        start_time = time.time()

        if self.model_preference == "auto" and self.router:
            selected_model = self.router.select_model(prompt, complexity_score)
        else:
            selected_model = self.model_preference

        unique_task_id = f"TASK-{uuid.uuid4().hex[:8]}-{self.task_counter}"
        full_prompt = self._prepare_prefix_prompt(prompt, unique_task_id, previous_error_reflexion)

        # Same context budget guard as think(): without it a long prompt is
        # silently truncated by the runtime and nothing downstream can tell
        # a cut answer from a real one.
        context_trimmed_chars = 0
        try:
            from saleha.core.platform.context_budget import fit

            fitted, budget = fit(full_prompt, selected_model,
                                 reserve_output_tokens=1024,
                                 window=getattr(self, "context_window", None))
            if budget.trimmed:
                context_trimmed_chars = budget.trimmed_chars
                print(f" [{self.role}] Prompt exceeded the context budget; "
                      f"trimmed {budget.trimmed_chars} chars from the middle "
                      f"({budget.describe()}).")
                full_prompt = fitted
        except Exception:
            context_trimmed_chars = 0

        stream_fn = getattr(self.provider, "stream_generate", None)
        if callable(stream_fn):
            # Only providers with real thinking support (Ollama) take
            # on_thinking; the rest keep their old signature.
            stream_opts = self._options() or {}
            if think:
                stream_opts = {**stream_opts, "think": True}
            stream_kwargs: Dict[str, Any] = {"model": selected_model, "prompt": full_prompt,
                                             "callback": on_token, "options": stream_opts or None}
            try:
                import inspect as _inspect
                if on_thinking is not None and "on_thinking" in _inspect.signature(stream_fn).parameters:
                    stream_kwargs["on_thinking"] = on_thinking
            except (TypeError, ValueError):
                pass
            provider_result = stream_fn(**stream_kwargs)
        else:
            provider_result = self.provider.generate(model=selected_model, prompt=full_prompt,
                                                     options=self._options())

        response_time = provider_result.response_time or (time.time() - start_time)

        if self.router:
            self.router.record_result(
                prompt, complexity_score, selected_model,
                response_time, provider_result.success
            )

        tokens_used = self._record_tokens(provider_result)
        self.pc.blackbox.record(
            event_type="THINK_STREAM",
            stage="LLM_INFERENCE",
            payload={
                "task_id": unique_task_id,
                "model_used": selected_model,
                "success": provider_result.success,
                "response_time": response_time,
                "tokens_used": tokens_used,
            },
            status="SUCCESS" if provider_result.success else "FAILED",
        )

        if provider_result.success:
            return AgentResponse(
                success=True,
                content=provider_result.content,
                model_used=provider_result.model_used or selected_model,
                response_time=response_time,
                tokens_used=tokens_used,
                context_trimmed_chars=context_trimmed_chars,
            )
        return AgentResponse(
            success=False,
            content="",
            error_message=provider_result.error_message,
            model_used=provider_result.model_used or selected_model,
            response_time=response_time,
            context_trimmed_chars=context_trimmed_chars,
        )

    def run_in_pc(
        self,
        code: str,
        filename: str = "task.py",
        verify_ast: bool = True,
        timeout_sec: Optional[float] = None,
    ):
        """Runs Python code inside this agent's isolated personal computer sandbox."""
        return self.pc.execute_code(
            code=code,
            filename=filename,
            verify_ast=verify_ast,
            timeout_sec=timeout_sec,
        )

    def write_in_pc(self, rel_path: str, content: str) -> Any:
        """Writes a file inside this agent's isolated PC workspace."""
        path = self.pc.workspace.write_file(rel_path, content)
        self.pc.blackbox.record(
            event_type="FILE_WRITE",
            stage="WORKSPACE",
            payload={"filename": rel_path, "bytes": len(content)},
            status="WRITTEN",
        )
        return path

    def read_from_pc(self, rel_path: str) -> str:
        """Reads a file from this agent's isolated PC workspace."""
        content = self.pc.workspace.read_file(rel_path)
        self.pc.blackbox.record(
            event_type="FILE_READ",
            stage="WORKSPACE",
            payload={"filename": rel_path, "bytes": len(content)},
            status="READ",
        )
        return content

    def checkpoint_pc(self, tag: str) -> str:
        """Creates a time-travel checkpoint of this agent's PC workspace."""
        chk = self.pc.workspace.create_checkpoint(tag)
        self.pc.blackbox.record(
            event_type="CHECKPOINT",
            stage="SNAPSHOT",
            payload={"checkpoint_id": chk.checkpoint_id, "tag": tag},
            status="CREATED",
        )
        return chk.checkpoint_id

    def restore_pc(self, checkpoint_id_or_tag: str) -> bool:
        """Restores this agent's PC workspace to a previous checkpoint."""
        ok = self.pc.workspace.restore_checkpoint(checkpoint_id_or_tag)
        status = "RESTORED" if ok else "NOT_FOUND"
        self.pc.blackbox.record(
            event_type="RESTORE",
            stage="ROLLBACK",
            payload={"target": checkpoint_id_or_tag, "success": ok},
            status=status,
        )
        return ok

    def export_from_pc(
        self,
        src_relpath: str,
        dest_abspath: Any,
        require_green_run: bool = True,
    ) -> bool:
        """Exports a verified file from this agent's PC to the repository."""
        return self.pc.export_verified_artifact(
            src_relpath=src_relpath,
            dest_abspath=dest_abspath,
            require_green_run=require_green_run,
        )