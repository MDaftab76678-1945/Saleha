from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("torch")

import torch
import torch.nn as nn

from saleha.core.platform.kv_flash_engine import PAGE_SIZE_BYTES
from saleha.core.platform.octopus_cartridges import (
    OctopusCartridgeBank,
    _unpack_quantized,
    select_cartridges_for_prompt,
)


def test_select_cartridges_for_prompt() -> None:
    chosen = select_cartridges_for_prompt(
        "Fix eval_expr unary minus precedence AST bug and json path bracket[0][1]",
        available_ids=["parser_compiler", "json_path", "rust_kernel"],
    )
    assert "parser_compiler" in chosen
    assert "json_path" in chosen
    assert "rust_kernel" not in chosen


def test_octopus_4k_ssd_cartridge_hot_swap_and_restore(tmp_path: Path) -> None:
    torch.manual_seed(5)
    model = nn.Sequential(
        nn.Linear(64, 64, bias=False),
        nn.ReLU(),
        nn.Linear(64, 32, bias=False),
    )
    x = torch.randn(2, 64)
    base_out = model(x).detach().clone()

    # Create rank-8 LoRA delta pairs matching module names "0" and "2"
    lora_pairs = {
        "0": (torch.randn(8, 64) * 0.25, torch.randn(64, 8) * 0.25),
        "2": (torch.randn(8, 64) * 0.25, torch.randn(32, 8) * 0.25),
    }

    ssd_file = tmp_path / "octopus_bank.bin"
    with OctopusCartridgeBank(ssd_file, hot_capacity_pages=16) as bank:
        receipt = bank.register_lora_cartridge(
            cartridge_id="parser_compiler",
            domain="parser_compiler",
            lora_pairs=lora_pairs,
            alpha=16.0,
            bits=4,
        )
        assert receipt.compression_ratio > 2.0
        assert ssd_file.stat().st_size % PAGE_SIZE_BYTES == 0

        sched = bank.schedule_prefetch("parser_compiler")
        assert sched == len(receipt.page_ids)

        act = bank.activate_cartridge(model, "parser_compiler")
        assert act["injected_layers"] == 2
        assert act["latency_ms"] >= 0.0
        swapped_out = model(x).detach()
        assert not torch.allclose(base_out, swapped_out, atol=1e-4)

        assert bank.deactivate_cartridge(model, "parser_compiler") is True
        restored_out = model(x).detach()
        assert torch.allclose(base_out, restored_out, atol=1e-5)

    # Reopen the bank in a fresh context: manifest + page table must persist.
    with OctopusCartridgeBank(ssd_file, hot_capacity_pages=16) as reopened:
        listed = reopened.list_cartridges()
        assert len(listed) == 1
        assert listed[0]["cartridge_id"] == "parser_compiler"
        assert listed[0]["domain"] == "parser_compiler"
        reactivated = reopened.activate_cartridge(model, "parser_compiler")
        assert reactivated["injected_layers"] == 2
        again = model(x).detach()
        assert not torch.allclose(base_out, again, atol=1e-4)
        assert reopened.deactivate_cartridge(model, "parser_compiler") is True


def test_select_cartridges_uses_whole_words_and_rejects_malformed_blob() -> None:
    assert select_cartridges_for_prompt("a medieval story about romance") == []
    with pytest.raises(ValueError):
        _unpack_quantized(b"OCT1" + b"\x00" * 4)
