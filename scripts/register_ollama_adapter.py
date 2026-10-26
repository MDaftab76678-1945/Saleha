"""
Saleha: Register Downloaded LoRA Adapter with Local Ollama

Registers an adapter located in models/saleha_qlora_adapter into Ollama
under the name 'saleha-v2.6' (or custom name).
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from saleha.core.platform.ollama_endpoint import ollama_base_url


def register_adapter(
    adapter_dir: Path,
    base_model: str = "qwen2.5-coder:3b",
    model_name: str = "saleha-v2.6",
) -> bool:
    if not (adapter_dir / "adapter_model.safetensors").exists():
        print(f"ERROR: adapter_model.safetensors not found in {adapter_dir}")
        return False

    adapter_abs = adapter_dir.resolve()
    modelfile = adapter_dir / "Modelfile"
    content = (
        f"FROM {base_model}\n"
        f"ADAPTER \"{adapter_abs}\"\n"
        f"PARAMETER temperature 0.2\n"
        f"PARAMETER top_p 0.95\n"
        f"PARAMETER stop \"<|im_end|>\"\n"
    )
    modelfile.write_text(content, encoding="utf-8")
    print(f"Modelfile created at: {modelfile}")

    try:
        base = ollama_base_url()
        print(f"Connecting to Ollama at {base}...")
        req_data = json.dumps({
            "model": model_name,
            "from": base_model,
            "modelfile": f"ADAPTER \"{adapter_abs}\"\nPARAMETER temperature 0.2\nPARAMETER top_p 0.95\nPARAMETER stop \"<|im_end|>\"\n",
            "stream": False,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{base}/api/create",
            data=req_data,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            if resp.status == 200:
                print(f"SUCCESS: Model '{model_name}' successfully registered in Ollama!")
                return True
            else:
                print(f"Ollama returned status {resp.status}")
                return False
    except Exception as e:
        print(f"WARNING: Ollama API registration encountered error: {e}")
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Register LoRA adapter with Ollama")
    parser.add_argument("--adapter-dir", type=str, default="models/saleha_qlora_adapter")
    parser.add_argument("--base-model", type=str, default="qwen2.5-coder:3b")
    parser.add_argument("--name", type=str, default="saleha-v2.6")
    args = parser.parse_args()

    success = register_adapter(
        adapter_dir=Path(args.adapter_dir),
        base_model=args.base_model,
        model_name=args.name,
    )
    sys.exit(0 if success else 1)
