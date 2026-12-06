"""Saleha Tools: Local Inference Infra Tool (`LocalInferenceInfraTool`).

Exposes Ollama, llama.cpp (`llama-server` / `llama-cli` / GGUF), and vLLM
status discovery + live OpenAI-compatible local dispatch to agents and MCP.
"""

from __future__ import annotations

from typing import Any

from saleha.core.platform.local_backends import (
    discover_local_runtimes,
    generate_via_local_backend,
    plan_ssd_streaming,
)
from saleha.tools.base import BaseTool, ToolResult


class LocalInferenceInfraTool(BaseTool):
    """Inspect and invoke local Ollama, llama.cpp, and vLLM inference runtimes."""

    name = "local_inference_infra"
    description = (
        "Discover installed/live Ollama, llama.cpp, and vLLM runtimes plus GPU VRAM, "
        "or generate local completions across them."
    )
    tags = ["llm", "ollama", "llama.cpp", "vllm", "gpu"]
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["status", "generate", "plan_streaming"],
                "description": "Operation mode: inspect local infra, generate completion, or plan SSD-mmap streaming.",
            },
            "backend": {
                "type": "string",
                "enum": ["ollama", "llama_cpp", "vllm"],
                "description": "Target backend for generate mode.",
            },
            "model": {"type": "string", "description": "Model name for generate mode."},
            "prompt": {"type": "string", "description": "Prompt text for generate mode."},
            "max_tokens": {"type": "integer", "description": "Max tokens to generate (default 256)."},
            "gguf_path": {"type": "string", "description": "Path to local .gguf model file for plan_streaming mode."},
            "cpu_only": {"type": "boolean", "description": "Force zero-GPU CPU+SSD mmap execution (default False)."},
        },
        "required": ["action"],
    }

    def execute(self, **kwargs: Any) -> ToolResult:
        action = str(kwargs.get("action", "")).strip().lower()
        if action == "status":
            return ToolResult(success=True, data=discover_local_runtimes())

        if action == "plan_streaming":
            gguf_path = str(kwargs.get("gguf_path", "")).strip()
            if not gguf_path:
                return ToolResult(success=False, error="Parameter 'gguf_path' is required for plan_streaming.")
            try:
                plan = plan_ssd_streaming(gguf_path=gguf_path, cpu_only=bool(kwargs.get("cpu_only", False)))
                return ToolResult(success=True, data=plan)
            except (FileNotFoundError, ValueError) as exc:
                return ToolResult(success=False, error=str(exc))

        if action != "generate":
            return ToolResult(success=False, error=f"Unsupported action '{action}'. Use status, generate, or plan_streaming.")

        backend = str(kwargs.get("backend", "ollama")).strip()
        model = str(kwargs.get("model", "")).strip()
        prompt = str(kwargs.get("prompt", "")).strip()
        if not model or not prompt:
            return ToolResult(success=False, error="Parameters 'model' and 'prompt' are required for generate.")

        max_tokens = max(16, min(2048, int(kwargs.get("max_tokens", 256))))
        res = generate_via_local_backend(
            backend=backend,
            model=model,
            prompt=prompt,
            max_tokens=max_tokens,
            cpu_only=bool(kwargs.get("cpu_only", False)),
        )
        return ToolResult(success=bool(res.get("ok")), data=res, error=res.get("error"))
