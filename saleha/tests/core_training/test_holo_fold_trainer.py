from __future__ import annotations

import pytest

pytest.importorskip("torch")

import torch
import torch.nn as nn
import torch.nn.functional as F

from saleha.core.training.holo_fold_trainer import (
    ASTScopeFolder,
    HoloStateWindowStepper,
    tiled_lm_head_loss,
)


def test_tiled_lm_head_loss_matches_full_ce_gradients() -> None:
    torch.manual_seed(123)
    bsz, seqlen, dim, vocab = 2, 23, 32, 97
    h_ref = torch.randn(bsz, seqlen, dim, requires_grad=True)
    h_tile = h_ref.detach().clone().requires_grad_(True)

    head_ref = nn.Linear(dim, vocab, bias=False)
    head_tile = nn.Linear(dim, vocab, bias=False)
    with torch.no_grad():
        head_tile.weight.copy_(head_ref.weight)

    labels = torch.randint(0, vocab, (bsz, seqlen))
    labels[:, :3] = -100  # test masked prefix handling too

    logits_ref = head_ref(h_ref)[:, :-1, :].reshape(-1, vocab)
    loss_ref = F.cross_entropy(logits_ref.float(), labels[:, 1:].reshape(-1), ignore_index=-100)
    loss_ref.backward()

    loss_tile = tiled_lm_head_loss(h_tile, head_tile, labels, tile_size=7)
    loss_tile.backward()

    assert torch.allclose(loss_tile, loss_ref, atol=1e-5)
    assert h_tile.grad is not None and h_ref.grad is not None
    assert torch.allclose(h_tile.grad, h_ref.grad, atol=1e-4)
    assert head_tile.weight.grad is not None and head_ref.weight.grad is not None
    assert torch.allclose(head_tile.weight.grad, head_ref.weight.grad, atol=1e-4)


def test_ast_scope_folder_preserves_target_and_folds_unrelated() -> None:
    src = (
        "import math\n"
        "from typing import List\n\n"
        "def unused_heavy_helper(items: List[int]) -> int:\n"
        "    \"\"\"Compute noisy weighted polynomial across array.\"\"\"\n"
        + "\n".join(f"    x_{i} = sum(v * {i + 1} for v in items)" for i in range(25))
        + "\n    return x_0\n\n"
        "def another_helper(n: int) -> float:\n"
        + "\n".join(f"    y_{i} = math.sqrt(abs(n) + {i + 1})" for i in range(20))
        + "\n    return y_0\n\n"
        "def target_solver(a: int, b: int) -> int:\n"
        "    return a * a + b * b\n"
    )
    res = ASTScopeFolder.fold_source(src, target_symbol="target_solver", char_budget=750)
    assert res.folded_chars <= 750
    assert res.compression_ratio > 2.0
    assert "import math" in res.folded_text
    assert "def target_solver(a: int, b: int) -> int:" in res.folded_text
    assert "return a * a + b * b" in res.folded_text
    assert "unused_heavy_helper" in res.folded_symbols


def test_ast_scope_folder_keeps_single_line_defs_and_module_constants() -> None:
    src = (
        "CONST = 7\n\n"
        "class Helper:\n"
        "    value = 1\n\n"
        "def target(x): return x + CONST\n\n"
        + "\n".join(f"def h{i}(a): return a + {i}" for i in range(40))
    )
    res = ASTScopeFolder.fold_source(src, target_symbol="target", char_budget=200)
    assert "def target(x): return x + CONST" in res.folded_text
    assert "CONST = 7" in res.folded_text
    assert "class Helper:" in res.folded_text
    for i in range(40):
        assert f"def h{i}(a):" in res.folded_text


def test_holo_window_stepper_covers_1536_tokens() -> None:
    torch.manual_seed(9)
    stepper = HoloStateWindowStepper(window_size=384, overlap_tokens=96, tile_size=64)
    emb = nn.Embedding(128, 32)
    proj = nn.Linear(32, 32)
    head = nn.Linear(32, 128, bias=False)

    def backbone(win_ids: torch.Tensor, past_kv):
        h = torch.tanh(proj(emb(win_ids)))
        if past_kv is not None:
            h = h + 0.1 * past_kv.mean(dim=1, keepdim=True)
        return h, h

    long_ids = torch.randint(0, 128, (1, 1536))
    rep = stepper.compute_windowed_loss_and_backward(backbone, head, long_ids)
    assert rep["seq_len"] == 1536
    assert rep["windows"] >= 5
    assert head.weight.grad is not None
    assert float(head.weight.grad.abs().sum().item()) > 0.0
