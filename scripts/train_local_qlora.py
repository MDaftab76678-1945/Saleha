"""
Saleha Scripts: Local 6GB VRAM QLoRA Training Runner

Executed under .venv_train (Python 3.11 with torch+cuda+bitsandbytes)
to perform 4-bit NormalFloat QLoRA training on NVIDIA GeForce RTX 3050 Laptop GPU.

Usage:
    .venv_train/Scripts/python scripts/train_local_qlora.py --dry-run
    .venv_train/Scripts/python scripts/train_local_qlora.py --base-model qwen2.5-coder:3b --epochs 1.0
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

# Add repo root to path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from saleha.core.training.local_qlora_trainer import (
    LocalQLoRAConfig,
    LocalQLoRATrainer,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 4-bit NF4 QLoRA on local GPU")
    parser.add_argument("--config-json", type=str, default="", help="JSON serialized LocalQLoRAConfig")
    parser.add_argument("--base-model", type=str, default="qwen2.5-coder:3b")
    parser.add_argument("--epochs", type=float, default=1.0)
    parser.add_argument("--rank", type=int, default=8)
    parser.add_argument("--dataset", type=str, default="", help="Path to JSONL dataset")
    parser.add_argument("--max-samples", type=int, default=0, help="Max samples to train on (0 = all)")
    parser.add_argument("--resume-adapter", type=str, default="", help="Path to checkpoint adapter to continue training from")
    parser.add_argument("--output", type=str, default="models/saleha_qlora_adapter")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.config_json:
        data = json.loads(args.config_json)
        config = LocalQLoRAConfig(**data)
    else:
        config = LocalQLoRAConfig(
            base_model=args.base_model,
            epochs=args.epochs,
            lora_rank=args.rank,
            output_dir=args.output,
            dataset_path=args.dataset if args.dataset else None,
            max_samples=args.max_samples if args.max_samples > 0 else None,
            resume_adapter_path=args.resume_adapter if args.resume_adapter else None,
            dry_run=args.dry_run,
        )

    trainer = LocalQLoRATrainer(workspace_root=ROOT_DIR)
    result = trainer.train(config)

    res_json = json.dumps(asdict(result))
    print(f"SALEHA_QLORA_RESULT:{res_json}")

    if not result.success:
        print(f"ERROR: {result.error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
