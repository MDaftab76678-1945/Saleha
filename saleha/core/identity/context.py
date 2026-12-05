"""Per-run identity context shared by the runtime, results and task history.

The active genome is set once at the start of a run. Results and history read
it from here instead of threading an extra argument through every return path.
A failed DNA verification is carried the same way, so an unverified identity is
never reported as "no identity".
"""

from __future__ import annotations

from contextvars import ContextVar

CURRENT_GENOME_ID: ContextVar[str] = ContextVar("saleha_current_genome_id", default="")
CURRENT_DNA_ERROR: ContextVar[str] = ContextVar("saleha_current_dna_error", default="")


def reset_identity_context() -> None:
    """Clear the per-run identity before a new run starts."""
    CURRENT_GENOME_ID.set("")
    CURRENT_DNA_ERROR.set("")
