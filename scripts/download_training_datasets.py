"""
Saleha: Frontier Multi-Source Coding & Reasoning Dataset Downloader.

Downloads and formats the top 6 open-source coding & reasoning datasets:
1. sahil2801/CodeAlpaca-20k (Clean Python instructions)
2. nickrosh/Evol-Instruct-Code-80k-v1 (Complex algorithms & edge cases)
3. ise-uiuc/Magicoder-OSS-Instruct-75K (OSS-grounded code synthesis)
4. glaiveai/glaive-code-assistant-v2 (Real-world programming assistant dialogues)
5. m-a-p/CodeFeedback-Filtered-Instruction (Compiler feedback & error correction)
6. bespokelabs/Bespoke-Stratos-17k (DeepSeek-R1 style verified reasoning <think> CoT)

Unifies samples into datasets/processed/unified_frontier_code_train.jsonl.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

RAW_DATA_DIR = ROOT_DIR / "datasets" / "raw"
PROCESSED_DATA_DIR = ROOT_DIR / "datasets" / "processed"


def download_and_curate_datasets(max_per_dataset: int = 20000) -> dict:
    from datasets import load_dataset

    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)

    summary = {}
    unified_samples = []

    # 1. CodeAlpaca 20k
    print("[1/6] Downloading sahil2801/CodeAlpaca-20k...")
    ds_alpaca = load_dataset("sahil2801/CodeAlpaca-20k", split="train")
    alpaca_count = 0
    for row in ds_alpaca:
        instruction = row.get("instruction", "").strip()
        inp = row.get("input", "").strip()
        output = row.get("output", "").strip()
        if not instruction or not output:
            continue
        prompt = f"{instruction}\n\nInput:\n{inp}" if inp else instruction
        unified_samples.append({
            "source": "code_alpaca_20k",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": output},
            ]
        })
        alpaca_count += 1
        if alpaca_count >= max_per_dataset:
            break
    summary["code_alpaca"] = alpaca_count
    print(f"  -> Extracted {alpaca_count} CodeAlpaca samples")

    # 2. Evol-Instruct 80k
    print("[2/6] Downloading nickrosh/Evol-Instruct-Code-80k-v1...")
    ds_evol = load_dataset("nickrosh/Evol-Instruct-Code-80k-v1", split="train")
    evol_count = 0
    for row in ds_evol:
        instruction = row.get("instruction", "").strip()
        output = row.get("output", "").strip()
        if not instruction or not output:
            continue
        unified_samples.append({
            "source": "evol_instruct_80k",
            "messages": [
                {"role": "user", "content": instruction},
                {"role": "assistant", "content": output},
            ]
        })
        evol_count += 1
        if evol_count >= max_per_dataset:
            break
    summary["evol_instruct"] = evol_count
    print(f"  -> Extracted {evol_count} Evol-Instruct samples")

    # 3. Magicoder 75k
    print("[3/6] Downloading ise-uiuc/Magicoder-OSS-Instruct-75K...")
    ds_magic = load_dataset("ise-uiuc/Magicoder-OSS-Instruct-75K", split="train")
    magic_count = 0
    for row in ds_magic:
        problem = row.get("problem", "").strip()
        solution = row.get("solution", "").strip()
        if not problem or not solution:
            continue
        unified_samples.append({
            "source": "magicoder_oss_75k",
            "messages": [
                {"role": "user", "content": problem},
                {"role": "assistant", "content": solution},
            ]
        })
        magic_count += 1
        if magic_count >= max_per_dataset:
            break
    summary["magicoder"] = magic_count
    print(f"  -> Extracted {magic_count} Magicoder samples")

    # 4. Glaive Code Assistant v2 (215k)
    print("[4/6] Downloading glaiveai/glaive-code-assistant-v2...")
    ds_glaive = load_dataset("glaiveai/glaive-code-assistant-v2", split="train")
    glaive_count = 0
    for row in ds_glaive:
        q = row.get("question", "").strip()
        a = row.get("answer", "").strip()
        if not q or not a:
            continue
        unified_samples.append({
            "source": "glaive_code_v2",
            "messages": [
                {"role": "user", "content": q},
                {"role": "assistant", "content": a},
            ]
        })
        glaive_count += 1
        if glaive_count >= max_per_dataset:
            break
    summary["glaive_code"] = glaive_count
    print(f"  -> Extracted {glaive_count} Glaive Code samples")

    # 5. CodeFeedback Filtered Instruction (156k)
    print("[5/6] Downloading m-a-p/CodeFeedback-Filtered-Instruction...")
    ds_feedback = load_dataset("m-a-p/CodeFeedback-Filtered-Instruction", split="train")
    feedback_count = 0
    for row in ds_feedback:
        q = row.get("query", "").strip()
        a = row.get("answer", "").strip()
        if not q or not a:
            continue
        unified_samples.append({
            "source": "code_feedback",
            "messages": [
                {"role": "user", "content": q},
                {"role": "assistant", "content": a},
            ]
        })
        feedback_count += 1
        if feedback_count >= max_per_dataset:
            break
    summary["code_feedback"] = feedback_count
    print(f"  -> Extracted {feedback_count} CodeFeedback samples")

    # 6. Bespoke Stratos Reasoning CoT (16.7k)
    print("[6/6] Downloading bespokelabs/Bespoke-Stratos-17k...")
    ds_stratos = load_dataset("bespokelabs/Bespoke-Stratos-17k", split="train")
    stratos_count = 0
    for row in ds_stratos:
        convs = row.get("conversations", [])
        if len(convs) >= 2:
            u = convs[0].get("value", "").strip()
            a = convs[1].get("value", "").strip()
            if u and a:
                unified_samples.append({
                    "source": "bespoke_stratos_cot",
                    "messages": [
                        {"role": "user", "content": u},
                        {"role": "assistant", "content": a},
                    ]
                })
                stratos_count += 1
                if stratos_count >= max_per_dataset:
                    break
    summary["stratos_reasoning"] = stratos_count
    print(f"  -> Extracted {stratos_count} Stratos reasoning CoT samples")

    # Save unified training dataset
    out_file = PROCESSED_DATA_DIR / "unified_frontier_code_train.jsonl"
    with open(out_file, "w", encoding="utf-8") as f:
        for item in unified_samples:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    summary["total_samples"] = len(unified_samples)
    summary["output_file"] = str(out_file)
    print(f"\n[DONE] Unified {len(unified_samples)} frontier samples saved to {out_file}")
    return summary


if __name__ == "__main__":
    download_and_curate_datasets()
