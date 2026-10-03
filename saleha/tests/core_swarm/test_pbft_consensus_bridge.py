"""
Unit Tests for Saleha Practical Byzantine Fault Tolerance (PBFT) Consensus Bridge.

Validates:
1. Native C++23 `saleha_consensus.dll` symbol binding and lifecycle.
2. Proposal submission and cryptographic SHA-256 state digest generation.
3. Byzantine supermajority quorum validation (2f + 1 where f < n/3).
4. Exact behavioral parity between native C++23 PBFT engine and Python fallback.
"""

from __future__ import annotations

import pytest

from saleha.core.swarm.pbft_consensus_bridge import (
    PBFTConsensusBridge,
    is_native_pbft_available,
)


def test_native_pbft_detection() -> None:
    """Verifies that native C++23 saleha_consensus.dll is detected and loaded."""
    available = is_native_pbft_available()
    assert isinstance(available, bool)
    with PBFTConsensusBridge(num_nodes=4, num_byzantine=1) as bridge:
        assert bridge.is_native is True
        assert bridge.num_nodes == 4
        assert bridge.num_byzantine == 1


@pytest.mark.parametrize("force_fallback", [False, True])
def test_proposal_submission_and_digest(force_fallback: bool) -> None:
    """Tests proposing a state mutation and receiving a valid SHA-256 digest."""
    with PBFTConsensusBridge(num_nodes=4, num_byzantine=1, force_fallback=force_fallback) as bridge:
        if force_fallback:
            assert bridge.is_native is False

        ok, digest = bridge.submit_proposal(
            client_id=42,
            operation="COMMIT_AST_MUTATION",
            proposal_data="def patch_fix(): return True",
        )
        assert ok is True
        assert len(digest) == 64  # SHA-256 hex length
        assert all(c in "0123456789abcdefABCDEF" for c in digest)

        # Process pending messages in cluster
        bridge.process_pending_messages()


@pytest.mark.parametrize("force_fallback", [False, True])
def test_byzantine_supermajority_quorum(force_fallback: bool) -> None:
    """
    Tests 2f + 1 supermajority requirement.
    For n=4, f=1:
    - 2f + 1 = 3 votes required for consensus.
    - 2 votes: REJECTED (minority/insufficient)
    - 3 votes: APPROVED (Byzantine supermajority)
    - 4 votes: APPROVED (Unanimous)
    """
    with PBFTConsensusBridge(num_nodes=4, num_byzantine=1, force_fallback=force_fallback) as bridge:
        assert bridge.validate_supermajority(approve_votes=1) is False
        assert bridge.validate_supermajority(approve_votes=2) is False
        assert bridge.validate_supermajority(approve_votes=3) is True
        assert bridge.validate_supermajority(approve_votes=4) is True


def test_seven_node_two_faulty_cluster() -> None:
    """Tests an n=7, f=2 cluster where 2f + 1 = 5 votes required."""
    with PBFTConsensusBridge(num_nodes=7, num_byzantine=2, force_fallback=False) as bridge:
        assert bridge.validate_supermajority(approve_votes=4) is False
        assert bridge.validate_supermajority(approve_votes=5) is True
        assert bridge.validate_supermajority(approve_votes=6) is True
