"""Saleha command-line interface."""

from typing import Any


def __getattr__(name: str) -> Any:
    if name == "cli":
        from saleha.cli.commands import cli
        return cli
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

