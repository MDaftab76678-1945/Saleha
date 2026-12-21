"""SALEHA_BENCH_CTX parsing edge cases for real_task_bench.generate."""

from __future__ import annotations

from saleha.core.harness.real_task_bench import _bench_ctx_len


def test_bench_ctx_len_defaults_and_guards_invalid_values(monkeypatch) -> None:
    monkeypatch.delenv("SALEHA_BENCH_CTX", raising=False)
    assert _bench_ctx_len() == 8192

    monkeypatch.setenv("SALEHA_BENCH_CTX", "not-a-number")
    assert _bench_ctx_len() == 8192

    monkeypatch.setenv("SALEHA_BENCH_CTX", "64")
    assert _bench_ctx_len() == 256

    monkeypatch.setenv("SALEHA_BENCH_CTX", "4096")
    assert _bench_ctx_len() == 4096
