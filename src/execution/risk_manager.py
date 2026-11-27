from datetime import datetime, timezone
from typing import Optional
from src.common.types import Direction


class RiskManager:
    """
    Manages capital risk, position sizing and dynamic stop loss.
    Zaman kuralları (rollover, hafta sonu, tatil) burada DEĞİL: tek kaynak src/common/market_calendar.py.
    """

    def __init__(
        self,
        account_balance: float = 50000.0,
        risk_pct: float = 0.01,
        max_open_correlated_risk: float = 0.025
    ):
        self.account_balance = account_balance
        self.risk_pct = risk_pct
        self.max_open_correlated_risk = max_open_correlated_risk

    def calculate_lot_size(
        self,
        symbol: str,
        entry_price: float,
        stop_loss: float,
        pip_size: float = 0.0001,
        contract_size: float = 100000.0
    ) -> float:
        risk_budget = self.account_balance * self.risk_pct
        stop_distance = abs(entry_price - stop_loss)

        if stop_distance <= 0:
            return 0.01

        pips_at_risk = stop_distance / pip_size
        value_per_pip_standard_lot = pip_size * contract_size  # e.g., 0.0001 * 100000 = $10

        total_cost_per_lot = pips_at_risk * value_per_pip_standard_lot
        if total_cost_per_lot <= 0:
            return 0.01

        raw_lot = risk_budget / total_cost_per_lot
        # Round to 2 decimals, min 0.01
        return max(0.01, round(raw_lot, 2))

    def calculate_dynamic_stop(
        self,
        anchor_price: float,
        direction: Direction,
        h1_atr: float,
        buffer_multiplier: float = 0.5
    ) -> float:
        """Adds a buffer of 0.5 * ATR(14, H1) behind the sweep wick."""
        buffer = buffer_multiplier * h1_atr
        if direction == Direction.BULLISH:
            return anchor_price - buffer
        else:
            return anchor_price + buffer
