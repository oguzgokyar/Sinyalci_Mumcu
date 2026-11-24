from datetime import datetime, timezone
import pytest
from src.common.types import Direction
from src.execution.risk_manager import RiskManager


def test_lot_size_calculation():
    risk_mgr = RiskManager(account_balance=50000.0, risk_pct=0.01)

    # EURUSD trade: Entry 1.0500, SL 1.0480 (20 pips risk = 0.0020)
    # Pip size: 0.0001, contract_size: 100000 -> 1 pip = $10 per 1.0 lot
    # 20 pips * $10 = $200 per lot.
    # Risk budget = $50,000 * 1% = $500.
    # Target lot = $500 / $200 = 2.5 lots!
    lots = risk_mgr.calculate_lot_size(
        symbol="EURUSD",
        entry_price=1.0500,
        stop_loss=1.0480,
        pip_size=0.0001,
        contract_size=100000
    )
    assert lots == 2.5


def test_swap_and_rollover_guards():
    risk_mgr = RiskManager(account_balance=50000.0)

    # 1. Rollover window test (21:15 UTC): Should be blocked!
    rollover_time = datetime(2026, 11, 24, 21, 15, tzinfo=timezone.utc)
    assert risk_mgr.is_rollover_window(rollover_time) is True

    # 2. Normal trading hour (14:30 UTC): Allowed
    normal_time = datetime(2026, 11, 24, 14, 30, tzinfo=timezone.utc)
    assert risk_mgr.is_rollover_window(normal_time) is False

    # 3. Wednesday Gold Triple Swap Guard:
    # Wednesday 18:00 UTC: Long on XAUUSD should be BLOCKED!
    # 2026-11-25 is Wednesday (weekday == 2)
    wednesday_time = datetime(2026, 11, 25, 18, 0, tzinfo=timezone.utc)
    assert risk_mgr.is_wednesday_gold_blocked("XAUUSD", Direction.BULLISH, wednesday_time) is True
    # But Short on Gold is allowed
    assert risk_mgr.is_wednesday_gold_blocked("XAUUSD", Direction.BEARISH, wednesday_time) is False
