"""Saleha Platform: Unified Local Inference Infra (Ollama + llama.cpp + vLLM).

Detects installed local binaries and live servers without fabricating runtime
availability, exposes GPU VRAM readings, and dispatches local OpenAI-compatible
completions while enforcing SALEHA_LOCAL_ONLY=1 invariants.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from saleha.core.platform.ollama_endpoint import ollama_base_url

DEFAULT_LLAMA_CPP_URL = os.environ.get("SALEHA_LLAMACPP_URL", "http://127.0.0.1:8080/v1").rstrip("/")
DEFAULT_VLLM_URL = os.environ.get("SALEHA_VLLM_URL", "http://127.0.0.1:8000/v1").rstrip("/")


def _probe_http_json(url: str, timeout: float = 2.0) -> Optional[Dict[str, Any]]:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
        return None


def probe_gpu_vram() -> Dict[str, Any]:
    """Read physical NVIDIA GPU memory via nvidia-smi when available."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"available": False, "detail": "nvidia-smi not found"}
    try:
        proc = subprocess.run(
            [smi, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            timeout=5.0,
        )
        if proc.returncode != 0:
            return {"available": False, "detail": (proc.stderr or proc.stdout).strip()[:200]}
        gpus = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        return {"available": bool(gpus), "gpus": gpus}
    except Exception as exc:
        return {"available": False, "detail": str(exc)}


def discover_local_runtimes(timeout: float = 2.0) -> Dict[str, Any]:
    """Probe Ollama, llama.cpp binaries/server, vLLM package/server, and GPU VRAM."""
    ollama_url = ollama_base_url()
    ollama_tags = _probe_http_json(f"{ollama_url}/api/tags", timeout=timeout)
    ollama_models = [
        m.get("name")
        for m in (ollama_tags or {}).get("models", [])
        if isinstance(m, dict) and m.get("name")
    ]

    llama_cli = shutil.which("llama-cli")
    if llama_cli and llama_cli.lower().endswith(".cpl"):
        llama_cli = None
    llama_server_bin = shutil.which("llama-server")
    llama_quantize = shutil.which("llama-quantize")
    llamacpp_models = _probe_http_json(f"{DEFAULT_LLAMA_CPP_URL}/models", timeout=timeout)
    gguf_converter = Path(__file__).resolve().parents[3] / "scripts" / "convert_hf_to_gguf_standalone.py"

    vllm_pkg = importlib.util.find_spec("vllm") is not None
    vllm_models = _probe_http_json(f"{DEFAULT_VLLM_URL}/models", timeout=timeout)

    return {
        "local_only": os.environ.get("SALEHA_LOCAL_ONLY", "").strip() == "1",
        "gpu": probe_gpu_vram(),
        "ollama": {
            "url": ollama_url,
            "cli_installed": shutil.which("ollama") is not None,
            "server_live": ollama_tags is not None,
            "models": ollama_models,
        },
        "llama_cpp": {
            "llama_cli": llama_cli,
            "llama_server_bin": llama_server_bin,
            "llama_quantize": llama_quantize,
            "gguf_converter_present": gguf_converter.is_file(),
            "server_url": DEFAULT_LLAMA_CPP_URL,
            "server_live": llamacpp_models is not None,
            "models": [
                m.get("id")
                for m in (llamacpp_models or {}).get("data", [])
                if isinstance(m, dict) and m.get("id")
            ],
        },
        "vllm": {
            "python_pkg_installed": vllm_pkg,
            "server_url": DEFAULT_VLLM_URL,
            "server_live": vllm_models is not None,
            "models": [
                m.get("id")
                for m in (vllm_models or {}).get("data", [])
                if isinstance(m, dict) and m.get("id")
            ],
        },
        "kv_flash_profile": _safe_kv_flash_profile(),
    }


def _safe_kv_flash_profile() -> Dict[str, Any]:
    from saleha.core.platform.kv_flash_engine import recommend_ollama_flash_profile

    return recommend_ollama_flash_profile()


def plan_ssd_streaming(
    gguf_path: str,
    cpu_only: bool = False,
    vram_free_mb: Optional[int] = None,
    ram_budget_mb: Optional[int] = None,
) -> Dict[str, Any]:
    """Compute a Saleha SSD-mmap + CPU/VRAM offload plan for any GGUF file."""
    from saleha.core.platform.ssd_stream import plan_streaming_execution

    plan = plan_streaming_execution(
        gguf_path=gguf_path,
        cpu_only=cpu_only,
        vram_free_mb=vram_free_mb,
        ram_budget_mb=ram_budget_mb,
    )
    return plan.to_dict()


def generate_via_local_backend(
    backend: str,
    model: str,
    prompt: str,
    max_tokens: int = 256,
    temperature: float = 0.0,
    timeout: float = 30.0,
    cpu_only: bool = False,
    use_mmap: bool = True,
    num_gpu: Optional[int] = None,
) -> Dict[str, Any]:
    """Generate completion via local `ollama`, `llama_cpp`, or `vllm` endpoint."""
    chosen = (backend or "").strip().lower()
    if chosen == "ollama":
        from saleha.core.platform.model_provider import OllamaProvider

        opts: Dict[str, Any] = {
            "temperature": temperature,
            "num_predict": max_tokens,
            "use_mmap": use_mmap,
        }
        if cpu_only:
            opts["num_gpu"] = 0
        elif num_gpu is not None:
            opts["num_gpu"] = int(num_gpu)

        resp = OllamaProvider(timeout=int(timeout)).generate(
            model=model,
            prompt=prompt,
            options=opts,
            disable_reasoning=True,
        )
        return {
            "ok": resp.success,
            "backend": "ollama",
            "model": model,
            "content": resp.content,
            "error": resp.error_message,
        }

    if chosen in ("llama_cpp", "llama.cpp", "vllm"):
        base = DEFAULT_LLAMA_CPP_URL if chosen.startswith("llama") else DEFAULT_VLLM_URL
        from saleha.core.platform.model_provider import OpenAICompatibleProvider

        provider = OpenAICompatibleProvider(base_url=base, api_key="", timeout=int(timeout))
        resp = provider.generate(
            model=model,
            prompt=prompt,
            options={"temperature": temperature, "max_tokens": max_tokens},
        )
        return {
            "ok": resp.success,
            "backend": "llama_cpp" if chosen.startswith("llama") else "vllm",
            "model": model,
            "content": resp.content,
            "error": resp.error_message,
        }

    return {
        "ok": False,
        "backend": chosen,
        "model": model,
        "content": "",
        "error": f"Unknown local backend '{backend}'. Expected ollama, llama_cpp, or vllm.",
    }
