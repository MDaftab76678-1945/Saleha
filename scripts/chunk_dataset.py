"""
Saleha: Dataset Chunker (500-sample chunks)

Splits large JSONL datasets into manageable 500-sample chunks
for iterative, step-by-step QLoRA training and checkpointing.
"""

from __future__ import annotations

import json
from pathlib import Path


def split_into_chunks(
    input_file: Path,
    output_dir: Path,
    chunk_size: int = 500,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.json"

    # Load existing manifest if present to preserve completion state
    completed = []
    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                old_m = json.load(f)
                completed = old_m.get("completed_chunks", [])
        except Exception:
            pass

    chunk_idx = 1
    current_chunk_samples = []
    total_samples = 0

    print(f"Reading {input_file} and splitting into {chunk_size}-sample chunks...")

    with open(input_file, "r", encoding="utf-8") as fin:
        for line in fin:
            if not line.strip():
                continue
            current_chunk_samples.append(line)
            total_samples += 1

            if len(current_chunk_samples) >= chunk_size:
                chunk_file = output_dir / f"chunk_{chunk_idx:04d}.jsonl"
                with open(chunk_file, "w", encoding="utf-8") as fout:
                    fout.writelines(current_chunk_samples)
                current_chunk_samples = []
                chunk_idx += 1

    # Remaining samples in final chunk
    if current_chunk_samples:
        chunk_file = output_dir / f"chunk_{chunk_idx:04d}.jsonl"
        with open(chunk_file, "w", encoding="utf-8") as fout:
            fout.writelines(current_chunk_samples)
        total_chunks = chunk_idx
    else:
        total_chunks = chunk_idx - 1

    manifest = {
        "source_file": str(input_file),
        "total_samples": total_samples,
        "chunk_size": chunk_size,
        "total_chunks": total_chunks,
        "completed_chunks": completed,
        "next_chunk": 1 if not completed else max(completed) + 1,
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Created {total_chunks} chunks ({total_samples} total samples) in {output_dir}")
    return manifest


if __name__ == "__main__":
    src = Path("datasets/processed/saleha_full_corpus_206k.jsonl")
    dst = Path("datasets/chunks")
    split_into_chunks(src, dst, chunk_size=500)
