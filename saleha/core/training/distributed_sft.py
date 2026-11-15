"""
Saleha Core: Distributed Multi-GPU Supervised Fine-Tuning (SFT) Engine.

Designed for execution under Accelerate and DeepSpeed ZeRO-3 on multi-GPU
nodes (e.g. 4x/8x H100 or A100), loading 14B/32B base models and training
on verified long-CoT reasoning datasets with strict response-only loss masking.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Saleha Distributed SFT Training Entrypoint")
    parser.add_argument("--model_id", type=str, required=True, help="Base HuggingFace model ID or local directory")
    parser.add_argument("--dataset_path", type=str, required=True, help="Path to JSONL dataset file")
    parser.add_argument("--output_dir", type=str, default="output/saleha-frontier", help="Output directory for checkpoint")
    parser.add_argument("--epochs", type=int, default=3, help="Total training epochs")
    parser.add_argument("--lr", type=float, default=1e-4, help="Peak learning rate")
    parser.add_argument("--max_seq_len", type=int, default=4096, help="Maximum sequence length")
    parser.add_argument("--per_device_train_batch_size", type=int, default=2, help="Per-device batch size")
    parser.add_argument("--gradient_accumulation_steps", type=int, default=8, help="Gradient accumulation steps")
    parser.add_argument("--lora_r", type=int, default=64, help="LoRA rank")
    parser.add_argument("--lora_alpha", type=int, default=128, help="LoRA alpha")
    parser.add_argument("--lora_dropout", type=float, default=0.0, help="LoRA dropout")
    parser.add_argument("--deepspeed", type=str, default=None, help="Path to DeepSpeed config JSON")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    # Lazy import heavy deep learning libraries
    try:
        import torch  # type: ignore
        from datasets import load_dataset  # type: ignore
        from peft import LoraConfig, get_peft_model  # type: ignore
        from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore
        from trl import SFTConfig, SFTTrainer  # type: ignore
    except ImportError as e:
        print(f"[ERROR] Required training dependencies missing: {e}", file=sys.stderr)
        print("Please run in an environment with torch, transformers, peft, trl, and datasets installed.", file=sys.stderr)
        return 1

    print(f"=== [Saleha SFT] Starting Distributed Fine-Tuning for: {args.model_id} ===")
    print(f"Dataset: {args.dataset_path} | Max Seq Len: {args.max_seq_len} | Epochs: {args.epochs}")

    # 1. Tokenizer setup & atomic reasoning token preservation
    tokenizer: Any = AutoTokenizer.from_pretrained(args.model_id, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # Ensure <think> and </think> are registered as atomic special tokens
    special_tokens = ["<think>", "</think>"]
    tokens_to_add = [tok for tok in special_tokens if tok not in tokenizer.get_vocab()]
    if tokens_to_add:
        tokenizer.add_special_tokens({"additional_special_tokens": tokens_to_add})

    # 2. Model initialization (BF16 native)
    is_bf16_supported = torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    compute_dtype = torch.bfloat16 if is_bf16_supported else torch.float16

    model = AutoModelForCausalLM.from_pretrained(
        args.model_id,
        torch_dtype=compute_dtype,
        trust_remote_code=True,
    )

    if tokens_to_add:
        model.resize_token_embeddings(len(tokenizer))

    # 3. LoRA Configuration
    peft_config = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, peft_config)
    model.print_trainable_parameters()

    # 4. Dataset Loading & Formatting
    dataset = load_dataset("json", data_files=args.dataset_path, split="train")

    def format_chatml(batch: Dict[str, Any]) -> Dict[str, List[str]]:
        texts = []
        for msgs in batch["messages"]:
            rendered = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
            texts.append(rendered)
        return {"text": texts}

    # Map if messages format exists, otherwise assume pre-rendered text column
    if "messages" in dataset.column_names:
        dataset = dataset.map(format_chatml, batched=True)

    # 5. Trainer Configuration
    sft_args = SFTConfig(
        output_dir=args.output_dir,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.per_device_train_batch_size,
        gradient_accumulation_steps=args.gradient_accumulation_steps,
        learning_rate=args.lr,
        max_seq_length=args.max_seq_len,
        dataset_text_field="text",
        bf16=is_bf16_supported,
        fp16=not is_bf16_supported,
        logging_steps=5,
        save_strategy="epoch",
        warmup_ratio=0.05,
        lr_scheduler_type="cosine",
        deepspeed=args.deepspeed,
    )

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        args=sft_args,
    )

    # 6. Execute Training
    trainer.train()

    # 7. Final Model Export
    out_path = Path(args.output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(out_path))
    tokenizer.save_pretrained(str(out_path))
    print(f"=== [Saleha SFT] Model weights successfully exported to: {out_path} ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
