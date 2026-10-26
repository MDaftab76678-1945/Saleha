"""Autonomous Machine-to-Machine (M2M) Economy & x402 Micropayment Protocol.

Implements HTTP 402 Payment Required negotiation, per-request micro-bidding,
and instant cryptographic payment receipt settlement for cross-agent and
stateless MCP service invocations (2026-2027 Frontier Moat).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class X402PaymentChallenge:
    """HTTP 402 Payment Required challenge issued by an agent or service."""

    resource_url: str
    pay_to: str
    amount_atomic: str  # in atomic units (e.g., 6 decimals for USDC: 4000 = $0.004)
    amount_usd: float
    network: str = "eip155:8453"  # Base L2 default
    asset: str = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"  # USDC on Base
    asset_symbol: str = "USDC"
    decimals: int = 6
    nonce: str = field(default_factory=lambda: secrets.token_hex(16))
    max_timeout_seconds: int = 300
    created_at: float = field(default_factory=time.time)

    def to_header(self) -> str:
        """Formats the challenge as an HTTP 402 WWW-Authenticate header string."""
        return (
            f'X402 scheme="exact", payTo="{self.pay_to}", network="{self.network}", '
            f'asset="{self.asset}", amount="{self.amount_atomic}", nonce="{self.nonce}"'
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class X402PaymentReceipt:
    """Cryptographically signed micropayment settlement voucher."""

    voucher_id: str
    payer: str
    pay_to: str
    amount_atomic: str
    amount_usd: float
    nonce: str
    timestamp: float
    signature: str

    def to_header(self) -> str:
        """Formats the receipt as an HTTP Authorization / X-402-Payment header."""
        payload = {
            "voucherId": self.voucher_id,
            "payer": self.payer,
            "payTo": self.pay_to,
            "amount": self.amount_atomic,
            "nonce": self.nonce,
            "timestamp": self.timestamp,
            "sig": self.signature,
        }
        return f"X402-Receipt {json.dumps(payload)}"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class M2MBudgetGovernor:
    """Tracks and enforces strict budget ceilings on autonomous M2M micropayments."""

    def __init__(self, max_per_task_usd: float = 1.0, max_hourly_usd: float = 5.0) -> None:
        self.max_per_task_usd = max_per_task_usd
        self.max_hourly_usd = max_hourly_usd
        self._task_spend: Dict[str, float] = {}
        self._hourly_spend: List[tuple[float, float]] = []  # (timestamp, usd)

    def can_spend(self, task_id: str, amount_usd: float) -> bool:
        # Check task limit
        current_task = self._task_spend.get(task_id, 0.0)
        if current_task + amount_usd > self.max_per_task_usd:
            return False

        # Clean old hourly entries
        now = time.time()
        self._hourly_spend = [(ts, val) for ts, val in self._hourly_spend if now - ts < 3600.0]
        hourly_total = sum(val for _, val in self._hourly_spend)
        if hourly_total + amount_usd > self.max_hourly_usd:
            return False

        return True

    def record_spend(self, task_id: str, amount_usd: float) -> None:
        self._task_spend[task_id] = self._task_spend.get(task_id, 0.0) + amount_usd
        self._hourly_spend.append((time.time(), amount_usd))

    def get_task_spend(self, task_id: str) -> float:
        return self._task_spend.get(task_id, 0.0)


class X402SettlementEngine:
    """Handles x402 payment challenge issuance, settlement, and receipt verification."""

    def __init__(self, server_secret: str, default_pay_to: str = "0x742d35Cc6634C0532925a3b844Bc454e4438f44e") -> None:
        self._secret = server_secret.encode("utf-8")
        self.default_pay_to = default_pay_to
        self.budget_governor = M2MBudgetGovernor()
        self._used_nonces: set[str] = set()

    def _sign_payload(self, raw_str: str, key_bytes: bytes) -> str:
        return hmac.new(key_bytes, raw_str.encode("utf-8"), hashlib.sha256).hexdigest()

    def issue_challenge(
        self,
        resource_url: str,
        amount_usd: float = 0.004,
        pay_to: Optional[str] = None,
    ) -> X402PaymentChallenge:
        """Issues an HTTP 402 challenge for micro-metered agent access ($0.004/call default)."""
        payee = pay_to or self.default_pay_to
        atomic = str(int(amount_usd * 1_000_000))  # 6 decimals
        challenge = X402PaymentChallenge(
            resource_url=resource_url,
            pay_to=payee,
            amount_atomic=atomic,
            amount_usd=amount_usd,
        )
        return challenge

    def settle_challenge(
        self,
        payer_id: str,
        payer_private_key: str,
        challenge: X402PaymentChallenge,
        task_id: str,
    ) -> X402PaymentReceipt:
        """Authorizes and signs a micropayment receipt after verifying budget constraints."""
        if not self.budget_governor.can_spend(task_id, challenge.amount_usd):
            raise PermissionError(
                f"M2M Budget Exceeded: cannot spend ${challenge.amount_usd:.4f} on task '{task_id}'"
            )

        now = time.time()
        voucher_id = f"vch_{secrets.token_hex(8)}"
        raw_to_sign = f"{voucher_id}:{payer_id}:{challenge.pay_to}:{challenge.amount_atomic}:{challenge.nonce}:{now}"
        signature = self._sign_payload(raw_to_sign, payer_private_key.encode("utf-8"))

        receipt = X402PaymentReceipt(
            voucher_id=voucher_id,
            payer=payer_id,
            pay_to=challenge.pay_to,
            amount_atomic=challenge.amount_atomic,
            amount_usd=challenge.amount_usd,
            nonce=challenge.nonce,
            timestamp=now,
            signature=signature,
        )

        self.budget_governor.record_spend(task_id, challenge.amount_usd)
        return receipt

    def verify_receipt(
        self,
        receipt: X402PaymentReceipt,
        challenge: X402PaymentChallenge,
        payer_public_or_shared_key: str,
        max_drift_seconds: int = 300,
    ) -> bool:
        """Cryptographically verifies a payment receipt against an issued challenge."""
        # Nonce reuse prevention
        if receipt.nonce in self._used_nonces:
            return False
        if receipt.nonce != challenge.nonce:
            return False

        # Timeout drift verification
        now = time.time()
        if abs(now - receipt.timestamp) > max_drift_seconds:
            return False

        # Amounts must match
        if receipt.amount_atomic != challenge.amount_atomic:
            return False
        if receipt.pay_to != challenge.pay_to:
            return False

        # Verify signature
        raw_to_sign = f"{receipt.voucher_id}:{receipt.payer}:{receipt.pay_to}:{receipt.amount_atomic}:{receipt.nonce}:{receipt.timestamp}"
        expected_sig = self._sign_payload(raw_to_sign, payer_public_or_shared_key.encode("utf-8"))
        if not hmac.compare_digest(receipt.signature, expected_sig):
            return False

        self._used_nonces.add(receipt.nonce)
        return True
