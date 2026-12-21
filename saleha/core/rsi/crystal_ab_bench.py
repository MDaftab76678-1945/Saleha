"""Real local Ollama A/B benchmark for Crystal Core v1.0 (baseline vs crystal).

Uses a mixed stream of 16 parametric Python tasks (4 families x 4 disjoint values,
with strictly disjoint probe_params) + 8 novel one-off Python tasks (no template
reuse possible), all verified by the real isolated Python subprocess oracle.

Honors OLLAMA_HOST normalization via `saleha.core.platform.ollama_endpoint.ollama_base_url`.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import json
import random
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from saleha.core.platform.ollama_endpoint import ollama_base_url
from saleha.core.rsi.crystal_engine import CrystalEngine, LLMClient, RuleStore, TaskRecord, TaskSpec


def _clamp_harness(p: Dict[str, int]) -> str:
    hi = p["LIMIT"]
    return (
        f"assert clamp_val(-5) == 0\n"
        f"assert clamp_val(0) == 0\n"
        f"assert clamp_val({hi - 1}) == {hi - 1}\n"
        f"assert clamp_val({hi}) == {hi}\n"
        f"assert clamp_val({hi + 17}) == {hi}\n"
    )


def _align_harness(p: Dict[str, int]) -> str:
    a = p["ALIGN"]
    return (
        f"assert align_up(0) == 0\n"
        f"assert align_up(1) == {a}\n"
        f"assert align_up({a}) == {a}\n"
        f"assert align_up({a + 1}) == {a * 2}\n"
        f"assert align_up({a * 5 + 3}) == {a * 6}\n"
    )


def _ring_harness(p: Dict[str, int]) -> str:
    c = p["CAP"]
    return (
        f"assert ring_advance(0, 1) == 1\n"
        f"assert ring_advance({c - 1}, 1) == 0\n"
        f"assert ring_advance({c - 1}, 3) == 2\n"
        f"assert ring_advance(2, {c * 4 + 1}) == 3\n"
    )


def _mask_harness(p: Dict[str, int]) -> str:
    b = p["BITS"]
    m = (1 << b) - 1
    return (
        f"assert mask_bits(0) == 0\n"
        f"assert mask_bits({m}) == {m}\n"
        f"assert mask_bits({m + 1}) == 0\n"
        f"assert mask_bits((1 << 24) - 1) == {m}\n"
    )


def _novel_task(tid: str, fam: str, schema: str, prompt: str, harness: str) -> TaskSpec:
    return TaskSpec(
        task_id=tid,
        lang="python",
        family=fam,
        contract_version=1,
        port_schema=schema,
        params={},
        probe_params=[],
        prompt=prompt,
        make_harness=lambda _p, body=harness: body,
    )


def build_python_stream(seed: int = 42) -> List[TaskSpec]:
    tasks: List[TaskSpec] = []

    for lim in (4, 10, 25, 60):
        tasks.append(
            TaskSpec(
                f"py_clamp_{lim}",
                "python",
                "clamp_val",
                1,
                "int->int",
                {"LIMIT": lim},
                [{"LIMIT": 7}, {"LIMIT": 13}],
                f"Define `def clamp_val(x: int) -> int:` returning `x` clamped to `[0, {lim}]`.",
                _clamp_harness,
            )
        )
    for align in (4, 8, 32, 64):
        tasks.append(
            TaskSpec(
                f"py_align_{align}",
                "python",
                "align_up",
                1,
                "int->int",
                {"ALIGN": align},
                [{"ALIGN": 16}, {"ALIGN": 128}],
                f"Define `def align_up(x: int) -> int:` rounding non-negative `x` up to the nearest multiple of power-of-two `{align}`.",
                _align_harness,
            )
        )
    for cap in (4, 16, 32, 64):
        tasks.append(
            TaskSpec(
                f"py_ring_{cap}",
                "python",
                "ring_advance",
                1,
                "int,int->int",
                {"CAP": cap},
                [{"CAP": 8}, {"CAP": 128}],
                f"Define `def ring_advance(idx: int, step: int) -> int:` returning `(idx + step) % {cap}`.",
                _ring_harness,
            )
        )
    for bits in (4, 8, 12, 16):
        tasks.append(
            TaskSpec(
                f"py_mask_{bits}",
                "python",
                "mask_bits",
                1,
                "int->int",
                {"BITS": bits},
                [{"BITS": 5}, {"BITS": 11}],
                f"Define `def mask_bits(x: int) -> int:` keeping only the lowest `{bits}` bits of `x` (`x & ((1 << {bits}) - 1)`).",
                _mask_harness,
            )
        )

    tasks.extend(
        [
            _novel_task(
                "novel_popcount",
                "popcount_int",
                "int->int",
                "Define `def popcount_int(n: int) -> int:` returning the number of set 1-bits in non-negative `n`.",
                "assert popcount_int(0) == 0\nassert popcount_int(15) == 4\nassert popcount_int(0xF0F) == 8\n",
            ),
            _novel_task(
                "novel_absdiff",
                "abs_diff",
                "int,int->int",
                "Define `def abs_diff(a: int, b: int) -> int:` returning `abs(a - b)`.",
                "assert abs_diff(10, 3) == 7\nassert abs_diff(3, 10) == 7\nassert abs_diff(-2, 5) == 7\n",
            ),
            _novel_task(
                "novel_pow2",
                "is_pow2",
                "int->bool",
                "Define `def is_pow2(n: int) -> bool:` returning True iff `n` is a positive power of two.",
                "assert is_pow2(0) is False\nassert is_pow2(1) is True\nassert is_pow2(6) is False\nassert is_pow2(1024) is True\n",
            ),
            _novel_task(
                "novel_xor",
                "xor_checksum",
                "list->int",
                "Define `def xor_checksum(data: list[int]) -> int:` returning XOR fold of all ints (0 if empty).",
                "assert xor_checksum([]) == 0\nassert xor_checksum([1, 2, 3]) == 0\nassert xor_checksum([0xAA, 0x55, 0x0F]) == 0xF0\n",
            ),
            _novel_task(
                "novel_gcd",
                "gcd_int",
                "int,int->int",
                "Define `def gcd_int(a: int, b: int) -> int:` returning the greatest common divisor.",
                "assert gcd_int(48, 18) == 6\nassert gcd_int(0, 7) == 7\nassert gcd_int(13, 17) == 1\n",
            ),
            _novel_task(
                "novel_nibbles",
                "pack_nibbles",
                "int,int->int",
                "Define `def pack_nibbles(hi: int, lo: int) -> int:` packing lower 4 bits of `hi` into bits 7:4 and lower 4 bits of `lo` into bits 3:0.",
                "assert pack_nibbles(0xFA, 0x93) == 0xA3\nassert pack_nibbles(0, 0) == 0\n",
            ),
            _novel_task(
                "novel_revwords",
                "reverse_words",
                "str->str",
                "Define `def reverse_words(s: str) -> str:` splitting on whitespace and joining words in reverse order with single spaces.",
                "assert reverse_words('a b  c') == 'c b a'\nassert reverse_words('') == ''\n",
            ),
            _novel_task(
                "novel_uniqsort",
                "unique_sorted",
                "list->list",
                "Define `def unique_sorted(xs: list[int]) -> list[int]:` returning sorted unique integers.",
                "assert unique_sorted([3, 1, 2, 1, 3]) == [1, 2, 3]\nassert unique_sorted([]) == []\n",
            ),
        ]
    )
    rng = random.Random(seed)
    rng.shuffle(tasks)
    return tasks


def summarize_records(records: List[TaskRecord], window: int = 6) -> Dict[str, Any]:
    windows: List[Dict[str, Any]] = []
    for start in range(0, len(records), window):
        chunk = records[start : start + window]
        n = len(chunk)
        windows.append(
            {
                "window": f"{start + 1:02d}-{start + n:02d}",
                "passed": sum(r.passed for r in chunk),
                "n": n,
                "hits": sum(r.tier == "TIER_A_HIT" for r in chunk),
                "b1_fixes": sum(r.tier_b1_fixes for r in chunk),
                "false_promotions": sum(r.false_promotion for r in chunk),
                "llm_calls": sum(r.llm_calls for r in chunk),
                "avg_tokens": round(sum(r.total_tokens for r in chunk) / n, 1),
            }
        )
    tot_tokens = sum(r.total_tokens for r in records)
    tot_llm = sum(r.llm_calls for r in records)
    tot_time_s = round(sum(r.oracle_ms + r.llm_ms for r in records) / 1000.0, 2)
    return {
        "tasks": len(records),
        "passed": sum(r.passed for r in records),
        "tier_a_hits": sum(r.tier == "TIER_A_HIT" for r in records),
        "b1_fixes": sum(r.tier_b1_fixes for r in records),
        "b1_lemmas_learned": sum(r.b1_lemmas_learned for r in records),
        "rules_promoted": sum(r.promoted_new_rule for r in records),
        "false_promotions": sum(r.false_promotion for r in records),
        "total_llm_calls": tot_llm,
        "total_tokens": tot_tokens,
        "total_time_s": tot_time_s,
        "windows": windows,
    }


def _warmup_ollama(endpoint: str, model: str) -> None:
    """Discards one tiny generation so cold VRAM model loading never biases mode timings."""
    with contextlib.suppress(OSError, RuntimeError):
        LLMClient("ollama", endpoint, model, timeout_s=90).generate("Reply with ok")


def run_ab_benchmark(
    model: str,
    endpoint: str,
    seed: int = 42,
    k_max: int = 3,
    out_dir: Path | None = None,
    include_ast_mode: bool = False,
) -> Dict[str, Any]:
    tasks = build_python_stream(seed=seed)
    _warmup_ollama(endpoint, model)
    results: Dict[str, Any] = {"model": model, "endpoint": endpoint, "seed": seed, "warmed_up": True}
    modes = ("baseline", "crystal", "crystal_ast") if include_ast_mode else ("baseline", "crystal")

    for mode in modes:
        with tempfile.TemporaryDirectory(prefix=f"crystal_ab_{mode}_") as tmp:
            db_path = Path(tmp) / f"{mode}.sqlite"
            store = RuleStore(db_path)
            try:
                llm = LLMClient("ollama", endpoint, model, timeout_s=90)
                is_crystal = mode != "baseline"
                engine = CrystalEngine(
                    llm,
                    store,
                    k_max=k_max,
                    enable_tier_b1=is_crystal,
                    enable_ast_lifting=(mode == "crystal_ast"),
                )
                recs: List[TaskRecord] = []
                for idx, task in enumerate(tasks, 1):
                    rec = engine.solve_task(task, enable_crystallization=is_crystal)
                    recs.append(rec)
                    print(
                        f"[{mode:<11}] [{idx:02d}/{len(tasks)}] {rec.task_id:<16} "
                        f"tier={rec.tier:<10} pass={int(rec.passed)} tok={rec.total_tokens:<5} "
                        f"llm={rec.llm_calls} b1={rec.tier_b1_fixes} promo={int(rec.promoted_new_rule)} "
                        f"fp={int(rec.false_promotion)}",
                        flush=True,
                    )
                if out_dir is not None:
                    out_dir.mkdir(parents=True, exist_ok=True)
                    jpath = out_dir / f"{mode}.jsonl"
                    jpath.write_text(
                        "\n".join(json.dumps(dataclasses.asdict(r)) for r in recs) + "\n",
                        encoding="utf-8",
                    )
                results[mode] = summarize_records(recs)
            finally:
                store.close()

    base_tok = max(1, results["baseline"]["total_tokens"])
    base_llm = max(1, results["baseline"]["total_llm_calls"])
    results["delta"] = {
        "token_reduction_pct": round((1.0 - results["crystal"]["total_tokens"] / base_tok) * 100.0, 2),
        "llm_call_reduction_pct": round((1.0 - results["crystal"]["total_llm_calls"] / base_llm) * 100.0, 2),
        "time_saved_s": round(results["baseline"]["total_time_s"] - results["crystal"]["total_time_s"], 2),
    }
    if "crystal_ast" in results:
        results["delta_ast"] = {
            "token_reduction_pct": round((1.0 - results["crystal_ast"]["total_tokens"] / base_tok) * 100.0, 2),
            "llm_call_reduction_pct": round((1.0 - results["crystal_ast"]["total_llm_calls"] / base_llm) * 100.0, 2),
            "time_saved_s": round(results["baseline"]["total_time_s"] - results["crystal_ast"]["total_time_s"], 2),
        }
    if out_dir is not None:
        (out_dir / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5-coder:3b")
    ap.add_argument("--endpoint", default="")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--k-max", type=int, default=3)
    ap.add_argument("--out-dir", default="scratch/crystal_ab")
    ap.add_argument("--three-way", action="store_true", help="Compare baseline vs crystal vs crystal_ast")
    args = ap.parse_args()

    endpoint = args.endpoint or f"{ollama_base_url()}/api/generate"
    summary = run_ab_benchmark(
        model=args.model,
        endpoint=endpoint,
        seed=args.seed,
        k_max=args.k_max,
        out_dir=Path(args.out_dir),
        include_ast_mode=args.three_way,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
