"""`python -m saleha`, and the frozen standalone binary, start here.

The binary must not be frozen with saleha/cli/commands/__init__.py as its
script: run as __main__, that file defines a second `cli` group of its own,
while every command module registers on the imported package's `cli` -- so
the binary had only the few commands defined in that file, and no `serve`.
"""

from saleha.cli.commands import cli

if __name__ == "__main__":
    cli()
