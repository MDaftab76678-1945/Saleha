"""
Saleha Hallucination Insurance & Local Agent Economy Ledger.

Honest scope: this is an in-process accounting model, not a blockchain.
On-chain escrow calls live in ``saleha_chain_bridge`` and fail explicitly when
no chain is available. Settlement validates the stored Python code with
``ast.parse`` itself; a caller-supplied boolean is recorded only as a claim and
never overrides the physical AST result. The ZK reputation verifier is not
implemented and raises NotImplementedError.
"""

from __future__ import annotations

import ast
import hashlib
import math
import time
from dataclasses import dataclass
from typing import Dict, Optional


def verify_python_ast(code: str) -> bool:
    """Return True only for non-empty code that parses as Python syntax."""
    if not isinstance(code, str) or not code.strip():
        return False
    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return True


@dataclass
class InsurancePolicy:
    policy_id: str
    client_address: str
    agent_address: str
    staked_saleha: float
    coverage_amount_saleha: float
    code_hash: str
    is_settled: bool
    status: str  # "ACTIVE", "PAYOUT_CLAIMED_HALLUCINATION", "BOND_RELEASED_VERIFIED"
    code: str = ""
    ast_valid: Optional[bool] = None
    verification_note: str = ""


class SalehaAgentEconomy:
    """Local policy lifecycle and stake accounting model."""

    def __init__(self) -> None:
        self.policies: Dict[str, InsurancePolicy] = {}
        self.total_staked_saleha = 0.0
        self.total_released_saleha = 0.0
        self.total_slashed_saleha = 0.0
        self._policy_seq = 0

    def create_insurance_policy(
        self,
        client_address: str,
        agent_address: str,
        code: str,
        stake_amount: float = 1000.0,
    ) -> InsurancePolicy:
        if not isinstance(code, str):
            raise ValueError("code must be a string")
        if (
            not isinstance(stake_amount, (int, float))
            or isinstance(stake_amount, bool)
            or not math.isfinite(stake_amount)
            or stake_amount <= 0
        ):
            raise ValueError("stake_amount must be a positive finite number")
        if not str(client_address).strip() or not str(agent_address).strip():
            raise ValueError("client_address and agent_address must be non-empty")

        code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
        self._policy_seq += 1
        policy_id = f"POL-SALEHA-{int(time.time() * 1000)}-{self._policy_seq}"
        policy = InsurancePolicy(
            policy_id=policy_id,
            client_address=str(client_address),
            agent_address=str(agent_address),
            staked_saleha=float(stake_amount),
            coverage_amount_saleha=float(stake_amount) * 2.0,
            code_hash=code_hash,
            is_settled=False,
            status="ACTIVE",
            code=code,
        )
        self.policies[policy_id] = policy
        self.total_staked_saleha += float(stake_amount)
        return policy

    def settle_insurance_claim(
        self, policy_id: str, is_ast_valid: Optional[bool] = None
    ) -> InsurancePolicy:
        policy = self.policies.get(policy_id)
        if not policy or policy.is_settled:
            raise ValueError("Policy not found or already settled.")

        actual_valid = verify_python_ast(policy.code)
        policy.ast_valid = actual_valid
        if is_ast_valid is not None and bool(is_ast_valid) != actual_valid:
            policy.verification_note = (
                "Caller claim disagreed with AST verification; settled using verified AST result."
            )
        else:
            policy.verification_note = "Settled using verified AST result."

        policy.is_settled = True
        if not actual_valid:
            policy.status = "PAYOUT_CLAIMED_HALLUCINATION"
            self.total_slashed_saleha += policy.staked_saleha
        else:
            policy.status = "BOND_RELEASED_VERIFIED"
            self.total_released_saleha += policy.staked_saleha
        return policy

    def verify_zk_reputation_proof(self, agent_address: str, zk_proof_b64: str) -> bool:
        """Verify Circom ZK reputation proof (not yet wired to a Python Groth16 verifier)."""
        raise NotImplementedError("Circom ZK proof verifier (snarkjs/groth16) is not wired in Python.")


saleha_economy_engine = SalehaAgentEconomy()
