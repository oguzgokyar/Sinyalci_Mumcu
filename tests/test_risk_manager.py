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


def test_dead_time_guards_removed_single_source_is_market_calendar():
    """Rollover/Cuma/Çarşamba kuralları RiskManager'da tanımlı ama hiç çağrılmıyordu (mükerrer, ölü).
    Zaman kurallarının tek kaynağı src/common/market_calendar.py."""
    for name in ("is_rollover_window", "is_wednesday_gold_blocked", "is_friday_weekend_close"):
        assert not hasattr(RiskManager, name)
