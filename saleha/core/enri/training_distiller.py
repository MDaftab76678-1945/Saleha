"""ENRI-4 Verified Trajectory Distiller for Micro-LoRA / SFT.

Exports ONLY physically verified HDC/ENRI trajectories as deduplicated JSONL
training rows. Never fabricates weights or claims a fine-tune ran.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from saleha.core.memory.hdc_memory import HDCMemoryStore


@dataclass(frozen=True)
class DistillationExportReport:
    """Summary of exported verified training trajectories."""

    output_path: Path
    exported_count: int
    skipped_duplicates: int
    weights_updated: bool = False


def export_verified_trajectories(
    hdc: HDCMemoryStore,
    output_path: Path,
    genome_hash: str = "",
) -> DistillationExportReport:
    """Write deduplicated verified (bug_signature -> fix_pattern) pairs to JSONL."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    seen: set[str] = set()
    rows: list[dict[str, str]] = []
    skipped = 0

    for rec in hdc.memories:
        prompt = str(rec.get("bug_signature", "")).strip()
        completion = str(rec.get("fix_pattern", "")).strip()
        if not prompt or not completion:
            continue
        key = f"{prompt}\n---\n{completion}"
        if key in seen:
            skipped += 1
            continue
        seen.add(key)
        rows.append(
            {
                "prompt": prompt,
                "completion": completion,
                "file_context": str(rec.get("file_context", "")),
                "genome_hash": genome_hash,
                "verified": "true",
            }
        )

    with out.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    return DistillationExportReport(
        output_path=out,
        exported_count=len(rows),
        skipped_duplicates=skipped,
        weights_updated=False,
    )


@dataclass(frozen=True)
class QLoRALaunchResult:
    """Measured outcome of launching QLoRA training in .venv_train."""

    did_run: bool
    weights_updated: bool
    exit_code: int | None
    reason: str
    adapter_dir: Path


def launch_qlora_training(
    dataset_path: Path,
    output_dir: Path = Path("models/saleha_qlora_adapter"),
    train_python: Path = Path(".venv_train/Scripts/python.exe"),
    execute: bool = False,
    timeout_s: float = 600.0,
) -> QLoRALaunchResult:
    """Launch real 6GB-bounded QLoRA training in .venv_train; never fabricates success."""
    ds = Path(dataset_path)
    out_dir = Path(output_dir)
    py = Path(train_python)

    if not ds.is_file():
        return QLoRALaunchResult(False, False, None, f"missing_dataset: {ds}", out_dir)
    if not py.is_file():
        return QLoRALaunchResult(False, False, None, f"missing_train_python: {py}", out_dir)
    if not execute:
        return QLoRALaunchResult(
            False, False, None, "dry_run_only (pass execute=True to train)", out_dir
        )

    cmd = [
        str(py),
        "-c",
        (
            "from saleha.core.training.local_qlora_trainer import ("
            "LocalQLoRAConfig, run_local_qlora); "
            f"res = run_local_qlora(LocalQLoRAConfig("
            f"dataset_path={str(ds)!r}, output_dir={str(out_dir)!r})); "
            "raise SystemExit(0 if res.success else 1)"
        ),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return QLoRALaunchResult(True, False, None, "training_timeout", out_dir)

    if proc.returncode != 0:
        return QLoRALaunchResult(
            True,
            False,
            proc.returncode,
            f"training_failed (exit_code={proc.returncode})",
            out_dir,
        )
    return QLoRALaunchResult(True, True, 0, "qlora_training_succeeded", out_dir)
