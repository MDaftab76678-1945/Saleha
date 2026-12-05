"""Saleha Tools: Local Inference Infra Tool (`LocalInferenceInfraTool`).

Exposes Ollama, llama.cpp (`llama-server` / `llama-cli` / GGUF), and vLLM
status discovery + live OpenAI-compatible local dispatch to agents and MCP.
"""

from __future__ import annotations

from typing import Any

from saleha.core.platform.local_backends import (
    discover_local_runtimes,
    generate_via_local_backend,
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
                "enum": ["status", "generate"],
                "description": "Operation mode: inspect local inference stack or generate completion.",
            },
            "backend": {
                "type": "string",
                "enum": ["ollama", "llama_cpp", "vllm"],
                "description": "Target backend for generate mode.",
            },
            "model": {"type": "string", "description": "Model name for generate mode."},
            "prompt": {"type": "string", "description": "Prompt text for generate mode."},
            "max_tokens": {"type": "integer", "description": "Max tokens to generate (default 256)."},
        },
        "required": ["action"],
    }

    def execute(self, **kwargs: Any) -> ToolResult:
        action = str(kwargs.get("action", "")).strip().lower()
        if action == "status":
            return ToolResult(success=True, data=discover_local_runtimes())

        if action != "generate":
            return ToolResult(success=False, error=f"Unsupported action '{action}'. Use status or generate.")

        backend = str(kwargs.get("backend", "ollama")).strip()
        model = str(kwargs.get("model", "")).strip()
        prompt = str(kwargs.get("prompt", "")).strip()
        if not model or not prompt:
            return ToolResult(success=False, error="Parameters 'model' and 'prompt' are required for generate.")

        max_tokens = max(16, min(2048, int(kwargs.get("max_tokens", 256))))
        res = generate_via_local_backend(backend=backend, model=model, prompt=prompt, max_tokens=max_tokens)
        return ToolResult(success=bool(res.get("ok")), data=res, error=res.get("error"))
