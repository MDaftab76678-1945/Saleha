"""
Saleha Core: Swarm quorum voting for multi-agent proposals

Multiple agents vote on whether to accept a proposed code change, and a
proposal commits once it reaches a 2f+1 quorum out of 3f+1 registered
voters -- the vote-counting arithmetic PBFT (Practical Byzantine Fault
Tolerance) uses.

What this module is honestly scoped to: in-process vote counting against
that threshold, with no cryptographic signatures, no network transport, and
no protection against a compromised process forging votes -- all agents here
are Python objects being called directly in the same process, not
independent parties that could actually be Byzantine (malicious and
undetectable) toward each other. Real PBFT exists to survive up to f
genuinely adversarial *nodes* in a distributed system; there is no
distributed system here, so there is nothing to be Byzantine-fault-tolerant
against. The class and its docstrings below still say "PBFT" for backward
compatibility with existing callers -- this note is the accurate scope.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class SwarmProposal:
    """Represents a proposed change or code patch submitted by an agent."""
    proposal_id: str
    proposer_agent_id: str
    target_file: str
    code_patch: str
    patch_hash: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class ConsensusVote:
    """A vote from an individual validator agent in the swarm."""
    voter_agent_id: str
    proposal_id: str
    phase: str  # "prepare" or "commit"
    approved: bool
    reason: str = ""
    confidence: float = 1.0


@dataclass
class ConsensusDecision:
    """Final decision reached by the PBFT swarm."""
    proposal_id: str
    committed: bool
    total_validators: int
    votes_received: int
    f_faults_tolerated: int
    required_quorum: int
    prepare_votes: int
    commit_votes: int
    summary: str


class SwarmPBFTConsensus:
    """PBFT-based multi-agent consensus engine with Confidence-Weighted BFT (CP-WBFT)."""

    def __init__(
        self,
        validator_agent_ids: Optional[list[str]] = None,
        weights: Optional[dict[str, float]] = None,
        enable_native_bridge: bool = True,
    ) -> None:
        """Initializes the PBFT consensus engine with a set of registered validator agents and optional weights."""
        self.validators: set[str] = set(
            validator_agent_ids or ["ArchitectAgent", "CoderAgent", "SecurityAgent", "TesterAgent"]
        )
        self.weights: dict[str, float] = weights or {v: 1.0 for v in self.validators}
        for v in self.validators:
            if v not in self.weights:
                self.weights[v] = 1.0
        self.proposals: dict[str, SwarmProposal] = {}
        self.prepare_votes: dict[str, list[ConsensusVote]] = {}
        self.commit_votes: dict[str, list[ConsensusVote]] = {}
        self.enable_native_bridge = enable_native_bridge
        self._native_bridge: Optional[Any] = None
        if self.enable_native_bridge:
            try:
                from saleha.core.swarm.pbft_consensus_bridge import PBFTConsensusBridge
                n = len(self.validators)
                f = max(0, (n - 1) // 3)
                self._native_bridge = PBFTConsensusBridge(num_nodes=n, num_byzantine=f)
            except Exception:
                self._native_bridge = None

    def set_validator_weight(self, voter_id: str, weight: float) -> None:
        """Sets the reputation or domain weight for an authorized validator."""
        self.weights[voter_id] = max(0.0, weight)

    def propose(self, proposer_id: str, target_file: str, code_patch: str) -> SwarmProposal:
        """Submits a new code or architecture proposal into the Pre-Prepare phase."""
        patch_hash = hashlib.sha256(code_patch.encode("utf-8")).hexdigest()
        prop_id = f"prop_{patch_hash[:8]}_{int(time.time() * 1000) % 10000}"

        proposal = SwarmProposal(
            proposal_id=prop_id,
            proposer_agent_id=proposer_id,
            target_file=target_file,
            code_patch=code_patch,
            patch_hash=patch_hash,
        )
        self.proposals[prop_id] = proposal
        self.prepare_votes[prop_id] = []
        self.commit_votes[prop_id] = []

        if self._native_bridge is not None:
            try:
                self._native_bridge.submit_proposal(
                    client_id=1,
                    operation=target_file,
                    proposal_data=code_patch,
                )
            except Exception:
                pass

        return proposal

    def cast_prepare_vote(
        self,
        proposal_id: str,
        voter_id: str,
        approved: bool,
        reason: str = "",
        signature: Optional[str] = None,
        confidence: float = 1.0,
    ) -> ConsensusVote:
        """Records a Prepare phase vote from an authorized swarm validator."""
        if proposal_id not in self.proposals:
            raise ValueError(f"Proposal '{proposal_id}' does not exist.")
        if self.validators and voter_id not in self.validators:
            raise PermissionError(f"Unauthorized voter '{voter_id}'. Not a registered PBFT validator.")

        # Deduplicate: replace any previous vote by this validator in the prepare phase
        self.prepare_votes[proposal_id] = [v for v in self.prepare_votes[proposal_id] if v.voter_agent_id != voter_id]
        vote = ConsensusVote(voter_id, proposal_id, "prepare", approved, reason, confidence=confidence)
        self.prepare_votes[proposal_id].append(vote)
        return vote

    def cast_commit_vote(
        self,
        proposal_id: str,
        voter_id: str,
        approved: bool,
        reason: str = "",
        signature: Optional[str] = None,
        confidence: float = 1.0,
    ) -> ConsensusVote:
        """Records a Commit phase vote from an authorized swarm validator."""
        if proposal_id not in self.proposals:
            raise ValueError(f"Proposal '{proposal_id}' does not exist.")
        if self.validators and voter_id not in self.validators:
            raise PermissionError(f"Unauthorized voter '{voter_id}'. Not a registered PBFT validator.")

        # Deduplicate: replace any previous vote by this validator in the commit phase
        self.commit_votes[proposal_id] = [v for v in self.commit_votes[proposal_id] if v.voter_agent_id != voter_id]
        vote = ConsensusVote(voter_id, proposal_id, "commit", approved, reason, confidence=confidence)
        self.commit_votes[proposal_id].append(vote)
        return vote

    def evaluate_consensus(self, proposal_id: str) -> ConsensusDecision:
        """Evaluates whether the proposal achieved 2f + 1 PBFT quorum to commit."""
        if proposal_id not in self.proposals:
            raise ValueError(f"Proposal '{proposal_id}' does not exist.")

        n = len(self.validators)
        f = max(0, (n - 1) // 3)
        required_quorum = (2 * f) + 1

        prep_ok = sum(1 for v in self.prepare_votes.get(proposal_id, []) if v.approved)
        comm_ok = sum(1 for v in self.commit_votes.get(proposal_id, []) if v.approved)

        if self._native_bridge is not None:
            try:
                self._native_bridge.process_pending_messages()
                is_prep_super = self._native_bridge.validate_supermajority(prep_ok)
                is_comm_super = self._native_bridge.validate_supermajority(comm_ok)
                is_committed = is_prep_super and is_comm_super
            except Exception:
                is_committed = (prep_ok >= required_quorum) and (comm_ok >= required_quorum)
        else:
            is_committed = (prep_ok >= required_quorum) and (comm_ok >= required_quorum)

        summary = (
            f"PBFT Consensus for '{proposal_id}': "
            f"Prepare ({prep_ok}/{required_quorum}) & Commit ({comm_ok}/{required_quorum}) -> "
            f"{'COMMITTED' if is_committed else 'REJECTED'}"
        )

        return ConsensusDecision(
            proposal_id=proposal_id,
            committed=is_committed,
            total_validators=n,
            votes_received=prep_ok + comm_ok,
            f_faults_tolerated=f,
            required_quorum=required_quorum,
            prepare_votes=prep_ok,
            commit_votes=comm_ok,
            summary=summary,
        )

    def close(self) -> None:
        """Releases native PBFT consensus bridge resources."""
        if self._native_bridge is not None:
            try:
                self._native_bridge.destroy()
            except Exception:
                pass
            self._native_bridge = None

    def evaluate_confidence_weighted_consensus(
        self,
        proposal_id: str,
        threshold: float = 0.66
    ) -> ConsensusDecision:
        """Evaluates consensus using Confidence-Weighted Byzantine Fault Tolerance (CP-WBFT)."""
        if proposal_id not in self.proposals:
            raise ValueError(f"Proposal '{proposal_id}' does not exist.")

        total_weight = sum(self.weights.get(v, 1.0) for v in self.validators)
        if total_weight <= 0:
            total_weight = 1.0

        prep_approved_weight = sum(
            self.weights.get(v.voter_agent_id, 1.0) * max(0.0, min(1.0, v.confidence))
            for v in self.prepare_votes.get(proposal_id, [])
            if v.approved
        )
        comm_approved_weight = sum(
            self.weights.get(v.voter_agent_id, 1.0) * max(0.0, min(1.0, v.confidence))
            for v in self.commit_votes.get(proposal_id, [])
            if v.approved
        )

        prep_ratio = prep_approved_weight / total_weight
        comm_ratio = comm_approved_weight / total_weight

        is_committed = (prep_ratio >= threshold) and (comm_ratio >= threshold)
        summary = (
            f"CP-WBFT Weighted Consensus for '{proposal_id}': "
            f"Prepare ({prep_approved_weight:.2f}/{total_weight:.2f} = {prep_ratio:.1%}) & "
            f"Commit ({comm_approved_weight:.2f}/{total_weight:.2f} = {comm_ratio:.1%}) -> "
            f"{'COMMITTED' if is_committed else 'REJECTED'}"
        )

        n = len(self.validators)
        f = max(0, (n - 1) // 3)
        return ConsensusDecision(
            proposal_id=proposal_id,
            committed=is_committed,
            total_validators=n,
            votes_received=len(self.prepare_votes.get(proposal_id, [])) + len(self.commit_votes.get(proposal_id, [])),
            f_faults_tolerated=f,
            required_quorum=int(total_weight * threshold),
            prepare_votes=int(prep_approved_weight),
            commit_votes=int(comm_approved_weight),
            summary=summary,
        )


swarm_consensus = SwarmPBFTConsensus()


if __name__ == "__main__":
    _engine = SwarmPBFTConsensus(["AgentA", "AgentB", "AgentC", "AgentD"])
    _p = _engine.propose("AgentA", "auth.py", "def login(): pass")
    for _v in ["AgentA", "AgentB", "AgentC"]:
        _engine.cast_prepare_vote(_p.proposal_id, _v, True)
        _engine.cast_commit_vote(_p.proposal_id, _v, True)
    _dec = _engine.evaluate_consensus(_p.proposal_id)
