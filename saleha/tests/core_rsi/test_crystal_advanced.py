"""Ground-truth tests for AST derived lifting, anti-unification, mutation rigor, and Merkle proofs."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from saleha.core.rsi.crystal_advanced import (
    anti_unify_two_solutions,
    build_merkle_proof,
    canonical_ast_hash,
    compute_merkle_root,
    compute_mutation_score,
    detect_overfit_branches,
    leaf_hash,
    lift_constants_with_derived,
    verify_merkle_proof,
)
from saleha.core.rsi.crystal_engine import CrystalEngine, RuleStore, TaskSpec, render_template


def test_derived_ast_lifter_solves_align_up_zero_llm() -> None:
    code = "def align_up(x):\n    return (x + 7) & ~7\n"
    tmpl = lift_constants_with_derived(code, {"ALIGN": 8})
    assert tmpl is not None
    assert "@@ALIGN@@ - 1" in tmpl

    rendered_32 = render_template(tmpl, {"ALIGN": 32})
    assert rendered_32 is not None
    check = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            rendered_32 + "\nassert align_up(0) == 0\nassert align_up(1) == 32\nassert align_up(33) == 64\n",
        ],
        capture_output=True,
        text=True,
        shell=False,
        timeout=5,
    )
    assert check.returncode == 0, check.stderr


def test_plotkin_anti_unify_two_solutions_infers_bitmask_and_offset() -> None:
    c8 = "def align_up(x):\n    return (x + 7) & ~7\n"
    c32 = "def align_up(x):\n    return (x + 31) & ~31\n"
    lgg = anti_unify_two_solutions(c8, {"ALIGN": 8}, c32, {"ALIGN": 32}, "ALIGN")
    assert lgg is not None
    assert "(@@ALIGN@@ - 1)" in lgg

    m4 = "def mask_bits(x):\n    return x & 15\n"
    m8 = "def mask_bits(x):\n    return x & 255\n"
    lgg_mask = anti_unify_two_solutions(m4, {"BITS": 4}, m8, {"BITS": 8}, "BITS")
    assert lgg_mask is not None
    assert "((1 << @@BITS@@) - 1)" in lgg_mask


def test_canonical_ast_hash_deduplicates_renamed_locals_and_docstrings() -> None:
    a = 'def f(x):\n    """Doc A."""\n    total = x + 1\n    return total\n'
    b = 'def f(value):\n    """Completely different doc."""\n    acc = value + 1\n    return acc\n'
    c = "def f(x):\n    return x + 2\n"
    assert canonical_ast_hash(a) == canonical_ast_hash(b)
    assert canonical_ast_hash(a) != canonical_ast_hash(c)


def test_overfit_branch_detector_and_mutation_rigor() -> None:
    cheater = "def align_up(x):\n    if x == 8:\n        return 8\n    return x\n"
    warnings = detect_overfit_branches(cheater, {"ALIGN": 8})
    assert len(warnings) == 1

    good = "def add(a, b):\n    return a + b\n"

    def oracle(src: str) -> bool:
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                src + "\nassert add(2, 3) == 5\nassert add(-1, 4) == 3\n",
            ],
            capture_output=True,
            text=True,
            shell=False,
            timeout=5,
        )
        return proc.returncode == 0

    rigor = compute_mutation_score(good, oracle)
    assert rigor.mutants_generated == 1
    assert rigor.mutants_killed == 1
    assert rigor.mutation_score == 1.0


def test_merkle_inclusion_proof_and_tamper_rejection() -> None:
    items = [
        {"sig": "a", "tmpl": "return @@X@@"},
        {"sig": "b", "tmpl": "return @@Y@@"},
        {"sig": "c", "tmpl": "return @@Z@@"},
    ]
    leaves = [leaf_hash(it) for it in items]
    root = compute_merkle_root(leaves)
    proof = build_merkle_proof(leaves, 1)
    assert verify_merkle_proof(leaves[1], proof, root) is True
    assert verify_merkle_proof(leaf_hash({"sig": "b", "tmpl": "tampered"}), proof, root) is False


def test_crystal_engine_ast_lifting_promotes_with_zero_extra_llm_call(tmp_path: Path) -> None:
    class _OneShotProposer:
        def __init__(self) -> None:
            self.calls = 0

        def generate(self, prompt: str) -> tuple[str, int, int, float]:
            self.calls += 1
            return "```python\ndef align_up(x):\n    return (x + 7) & ~7\n```", 60, 20, 1.0

    def _align_tb(p: dict[str, int]) -> str:
        a = p["ALIGN"]
        return f"assert align_up(0) == 0\nassert align_up(1) == {a}\nassert align_up({a + 1}) == {a * 2}\n"

    store = RuleStore(tmp_path / "ast_lift.sqlite")
    try:
        proposer = _OneShotProposer()
        eng = CrystalEngine(proposer, store, enable_ast_lifting=True)
        t1 = TaskSpec("a8", "python", "align_up", 1, "int->int", {"ALIGN": 8}, [{"ALIGN": 16}, {"ALIGN": 64}], "align", _align_tb)
        r1 = eng.solve_task(t1)
        assert r1.passed is True
        assert r1.promoted_new_rule is True
        # Only 1 LLM call total (zero Tier C LLM call!).
        assert r1.llm_calls == 1

        # Second unseen parameter hits Tier A at 0 tokens!
        t2 = TaskSpec("a32", "python", "align_up", 1, "int->int", {"ALIGN": 32}, [], "align", _align_tb)
        r2 = eng.solve_task(t2)
        assert r2.tier == "TIER_A_HIT"
        assert r2.llm_calls == 0
        assert r2.total_tokens == 0
    finally:
        store.close()
