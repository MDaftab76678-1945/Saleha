from __future__ import annotations

import pytest

pytest.importorskip("torch")
pytest.importorskip("z3")

import torch
import torch.nn as nn

from saleha.core.training.self_healing_forge import (
    SelfHealingWeightForge,
    synthesize_z3_counterexamples,
    verify_repair_in_subprocess,
)


def test_z3_counterexample_synthesis() -> None:
    cexs = synthesize_z3_counterexamples(
        error_msg="IndexError: pop from empty list on eval_expr('2 * (3 + -4)')",
        broken_code="def eval_expr(s): return stack.pop()",
    )
    domains = {c.domain for c in cexs}
    assert "unary_arithmetic" in domains
    assert "nested_index_bounds" in domains
    assert all(c.inputs for c in cexs)


def test_verify_repair_in_subprocess_rejects_bad_and_accepts_good() -> None:
    broken = "def add(a, b):\n    return a - b\n"
    fixed = "def add(a, b):\n    return a + b\n"
    tests = "assert add(2, 3) == 5\nassert add(-1, 4) == 3\n"

    ok_good, err_good = verify_repair_in_subprocess(broken, fixed, tests)
    assert ok_good is True and err_good == ""

    ok_bad, _ = verify_repair_in_subprocess(broken, broken, tests)
    assert ok_bad is False

    ok_nondisc, _ = verify_repair_in_subprocess(fixed, fixed, tests)
    assert ok_nondisc is False


def test_verify_repair_in_subprocess_timeout_returns_false() -> None:
    broken = "def f():\n    return 2\n"
    hanging = "def f():\n    while True:\n        pass\n"
    ok, err = verify_repair_in_subprocess(broken, hanging, "assert f() == 1\n", timeout_sec=0.5)
    assert ok is False
    assert "timed out" in err


def test_self_healing_weight_forge_end_to_end() -> None:
    torch.manual_seed(21)
    broken = (
        "def eval_unary(nums):\n"
        "    return sum(nums)\n"
    )
    repaired = (
        "def eval_unary(nums):\n"
        "    return -sum(abs(x) for x in nums if x < 0) + sum(x for x in nums if x >= 0)\n"
    )
    tests = "assert eval_unary([3, -4]) == -1\nassert eval_unary([-5]) == -5\n"
    # Note: make broken genuinely fail by giving a wrong formula
    broken_wrong = "def eval_unary(nums):\n    return sum(abs(x) for x in nums)\n"

    emb = nn.Embedding(256, 32)
    layer = nn.Linear(32, 32)
    head = nn.Linear(32, 256, bias=False)
    model = nn.ModuleList([emb, layer, head])

    def backbone(ids: torch.Tensor) -> torch.Tensor:
        return torch.tanh(layer(emb(ids)))

    forge = SelfHealingWeightForge(char_budget=800, tile_size=16)
    prompt_txt, cexs = forge.build_repair_prompt_pair(
        broken_code=broken_wrong,
        repaired_code=repaired,
        error_msg="AssertionError: eval_unary([3, -4]) == -1",
        target_symbol="eval_unary",
    )
    assert len(cexs) >= 1
    assert "[VERIFIED REPAIR]" in prompt_txt

    receipt = forge.forge_weights(
        model=model,
        backbone_fn=backbone,
        lm_head=head,
        token_ids=None,
        broken_code=broken_wrong,
        repaired_code=repaired,
        test_suite=tests,
        error_msg="AssertionError: eval_unary([3, -4]) == -1",
        steps=6,
        muon_lr=0.02,
        adamw_lr=2e-3,
    )
    assert receipt.verified_fix is True
    assert receipt.counterexamples_found >= 1
    assert receipt.steps_run == 6
    assert receipt.after_loss < receipt.before_loss
