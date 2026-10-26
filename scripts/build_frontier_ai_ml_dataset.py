"""
Saleha: 2027 Frontier AI, Machine Learning, Mathematical Reasoning & Code Super-Dataset.

Aggregates from the world's highest quality AI/ML & reasoning corpora:
1. HuggingFaceTB/smoltalk (smol-magpie-ultra) - 409k AI/ML & software architecture
2. mlabonne/FineTome-100k - 100k curated Arxiv ML theory, algorithms & problem solving
3. TIGER-Lab/MathInstruct - 262k discrete math, formal proofs, graph logic
4. bespokelabs/Bespoke-Stratos-17k - DeepSeek-R1 style verified reasoning <think> CoT
5. glaiveai/glaive-code-assistant-v2 - 215k engineering assistants & system design
6. m-a-p/CodeFeedback-Filtered-Instruction - 156k compiler debugging & unit test healing

Saves into datasets/processed/frontier_ai_ml_2027_train.jsonl.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

PROCESSED_DATA_DIR = ROOT_DIR / "datasets" / "processed"


def build_frontier_ai_ml_dataset(samples_per_category: int = 15000) -> dict:
    from datasets import load_dataset

    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    summary = {}
    unified = []

    # 1. Smoltalk (Machine Learning & AI Architecture)
    print("[1/6] Loading HuggingFaceTB/smoltalk (smol-magpie-ultra)...")
    ds_smol = load_dataset("HuggingFaceTB/smoltalk", "smol-magpie-ultra", split="train")
    count_smol = 0
    for row in ds_smol:
        msgs = row.get("messages", [])
        if len(msgs) >= 2:
            u = msgs[0].get("content", "").strip()
            a = msgs[1].get("content", "").strip()
            if u and a:
                unified.append({
                    "source": "smoltalk_ai_ml",
                    "messages": [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
                })
                count_smol += 1
                if count_smol >= samples_per_category:
                    break
    summary["smoltalk_ai_ml"] = count_smol
    print(f"  -> Extracted {count_smol} AI/ML samples from Smoltalk")

    # 2. FineTome (Arxiv ML Theory, Reasoning & Code)
    print("[2/6] Loading mlabonne/FineTome-100k...")
    ds_ft = load_dataset("mlabonne/FineTome-100k", split="train")
    count_ft = 0
    for row in ds_ft:
        convs = row.get("conversations", [])
        if len(convs) >= 2:
            u = convs[0].get("value", "").strip()
            a = convs[1].get("value", "").strip()
            if u and a:
                unified.append({
                    "source": "finetome_ml_theory",
                    "messages": [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
                })
                count_ft += 1
                if count_ft >= samples_per_category:
                    break
    summary["finetome_ml_theory"] = count_ft
    print(f"  -> Extracted {count_ft} ML theory samples from FineTome")

    # 3. MathInstruct (Formal Logic & Mathematical Proofs)
    print("[3/6] Loading TIGER-Lab/MathInstruct...")
    ds_math = load_dataset("TIGER-Lab/MathInstruct", split="train")
    count_math = 0
    for row in ds_math:
        inst = row.get("instruction", "").strip()
        out = row.get("output", "").strip()
        if inst and out:
            unified.append({
                "source": "math_formal_logic",
                "messages": [{"role": "user", "content": inst}, {"role": "assistant", "content": out}]
            })
            count_math += 1
            if count_math >= samples_per_category:
                break
    summary["math_formal_logic"] = count_math
    print(f"  -> Extracted {count_math} Math/Logic samples")

    # 4. Bespoke-Stratos-17k (Deep Reasoning & <think> CoT)
    print("[4/6] Loading bespokelabs/Bespoke-Stratos-17k...")
    ds_stratos = load_dataset("bespokelabs/Bespoke-Stratos-17k", split="train")
    count_stratos = 0
    for row in ds_stratos:
        convs = row.get("conversations", [])
        if len(convs) >= 2:
            u = convs[0].get("value", "").strip()
            a = convs[1].get("value", "").strip()
            if u and a:
                unified.append({
                    "source": "deep_reasoning_cot",
                    "messages": [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
                })
                count_stratos += 1
                if count_stratos >= samples_per_category:
                    break
    summary["deep_reasoning_cot"] = count_stratos
    print(f"  -> Extracted {count_stratos} deep reasoning CoT samples")

    # 5. Glaive Code Assistant v2 (Engineering & System Design)
    print("[5/6] Loading glaiveai/glaive-code-assistant-v2...")
    ds_glaive = load_dataset("glaiveai/glaive-code-assistant-v2", split="train")
    count_glaive = 0
    for row in ds_glaive:
        q = row.get("question", "").strip()
        a = row.get("answer", "").strip()
        if q and a:
            unified.append({
                "source": "glaive_system_design",
                "messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
            })
            count_glaive += 1
            if count_glaive >= samples_per_category:
                break
    summary["glaive_system_design"] = count_glaive
    print(f"  -> Extracted {count_glaive} system design samples")

    # 6. CodeFeedback (Bug Fixing & Compiler Error Correction)
    print("[6/6] Loading m-a-p/CodeFeedback-Filtered-Instruction...")
    ds_feedback = load_dataset("m-a-p/CodeFeedback-Filtered-Instruction", split="train")
    count_fb = 0
    for row in ds_feedback:
        q = row.get("query", "").strip()
        a = row.get("answer", "").strip()
        if q and a:
            unified.append({
                "source": "code_debugging_feedback",
                "messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
            })
            count_fb += 1
            if count_fb >= samples_per_category:
                break
    summary["code_debugging_feedback"] = count_fb
    print(f"  -> Extracted {count_fb} debugging feedback samples")

    # Save to disk
    out_file = PROCESSED_DATA_DIR / "frontier_ai_ml_2027_train.jsonl"
    with open(out_file, "w", encoding="utf-8") as f:
        for item in unified:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    summary["total_samples"] = len(unified)
    summary["output_file"] = str(out_file)
    print(f"\n[DONE] Successfully unified {len(unified)} 2027 Frontier AI/ML samples to {out_file}")
    return summary


if __name__ == "__main__":
    build_frontier_ai_ml_dataset()
