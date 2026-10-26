"""
Saleha: Step-wise 500-Sample Chunk Trainer

Trains one 500-sample dataset chunk at a time using local 4-bit NF4 QLoRA.
Continuously accumulates weights on top of previously trained adapter checkpoints.
Saves progress in datasets/chunks/manifest.json.

Usage:
    .venv_train/Scripts/python scripts/train_stepwise_chunk.py --chunk 1
    .venv_train/Scripts/python scripts/train_stepwise_chunk.py --next
    .venv_train/Scripts/python scripts/train_stepwise_chunk.py --next --dry-run
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from saleha.core.training.local_qlora_trainer import (
    LocalQLoRAConfig,
    LocalQLoRATrainer,
)


def run_chunk_training(
    chunk_num: int = 0,
    dry_run: bool = False,
    resume_from_checkpoint: str = "",
) -> int:
    manifest_path = ROOT_DIR / "datasets" / "chunks" / "manifest.json"
    if not manifest_path.exists():
        print("ERROR: datasets/chunks/manifest.json not found. Run scripts/chunk_dataset.py first.")
        return 1

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    total_chunks = manifest.get("total_chunks", 414)
    completed = set(manifest.get("completed_chunks", []))

    if chunk_num <= 0:
        # Determine next uncompleted chunk
        for i in range(1, total_chunks + 1):
            if i not in completed:
                chunk_num = i
                break
        if chunk_num <= 0:
            print("ALL chunks have already been trained!")
            return 0

    chunk_file = ROOT_DIR / "datasets" / "chunks" / f"chunk_{chunk_num:04d}.jsonl"
    if not chunk_file.exists():
        print(f"ERROR: Chunk file {chunk_file} does not exist.")
        return 1

    print(f"=== Starting Step-wise Training on Chunk {chunk_num}/{total_chunks} ===")
    print(f"Dataset path: {chunk_file}")

    # Determine adapter path to resume from
    adapter_dir = ROOT_DIR / "models" / "saleha_qlora_adapter"
    resume_path = None
    if resume_from_checkpoint and Path(resume_from_checkpoint).exists():
        resume_path = str(Path(resume_from_checkpoint).resolve())
    elif (adapter_dir / "adapter_model.safetensors").exists():
        resume_path = str(adapter_dir.resolve())

    if resume_path:
        print(f"Resuming and accumulating from existing adapter: {resume_path}")
    else:
        print("Training fresh base adapter...")

    config = LocalQLoRAConfig(
        base_model="qwen2.5-coder:3b",
        hf_model_id="Qwen/Qwen2.5-Coder-3B-Instruct",
        dataset_path=str(chunk_file),
        epochs=1.0,
        batch_size=1,
        gradient_accumulation_steps=4,
        max_seq_len=384,
        max_vram_gb=5.2,
        lora_rank=8,
        lora_alpha=16,
        learning_rate=2e-4,
        output_dir=str(adapter_dir),
        output_ollama_model="saleha-v2.6",
        resume_adapter_path=resume_path,
        dry_run=dry_run,
    )

    t0 = time.time()
    trainer = LocalQLoRATrainer(workspace_root=ROOT_DIR)
    result = trainer.train(config)
    elapsed = time.time() - t0

    if result.success:
        print(f"=== Chunk {chunk_num} SUCCESS in {elapsed/60.0:.2f} min ===")
        print(f"Final Train Loss: {result.train_loss}")
        print(f"Peak VRAM: {result.vram_peak_gb:.2f} GB")

        # Update manifest
        completed.add(chunk_num)
        manifest["completed_chunks"] = sorted(list(completed))
        manifest["next_chunk"] = chunk_num + 1
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

        print(f"Manifest updated. Completed chunks: {len(completed)}/{total_chunks}")
        return 0
    else:
        print(f"=== Chunk {chunk_num} FAILED: {result.error} ===")
        return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train 500-sample chunks")
    parser.add_argument("--chunk", type=int, default=0, help="Chunk number to train (0 = next in manifest)")
    parser.add_argument("--next", action="store_true", help="Automatically pick next uncompleted chunk")
    parser.add_argument("--count", type=int, default=1, help="Number of consecutive chunks to train sequentially")
    parser.add_argument("--resume", type=str, default="", help="Specific adapter checkpoint to resume from")
    parser.add_argument("--dry-run", action="store_true", help="Validate pipeline without actual GPU forward pass")
    args = parser.parse_args()

    if args.count > 1:
        for idx in range(args.count):
            print(f"\n=======================================================")
            print(f">>> Running chunk batch {idx+1}/{args.count} <<<")
            print(f"=======================================================")
            cmd = [sys.executable, str(Path(__file__).resolve())]
            if args.chunk > 0 and idx == 0:
                cmd.extend(["--chunk", str(args.chunk)])
            else:
                cmd.append("--next")
            if args.resume:
                cmd.extend(["--resume", args.resume])
            if args.dry_run:
                cmd.append("--dry-run")

            res = subprocess.run(cmd)
            if res.returncode != 0:
                print(f"Chunk batch {idx+1} failed with code {res.returncode}. Stopping.")
                sys.exit(res.returncode)

            if idx + 1 < args.count:
                print("\n[Thermal Guard] Cooling GPU for 60 seconds before next chunk...")
                time.sleep(60)
        print(f"\n=== Completed all {args.count} chunks successfully! ===")
        sys.exit(0)
    else:
        sys.exit(run_chunk_training(
            chunk_num=args.chunk,
            dry_run=args.dry_run,
            resume_from_checkpoint=args.resume,
        ))
