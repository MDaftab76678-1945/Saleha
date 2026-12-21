from __future__ import annotations

import pytest

pytest.importorskip("torch")

import torch
import torch.nn as nn

from saleha.core.training.cwm_trace_sft import (
    TraceProblem,
    _default_cwm_problems,
    build_cwm_sft_records,
    verify_and_capture_trace,
)
from saleha.core.training.muon_optimizer import (
    HybridMuonAdamW,
    Muon,
    zeropower_via_newtonschulz5,
)


def test_newton_schulz5_semi_orthogonal() -> None:
    torch.manual_seed(0)
    tall = torch.randn(32, 16)
    q_tall = zeropower_via_newtonschulz5(tall, steps=6)
    gram_tall = q_tall.T @ q_tall
    # Semi-orthogonal columns: singular values settle near ~0.85-1.05
    diag = torch.diag(gram_tall)
    off_diag = gram_tall - torch.diag_embed(diag)
    assert off_diag.abs().max().item() < 0.25
    assert diag.min().item() > 0.5

    wide = torch.randn(16, 32)
    q_wide = zeropower_via_newtonschulz5(wide, steps=6)
    gram_wide = q_wide @ q_wide.T
    off_wide = gram_wide - torch.diag_embed(torch.diag(gram_wide))
    assert off_wide.abs().max().item() < 0.25


def test_hybrid_muon_adamw_routing_and_descent() -> None:
    torch.manual_seed(7)
    model = nn.Sequential(
        nn.Linear(16, 32),
        nn.ReLU(),
        nn.Linear(32, 8),
    )
    opt = HybridMuonAdamW(model.named_parameters(), muon_lr=0.02, adamw_lr=1e-3)
    summary = opt.state_summary()
    assert summary["muon_tensors"] == 2
    assert summary["adamw_tensors"] == 2

    x = torch.randn(16, 16)
    target = torch.randn(16, 8)
    losses = []
    for _ in range(32):
        opt.zero_grad()
        loss = torch.nn.functional.mse_loss(model(x), target)
        loss.backward()
        opt.step()
        losses.append(float(loss.item()))

    assert losses[-1] < losses[0] * 0.3


def test_muon_direct_1d_and_2d_step() -> None:
    w = nn.Parameter(torch.randn(8, 8))
    b = nn.Parameter(torch.zeros(8))
    opt = Muon([w, b], lr=0.01)
    loss = (w.sum() + b.sum())
    loss.backward()
    opt.step()
    assert torch.isfinite(w).all()
    assert torch.isfinite(b).all()


def test_cwm_trace_sft_executes_and_verifies() -> None:
    probs = _default_cwm_problems()
    assert len(probs) >= 4
    first = verify_and_capture_trace(probs[0])
    assert first["ok"] is True
    assert len(first["traces"]) >= 1

    records = build_cwm_sft_records(probs)
    assert len(records) == len(probs)
    for rec in records:
        assert rec["metadata"]["verified"] is True
        assert "# trace:" in rec["messages"][2]["content"]


def test_cwm_trace_timeout_returns_honest_error() -> None:
    prob = TraceProblem(
        name="hang",
        prompt="No prompt",
        solution="while True:\n    pass\n",
        probe_exprs=[],
        tests="",
    )
    res = verify_and_capture_trace(prob, timeout_sec=0.5)
    assert res["ok"] is False
    assert "timed out" in res["error"]
