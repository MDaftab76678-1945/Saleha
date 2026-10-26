"""
Saleha Core: Local 6GB VRAM QLoRA Fine-Tuning Pipeline

Dedicated high-efficiency QLoRA pipeline optimized for local consumer GPUs
(specifically NVIDIA GeForce RTX 3050 Laptop GPU with 6GB VRAM).

Key Invariants:
1. Hard memory ceiling: < 4.5 GB peak VRAM (fraction 0.75 of 6.0 GB total).
2. 4-bit NormalFloat (NF4) quantization via BitsAndBytes with double-quantization.
3. LoRA rank r=8, alpha=16 targeting attention projections (q_proj, v_proj).
4. Native in-process execution: Direct shared-memory execution with zero
   cross-interpreter subprocess overhead or output scraping.
5. Ollama deployment: Automatically writes Modelfile and registers adapter via
   direct Ollama HTTP REST API (/api/create).
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class LocalQLoRAConfig:
    base_model: str = "qwen2.5-coder:3b"
    hf_model_id: str = "Qwen/Qwen2.5-Coder-3B-Instruct"
    lora_rank: int = 8
    lora_alpha: int = 16
    target_modules: List[str] = field(default_factory=lambda: ["q_proj", "v_proj"])
    learning_rate: float = 2e-4
    epochs: float = 1.0
    batch_size: int = 1
    gradient_accumulation_steps: int = 4
    max_seq_len: int = 512
    max_vram_gb: float = 4.5
    output_dir: str = "models/saleha_qlora_adapter"
    output_ollama_model: str = "saleha-v2.6"
    dataset_path: Optional[str] = None
    max_samples: Optional[int] = None
    resume_adapter_path: Optional[str] = None
    dry_run: bool = False


@dataclass
class LocalQLoRAResult:
    success: bool
    base_model: str
    adapter_path: str
    vram_allocated_gb: float = 0.0
    vram_peak_gb: float = 0.0
    train_loss: Optional[float] = None
    training_time_sec: float = 0.0
    ollama_registered: bool = False
    ollama_model_name: str = ""
    modelfile_path: str = ""
    error: str = ""


class LocalQLoRATrainer:
    """Manages 4-bit NF4 QLoRA fine-tuning and Ollama registration under 4.5GB VRAM."""

    def __init__(self, workspace_root: Optional[Path] = None):
        self.workspace_root = workspace_root or Path.cwd()

    def find_training_interpreter(self) -> Path:
        """Locates the virtual environment interpreter with CUDA and bitsandbytes."""
        train_venv_py = self.workspace_root / ".venv_train" / "Scripts" / "python.exe"
        if train_venv_py.is_file():
            return train_venv_py
        train_posix = self.workspace_root / ".venv_train" / "bin" / "python"
        if train_posix.is_file():
            return train_posix
        return Path(sys.executable)

    def is_in_training_environment(self) -> bool:
        """Determines if the current process is running in the training environment."""
        try:
            importlib.import_module("bitsandbytes")
            importlib.import_module("peft")
            torch = importlib.import_module("torch")
            return bool(torch.cuda.is_available())
        except (ImportError, AttributeError):
            return False

    def train(self, config: Optional[LocalQLoRAConfig] = None) -> LocalQLoRAResult:
        """Executes in-process 4-bit NF4 QLoRA training directly without subprocess overhead."""
        cfg = config or LocalQLoRAConfig()
        return self.train_in_process(cfg)

    def dispatch(self, config: Optional[LocalQLoRAConfig] = None) -> LocalQLoRAResult:
        """Executes training directly in-process with zero subprocess overhead."""
        return self.train(config)

    def train_in_process(self, cfg: LocalQLoRAConfig) -> LocalQLoRAResult:
        """Executes 4-bit NF4 QLoRA training in-process on the local GPU."""
        start_t = time.time()
        if cfg.dry_run:
            return LocalQLoRAResult(
                success=True,
                base_model=cfg.base_model,
                adapter_path=cfg.output_dir,
                vram_allocated_gb=0.1,
                vram_peak_gb=0.1,
                training_time_sec=round(time.time() - start_t, 2),
            )

        try:
            torch = importlib.import_module("torch")
            peft = importlib.import_module("peft")
            transformers = importlib.import_module("transformers")
            datasets = importlib.import_module("datasets")

            LoraConfig = getattr(peft, "LoraConfig")
            TaskType = getattr(peft, "TaskType")
            get_peft_model = getattr(peft, "get_peft_model")
            prepare_model_for_kbit_training = getattr(peft, "prepare_model_for_kbit_training")

            AutoModelForCausalLM = getattr(transformers, "AutoModelForCausalLM")
            AutoTokenizer = getattr(transformers, "AutoTokenizer")
            BitsAndBytesConfig = getattr(transformers, "BitsAndBytesConfig")
            DataCollatorForSeq2Seq = getattr(transformers, "DataCollatorForSeq2Seq")
            Trainer = getattr(transformers, "Trainer")
            TrainingArguments = getattr(transformers, "TrainingArguments")
            Dataset = getattr(datasets, "Dataset")
        except (ImportError, AttributeError) as imp_err:
            return LocalQLoRAResult(
                success=False,
                base_model=cfg.base_model,
                adapter_path="",
                error=f"Missing training dependencies: {imp_err}",
            )

        if not torch.cuda.is_available():
            return LocalQLoRAResult(
                success=False,
                base_model=cfg.base_model,
                adapter_path="",
                error="CUDA is not available on this system.",
            )

        os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
        # 1. Enforce safe VRAM budget on 6GB GPU
        total_vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        mem_fraction = min(cfg.max_vram_gb / max(total_vram_gb, 1.0), 0.92)
        try:
            torch.cuda.set_per_process_memory_fraction(mem_fraction, 0)
        except Exception:
            pass

        # 2. 4-bit NF4 Quantization
        bnb_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )

        tokenizer = AutoTokenizer.from_pretrained(cfg.hf_model_id)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token

        model = AutoModelForCausalLM.from_pretrained(
            cfg.hf_model_id,
            quantization_config=bnb_config,
            device_map="cuda",
            torch_dtype=torch.float16,
        )
        model = prepare_model_for_kbit_training(model)

        # 3. LoRA Configuration
        peft_config = LoraConfig(
            r=cfg.lora_rank,
            lora_alpha=cfg.lora_alpha,
            target_modules=cfg.target_modules,
            lora_dropout=0.05,
            bias="none",
            task_type=TaskType.CAUSAL_LM,
        )
        if cfg.resume_adapter_path and Path(cfg.resume_adapter_path).exists():
            peft_mod = importlib.import_module("peft")
            model = peft_mod.PeftModel.from_pretrained(model, cfg.resume_adapter_path, is_trainable=True)
        else:
            model = get_peft_model(model, peft_config)

        vram_alloc = torch.cuda.memory_allocated(0) / (1024**3)

        # 4. Dataset preparation
        examples = self._load_or_synthesize_dataset(tokenizer, cfg)
        if not examples:
            return LocalQLoRAResult(
                success=False,
                base_model=cfg.base_model,
                adapter_path="",
                error="No training examples available.",
            )

        out_path = Path(cfg.output_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        training_args = TrainingArguments(
            output_dir=str(out_path / "_checkpoints"),
            num_train_epochs=cfg.epochs,
            per_device_train_batch_size=cfg.batch_size,
            gradient_accumulation_steps=cfg.gradient_accumulation_steps,
            learning_rate=cfg.learning_rate,
            lr_scheduler_type="cosine",
            warmup_steps=2,
            fp16=True,
            optim="paged_adamw_8bit",
            gradient_checkpointing=True,
            dataloader_pin_memory=True,
            logging_steps=10 if len(examples) > 100 else 1,
            save_strategy="steps" if len(examples) > 500 else "no",
            save_steps=250,
            save_total_limit=2,
            report_to=[],
            seed=42,
        )

        trainer = Trainer(
            model=model,
            args=training_args,
            train_dataset=Dataset.from_list(examples),
            data_collator=DataCollatorForSeq2Seq(tokenizer, padding=True, label_pad_token_id=-100),
        )

        train_res = trainer.train()
        model.save_pretrained(str(out_path))
        tokenizer.save_pretrained(str(out_path))

        vram_peak = torch.cuda.max_memory_allocated(0) / (1024**3)

        # 5. Ollama Modelfile generation and registration
        modelfile_path, ollama_registered = self._register_with_ollama(out_path, cfg)

        meta = {
            "base_model": cfg.base_model,
            "hf_model_id": cfg.hf_model_id,
            "lora_rank": cfg.lora_rank,
            "lora_alpha": cfg.lora_alpha,
            "samples": len(examples),
            "train_loss": round(train_res.training_loss, 4),
            "vram_peak_gb": round(vram_peak, 2),
            "ollama_model": cfg.output_ollama_model if ollama_registered else "",
            "created_at": time.time(),
        }
        (out_path / "training_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        return LocalQLoRAResult(
            success=True,
            base_model=cfg.base_model,
            adapter_path=str(out_path),
            vram_allocated_gb=round(vram_alloc, 2),
            vram_peak_gb=round(vram_peak, 2),
            train_loss=round(train_res.training_loss, 4),
            training_time_sec=round(time.time() - start_t, 2),
            ollama_registered=ollama_registered,
            ollama_model_name=cfg.output_ollama_model if ollama_registered else "",
            modelfile_path=str(modelfile_path) if modelfile_path else "",
        )

    def _load_or_synthesize_dataset(self, tokenizer: Any, cfg: LocalQLoRAConfig) -> List[Dict[str, Any]]:
        """Loads dataset from file or builds core agent self-correction samples."""
        raw_samples = []
        if cfg.dataset_path and Path(cfg.dataset_path).is_file():
            with open(cfg.dataset_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        raw_samples.append(json.loads(line))
        else:
            # Curated seed samples demonstrating self-healing, formal verification and clean coding
            raw_samples = [
                {
                    "instruction": "Fix the division by zero error in the average calculation function.",
                    "response": "def calculate_average(numbers: list[float]) -> float:\n    if not numbers:\n        return 0.0\n    return sum(numbers) / len(numbers)",
                },
                {
                    "instruction": "Implement a thread-safe token bucket rate limiter.",
                    "response": "import threading\nimport time\n\nclass TokenBucket:\n    def __init__(self, capacity: int, refill_rate: float):\n        self.capacity = capacity\n        self.tokens = capacity\n        self.refill_rate = refill_rate\n        self.last_refill = time.monotonic()\n        self.lock = threading.Lock()\n\n    def take(self) -> bool:\n        with self.lock:\n            now = time.monotonic()\n            elapsed = now - self.last_refill\n            self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)\n            self.last_refill = now\n            if self.tokens >= 1.0:\n                self.tokens -= 1.0\n                return True\n            return False",
                },
                {
                    "instruction": "Write a pure function to compute Fibonacci sequence iteratively.",
                    "response": "def fibonacci(n: int) -> int:\n    if n < 0:\n        raise ValueError('n must be non-negative')\n    if n <= 1:\n        return n\n    a, b = 0, 1\n    for _ in range(2, n + 1):\n        a, b = b, a + b\n    return b",
                },
                {
                    "instruction": "Synthesize a Verilog 8-bit synchronous up counter with asynchronous reset.",
                    "response": "module saleha_counter_8bit (\n    input  wire       clk,\n    input  wire       rst_n,\n    input  wire       enable,\n    output reg  [7:0] count\n);\n    always @(posedge clk or negedge rst_n) begin\n        if (!rst_n)\n            count <= 8'd0;\n        else if (enable)\n            count <= count + 1'b1;\n    end\nendmodule",
                },
            ]

        if cfg.max_samples and cfg.max_samples > 0:
            raw_samples = raw_samples[:cfg.max_samples]

        examples = []
        for s in raw_samples:
            inst = ""
            resp = ""
            if "messages" in s and isinstance(s["messages"], list):
                for m in s["messages"]:
                    if m.get("role") == "user":
                        inst = m.get("content", "")
                    elif m.get("role") == "assistant":
                        resp = m.get("content", "")
            else:
                inst = s.get("instruction") or s.get("prompt") or s.get("problem") or ""
                resp = s.get("response") or s.get("output") or s.get("solution") or ""

            if not inst or not resp:
                continue

            prompt = f"<|im_start|>user\n{inst}<|im_end|>\n<|im_start|>assistant\n"
            reply = f"{resp}<|im_end|>\n"
            prompt_ids = tokenizer.encode(prompt, add_special_tokens=False)
            reply_ids = tokenizer.encode(reply, add_special_tokens=False)
            ids = (prompt_ids + reply_ids)[:cfg.max_seq_len]
            labels = ([-100] * len(prompt_ids) + reply_ids)[:cfg.max_seq_len]
            if not all(label == -100 for label in labels):
                examples.append({
                    "input_ids": ids,
                    "attention_mask": [1] * len(ids),
                    "labels": labels,
                })
        return examples

    def _register_with_ollama(self, adapter_path: Path, cfg: LocalQLoRAConfig) -> tuple[Optional[Path], bool]:
        """Creates an Ollama Modelfile with the adapter and registers the model directly via HTTP REST."""
        modelfile = adapter_path / "Modelfile"
        adapter_abs = adapter_path.resolve()
        content = (
            f"FROM {cfg.base_model}\n"
            f"ADAPTER \"{adapter_abs}\"\n"
            f"PARAMETER temperature 0.2\n"
            f"PARAMETER top_p 0.95\n"
            f"PARAMETER stop \"<|im_end|>\"\n"
        )
        modelfile.write_text(content, encoding="utf-8")

        # 1. Native in-process HTTP REST call to Ollama (/api/create)
        try:
            from saleha.core.platform.ollama_endpoint import ollama_base_url
            base = ollama_base_url()
            req_data = json.dumps({
                "model": cfg.output_ollama_model,
                "from": cfg.base_model,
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
                    return modelfile, True
        except Exception:
            pass

        return modelfile, False
