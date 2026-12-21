"""
Saleha DooM Vault 2.0: Paper-Trading Simulator (fixed simulated prices).

get_ticker_prices() returns MOCK_PRICES, a fixed simulated dict -- there is no
exchange/market-data connection anywhere in this module, so nothing here is
a live feed regardless of what a caller's docstring or UI label says.
Provides:
- Fixed simulated price ticker (MOCK_PRICES), for simulator use only.
- Whale-alert classification on a caller-supplied amount (a labeling
  function, not a detector -- it does not observe real transactions).
- Paper trading against the simulated prices, with validated balance and
  position bookkeeping.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class TradeOrder:
    order_id: str
    symbol: str
    action: str  # "BUY" or "SELL"
    quantity: float
    price_usd: float
    status: str
    timestamp: float


@dataclass
class WhaleAlert:
    symbol: str
    amount_usd: float
    transaction_type: str  # "TRANSFER_TO_EXCHANGE" or "WALLET_ACCUMULATION"
    risk_level: str


class DoomVaultFinTech:
    """Deterministic paper-trading simulator with validated bookkeeping."""

    MOCK_PRICES = {
        "BTC": 96420.0,
        "ETH": 3480.50,
        "SOL": 218.75,
        "ANIME": 0.042,
    }

    def __init__(self, initial_cash_usd: float = 50000.0) -> None:
        if (
            not isinstance(initial_cash_usd, (int, float))
            or isinstance(initial_cash_usd, bool)
            or not math.isfinite(initial_cash_usd)
            or initial_cash_usd < 0
        ):
            raise ValueError("initial_cash_usd must be a non-negative finite number")
        self.cash_balance = float(initial_cash_usd)
        self.positions: Dict[str, float] = {}
        self.order_history: List[TradeOrder] = []
        self._order_seq = 0

    def get_ticker_prices(self) -> Dict[str, float]:
        return self.MOCK_PRICES.copy()

    @staticmethod
    def _validate_amount(amount_usd: float) -> float:
        if (
            not isinstance(amount_usd, (int, float))
            or isinstance(amount_usd, bool)
            or not math.isfinite(amount_usd)
            or amount_usd < 0
        ):
            raise ValueError("amount_usd must be a non-negative finite number")
        return float(amount_usd)

    def detect_whale_movement(
        self, symbol: str = "BTC", amount_usd: float = 2500000.0
    ) -> WhaleAlert:
        amount = self._validate_amount(amount_usd)
        normalized_symbol = symbol.upper().strip()
        if normalized_symbol not in self.MOCK_PRICES:
            raise ValueError(f"Unknown simulated symbol '{symbol}'")
        is_whale = amount >= 1_000_000.0
        risk = "HIGH" if amount >= 5_000_000.0 else "MEDIUM"
        return WhaleAlert(
            symbol=normalized_symbol,
            amount_usd=amount,
            transaction_type=(
                "WALLET_ACCUMULATION" if amount > 2_000_000.0 else "TRANSFER_TO_EXCHANGE"
            ),
            risk_level=risk if is_whale else "LOW",
        )

    def execute_paper_trade(
        self, symbol: str, action: str, quantity: float
    ) -> TradeOrder:
        normalized_symbol = symbol.upper().strip()
        if normalized_symbol not in self.MOCK_PRICES:
            raise ValueError(f"Unknown simulated symbol '{symbol}'")
        normalized_action = action.upper().strip()
        if normalized_action not in {"BUY", "SELL"}:
            raise ValueError("action must be 'BUY' or 'SELL'")
        if (
            not isinstance(quantity, (int, float))
            or isinstance(quantity, bool)
            or not math.isfinite(quantity)
            or quantity <= 0
        ):
            raise ValueError("quantity must be a positive finite number")

        price = self.MOCK_PRICES[normalized_symbol]
        cost = price * quantity

        if normalized_action == "BUY":
            if self.cash_balance >= cost:
                self.cash_balance -= cost
                self.positions[normalized_symbol] = (
                    self.positions.get(normalized_symbol, 0.0) + quantity
                )
                status = "FILLED"
            else:
                status = "REJECTED_INSUFFICIENT_FUNDS"
        else:
            have = self.positions.get(normalized_symbol, 0.0)
            if have >= quantity:
                remaining = have - quantity
                if remaining <= 1e-12:
                    self.positions.pop(normalized_symbol, None)
                else:
                    self.positions[normalized_symbol] = remaining
                self.cash_balance += cost
                status = "FILLED"
            else:
                status = "REJECTED_INSUFFICIENT_POSITION"

        self._order_seq += 1
        order = TradeOrder(
            order_id=f"ORD-{int(time.time() * 1000)}-{self._order_seq}",
            symbol=normalized_symbol,
            action=normalized_action,
            quantity=float(quantity),
            price_usd=price,
            status=status,
            timestamp=time.time(),
        )
        self.order_history.append(order)
        return order

    def portfolio_equity_usd(
        self, prices: Optional[Dict[str, float]] = None
    ) -> float:
        """Cash plus marked-to-market positions using the simulated prices."""
        mark = prices if prices is not None else self.MOCK_PRICES
        position_value = sum(
            quantity * mark[symbol]
            for symbol, quantity in self.positions.items()
            if symbol in mark
        )
        return self.cash_balance + position_value


doom_vault_engine = DoomVaultFinTech()
